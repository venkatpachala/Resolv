"""Authorized public application export; restore only into pinned disposable local PG17."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from evaluation.supabase_stage import PRIVATE, PROJECT, HOST, EVIDENCE, connect, configuration

RESTORE='resolv-phase2b-restore'
DATABASE='d2c_phase2b_restore'


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-ref',required=True)
    parser.add_argument('--authorize-synthetic-export-restore',action='store_true')
    args=parser.parse_args()
    if args.project_ref!=PROJECT or not args.authorize_synthetic_export_restore:
        parser.error('Explicit owner-approved staging export and isolated local restore required')
    report={'project_ref':PROJECT,'source_database':'postgres','restore_database':DATABASE,
        'restore_container':RESTORE,'source_overwritten':False,'customer_data':False}
    def run(argv,input=None):
        result=subprocess.run(argv,input=input,capture_output=True,timeout=180)
        if result.returncode:
            # pg tools do not receive passwords in argv. Keep diagnostics local and sanitized.
            report['failure_command']=argv[:4]
            report['diagnostic']=result.stderr.decode(errors='replace')[-1500:]
            raise RuntimeError('PostgreSQL recovery command failed')
        return result.stdout
    try:
        # Approved target must be the dedicated bound local PG17 container.
        info=json.loads(run(['docker','inspect',RESTORE]))[0]
        assert info['Config']['Image']=='postgres:17'
        assert info['NetworkSettings']['Ports']['5432/tcp']==[{'HostIp':'127.0.0.1','HostPort':'55433'}]
        def local(sql):return run(['docker','exec','-i',RESTORE,'psql','-U','restoreadmin','-d',DATABASE,'-v','ON_ERROR_STOP=1','-At'],sql.encode()).decode().strip()
        assert local('SELECT current_database()')==DATABASE
        assert local("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r'")=='0'
        source=connect('postgres', '/home/venkat/.t3/userdata/secrets/files/842eda2f9d684691d7658e8987b58b46')
        source.set_session(readonly=True)
        with source.cursor()as cursor:
            cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tableowner='resolv_migrator' ORDER BY tablename")
            tables=[row[0]for row in cursor.fetchall()]
            assert len(tables)==38
            cursor.execute('SELECT id FROM public.tenants')
            tenants=[row[0]for row in cursor.fetchall()]
            assert tenants and all(t.startswith('p2b_')for t in tenants)
            counts={}
            for table in tables:
                from psycopg2 import sql
                cursor.execute(sql.SQL('SELECT count(*) FROM public.{}').format(sql.Identifier(table)))
                counts[table]=cursor.fetchone()[0]
            cursor.execute('SELECT id,active_version_id,revision FROM knowledge_documents ORDER BY id')
            documents=cursor.fetchall()
            cursor.execute('SELECT id,content_digest FROM knowledge_versions ORDER BY id')
            digests=cursor.fetchall()
            cursor.execute('SELECT case_id,tenant_id,session_id,customer_id,provenance FROM cases ORDER BY case_id')
            cases=cursor.fetchall()
            cursor.execute('SELECT tenant_id,active_version_id FROM knowledge_documents WHERE active_version_id IS NOT NULL')
            active_versions=cursor.fetchall()
        source.close()
        archive=PRIVATE/'phase2b-staging-synthetic.dump'
        if archive.exists():raise RuntimeError('Export archive exists; refusing overwrite')
        started=time.monotonic()
        # Client-only transient container: no PostgreSQL server or additional remote DB.
        run(['docker','run','--rm','--user',f'{os.getuid()}:{os.getgid()}','--network','host','--mount',f'type=bind,src={PRIVATE},dst=/work',
             '-e','PGPASSFILE=/work/admin.pgpass','-e','PGSSLMODE=verify-full',
             '-e','PGSSLROOTCERT=/work/prod-ca-2021.crt','-e','PGCONNECT_TIMEOUT=10',
             'postgres:17','pg_dump','--host',HOST,'--port','5432','--username','postgres.'+PROJECT,
             '--dbname','postgres','--schema','public','--format','custom','--lock-wait-timeout=10000',
             '--file','/work/'+archive.name])
        archive.chmod(0o600)
        report.update(backup_seconds=round(time.monotonic()-started,3),backup_bytes=archive.stat().st_size,
            archive=str(archive),archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),source_counts=counts)
        run(['docker','cp',str(archive),RESTORE+':/tmp/staging.dump'])
        listing=run(['docker','exec',RESTORE,'pg_restore','--list','/tmp/staging.dump']).decode()
        # Restore Resolv-owned objects only. Never restore the pre-existing public helper.
        filtered='\n'.join(line for line in listing.splitlines()if line.startswith(';')or 'resolv_migrator' in line)+'\n'
        assert 'rls_auto_enable'not in filtered
        run(['docker','exec','-i',RESTORE,'sh','-c','cat > /tmp/resolv-restore.list'],filtered.encode())
        # Roles exist only in the approved disposable restore server, not another project.
        local('CREATE ROLE resolv_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE; CREATE ROLE resolv_migrator NOLOGIN NOSUPERUSER NOBYPASSRLS; CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; CREATE ROLE service_role NOLOGIN;')
        from psycopg2 import sql
        import psycopg2,secrets
        # Restore password remains confined to local administration connection memory.
        env={line.split('=',1)[0]:line.split('=',1)[1]for line in (PRIVATE/'restore-container.env').read_text().splitlines()}
        admin=psycopg2.connect(host='127.0.0.1',port=55433,dbname=DATABASE,user='restoreadmin',password=env['POSTGRES_PASSWORD'])
        password=secrets.token_urlsafe(48)
        with admin.cursor()as cursor:cursor.execute('ALTER ROLE resolv_app PASSWORD %s',(password,))
        admin.commit()
        started=time.monotonic()
        run(['docker','exec',RESTORE,'pg_restore','--exit-on-error','--no-owner','--no-acl','--use-list','/tmp/resolv-restore.list','-U','restoreadmin','-d',DATABASE,'/tmp/staging.dump'])
        report['restore_seconds']=round(time.monotonic()-started,3)
        with admin.cursor()as cursor:
            cursor.execute(Path('deployments/supabase-staging-roles.sql').read_text())
            cursor.execute(Path('deployments/supabase-staging-function-privileges.sql').read_text())
            cursor.execute(Path('deployments/supabase-staging-sequences.sql').read_text())
            # Restore under local administrator ownership; do not alter source ownership.
            actual={}
            for table in tables:
                cursor.execute(sql.SQL('SELECT count(*) FROM public.{}').format(sql.Identifier(table)))
                actual[table]=cursor.fetchone()[0]
            assert counts==actual
            cursor.execute('SELECT id,active_version_id,revision FROM knowledge_documents ORDER BY id');assert cursor.fetchall()==documents
            cursor.execute('SELECT id,content_digest FROM knowledge_versions ORDER BY id');assert cursor.fetchall()==digests
            cursor.execute('SELECT case_id,tenant_id,session_id,customer_id,provenance FROM cases ORDER BY case_id');assert cursor.fetchall()==cases
        admin.commit();admin.close()
        restricted=psycopg2.connect(host='127.0.0.1',port=55433,dbname=DATABASE,user='resolv_app',password=password)
        tenant_a=cases[0][1];tenant_b=next(t for t in tenants if t!=tenant_a)
        with restricted.cursor()as cursor:
            cursor.execute('SELECT count(*) FROM cases');assert cursor.fetchone()[0]==0
            cursor.execute("SELECT set_config('app.tenant_id',%s,true)",(tenant_a,))
            cursor.execute('SELECT DISTINCT tenant_id FROM cases')
            visible=cursor.fetchall();assert visible and all(r[0]==tenant_a for r in visible)
            cursor.execute('SELECT count(*) FROM cases WHERE tenant_id=%s',(tenant_b,));assert cursor.fetchone()[0]==0
            cursor.execute("SELECT rolbypassrls,rolsuper FROM pg_roles WHERE rolname=current_user");assert cursor.fetchone()==(False,False)
        restricted.rollback();restricted.close()
        # Verify restart schema/role readiness and active retrieval using the actual runtime.
        from evaluation.supabase_stage import environment
        from sqlalchemy import URL,create_engine
        os.environ.update(environment('resolv_app'))
        local_url=URL.create('postgresql+psycopg2',username='resolv_app',password=password,host='127.0.0.1',port=55433,database=DATABASE).render_as_string(hide_password=False)
        os.environ['DATABASE_URL']='sqlite:///:memory:'
        # Local Docker transport has no TLS listener; no remote SSL settings are reused.
        os.environ.pop('DB_SSLMODE',None);os.environ.pop('DB_SSLROOTCERT',None)
        from db.session import engine,SessionLocal
        from db.migrate import apply_migrations,verify_schema
        local_engine=create_engine(local_url,pool_size=2,max_overflow=0)
        os.environ['DATABASE_URL']=local_url
        import db.session as session_module
        import db.migrate as migration_module
        session_module.engine=local_engine
        migration_module.engine=local_engine
        SessionLocal.configure(bind=local_engine)
        # Replay uses only the ledger; restored migration policies allow the app SELECT,
        # but actual DDL stays with an explicit local administrator migration identity.
        migration_engine=create_engine(URL.create('postgresql+psycopg2',username='restoreadmin',password=env['POSTGRES_PASSWORD'],host='127.0.0.1',port=55433,database=DATABASE))
        apply_migrations(migration_engine);verify_schema(local_engine)
        from fastapi.testclient import TestClient
        from gateway.main import app
        with TestClient(app,base_url='https://restore.invalid') as client:
            assert client.get('/health').json()['db']=='ok'
        # Production engine builder rejects non-TLS: explicit local restore engine is
        # used only for this disposable transport, not exported as staging config.
        from controlplane.tenant_context import use_tenant
        from rag.managed import TenantRetriever
        hits=0
        for tenant in tenants:
            with use_tenant(tenant):
                found=TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
                assert all(d.metadata['tenant_id']==tenant for d in found)
                allowed={version for owner,version in active_versions if owner==tenant}
                assert all(d.metadata['knowledge_snapshot'] in allowed for d in found)
                hits+=len(found)
        assert hits>0,'Restored searchable active policy must yield real retrieval hits'
        report.update(status='PASS',row_counts_match=True,documents_digests_provenance_match=True,
            restricted_role_rls='PASS',migration_replay_schema='PASS',active_retrieval='PASS',
            active_retrieval_hits=hits,api_startup='PASS',restore_version=local('SHOW server_version'))
        local_engine.dispose();migration_engine.dispose();engine.dispose()
    except Exception as exc:
        report.update(status='FAIL',exception_type=type(exc).__name__,sqlstate=getattr(getattr(exc,'orig',exc),'pgcode',None))
        import traceback
        report['locations']=[{'file':Path(f.filename).name,'line':f.lineno,'function':f.name}for f in traceback.extract_tb(exc.__traceback__)]
    (EVIDENCE/'recovery.json').write_text(json.dumps(report,indent=2,default=str)+'\n')
    print('Synthetic staging export/isolated restore',report['status'])
    raise SystemExit(report['status']!='PASS')


if __name__=='__main__':main()
