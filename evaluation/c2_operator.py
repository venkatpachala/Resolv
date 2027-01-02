"""Root-installed, namespace-pinned C2 operator CLI. No work at import time.

Never sudo this worktree script. Export/install the reviewed immutable capsule.
The only subprocess actions are fixed qualification phases; no arbitrary SQL or
command argument is accepted. Native operations require a later owner decision.
"""
import argparse
import ctypes.util
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import sys

# -I omits the script directory; the installed capsule alone supplies source.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluation.c2_native_support import (
    ACK, CONTROL, DATABASES, NAMESPACE, OLD_PIN, PGDATA, RECEIPT, SOCKET,
    digest, inventory, receipt, require, write_private,
)

BIN = '/usr/lib/postgresql/18/bin/'
ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LANG': 'C.UTF-8',
       'PYTHON_DOTENV_DISABLED': '1'}


def run(args, **kwargs):
    return subprocess.run(args, env=ENV, check=True, **kwargs)


def preflight():
    tools = {name: shutil.which(name) for name in ('ip','runuser','psql','ss','git')}
    tools.update({name: str(Path(BIN + name)) if Path(BIN + name).is_file() else None
                  for name in ('initdb','pg_ctl','pg_controldata','postgres')})
    vector = Path('/usr/share/postgresql/18/extension/vector.control')
    names = run(['/usr/sbin/ip','netns','list'], capture_output=True, text=True).stdout
    listeners = run(['/usr/bin/ss','-ltnH'], capture_output=True, text=True).stdout
    return {'tools': tools, 'posix_acl_library': ctypes.util.find_library('acl'), 'vector_control_present': vector.is_file(),
            'postgres_version': run([BIN+'postgres','--version'], capture_output=True,text=True).stdout.strip(),
            'namespace_collision': any(line.split()[0]==NAMESPACE for line in names.splitlines()),
            'path_collisions': [x for x in (PGDATA,CONTROL) if Path(x).exists()],
            'host_listeners_sha256': hashlib.sha256(listeners.encode()).hexdigest(),
            'host_namespace': [os.stat('/proc/self/ns/net').st_dev,os.stat('/proc/self/ns/net').st_ino]}


def capsule_guard():
    require(str(ROOT).startswith('/opt/resolv-c2-native-'), 'Use the root-installed capsule')
    manifest_path = ROOT/'capsule.json'
    for p in (ROOT,manifest_path):
        st=p.stat(); require(st.st_uid==0 and not st.st_mode & 0o022)
    manifest=json.loads(manifest_path.read_text())
    for name, expected in manifest['files'].items():
        p=ROOT/name; require(p.resolve().is_relative_to(ROOT) and not p.is_symlink())
        st=p.stat(); require(st.st_uid==0 and not st.st_mode & 0o022)
        for parent in p.parents:
            if parent==ROOT:break
            st=parent.stat();require(st.st_uid==0 and not st.st_mode & 0o022)
        require(hashlib.sha256(p.read_bytes()).hexdigest()==expected)
    return manifest


def namespace_command(user, command):
    return ['/usr/sbin/ip','netns','exec',NAMESPACE,'/usr/sbin/runuser','-u',user,'--',*command]


def create():
    info=preflight()
    require(all(info['tools'].values()) and info['vector_control_present'] and info['posix_acl_library'])
    require('18.7' in info['postgres_version'])
    require(not info['namespace_collision'] and not info['path_collisions'], 'C2 resource collision')
    initial=os.stat('/proc/1/ns/net'); current=os.stat('/proc/self/ns/net')
    require((current.st_dev,current.st_ino)==(initial.st_dev,initial.st_ino),
            'Create must start from the host operator namespace')
    # New-inode modes/ACLs are explicit, not filtered by an inherited umask.
    from evaluation.c2_control_access import private_directory,configure_new
    account=pwd.getpwnam('postgres')
    private_directory(PGDATA,account.pw_uid,account.pw_gid)
    private_directory(CONTROL,0,0)
    private_directory(SOCKET,account.pw_uid,account.pw_gid)
    private_directory(CONTROL+'/evidence',account.pw_uid,account.pw_gid)
    run(['/usr/sbin/ip','netns','add',NAMESPACE])
    run(['/usr/sbin/ip','-n',NAMESPACE,'link','set','lo','up'])
    run(['/usr/sbin/runuser','-u','postgres','--',BIN+'initdb','-D',PGDATA,
         '--encoding=UTF8','--auth-local=peer','--auth-host=scram-sha-256'])
    with Path(PGDATA,'postgresql.conf').open('a') as out:
        out.write("\nport=55433\nlisten_addresses='127.0.0.1'\n"
            f"unix_socket_directories='{SOCKET}'\npassword_encryption='scram-sha-256'\n"
            "max_connections=32\nstatement_timeout='2s'\nlock_timeout='250ms'\nidle_in_transaction_session_timeout='5s'\ntransaction_timeout='5s'\n")
    from db.knowledge_worker_attestation import expected_hba
    lines=[]
    for kind,dbs,users,address,mask,method in expected_hba():
        fields=[kind,','.join(dbs),','.join(users)]
        if kind=='host': fields += [address,mask]
        lines.append(' '.join(fields+[method]))
    Path(PGDATA,'pg_hba.conf').write_text('\n'.join(lines)+'\n')
    control=run(['/usr/sbin/runuser','-u','postgres','--',BIN+'pg_controldata',PGDATA],
                capture_output=True,text=True).stdout
    pin=next(line.split(':',1)[1].strip() for line in control.splitlines()
             if line.startswith('Database system identifier:'))
    require(pin.isdigit() and pin!=OLD_PIN)
    ns=os.stat('/run/netns/'+NAMESPACE); data=os.stat(PGDATA)
    value=dict(version=1,namespace=NAMESPACE,namespace_device=ns.st_dev,namespace_inode=ns.st_ino,
               pgdata=PGDATA,socket=SOCKET,data_device=data.st_dev,data_inode=data.st_ino,
               system_identifier=pin,source_commit=capsule_guard()['revision'],
               host_before=info)
    write_private(RECEIPT,value); os.chmod(RECEIPT,0o400)
    configure_new(pin,value['source_commit'])
    print(json.dumps(value,sort_keys=True))


def admin(database, pin):
    require(database in (*DATABASES,'postgres'))
    value=receipt(); require(pin==value['system_identifier'])
    from sqlalchemy import create_engine,text
    from sqlalchemy.engine import URL
    from sqlalchemy.pool import NullPool
    engine=create_engine(URL.create('postgresql+psycopg2',username='postgres',database=database,
        query={'host':SOCKET,'port':'55433'}),poolclass=NullPool,hide_parameters=True,
        connect_args={'options':'-c statement_timeout=30000 -c lock_timeout=10000 -c transaction_timeout=120000'})
    with engine.connect() as conn:
        row=conn.execute(text("SELECT current_user,session_user,current_setting('port'),"
            "current_setting('data_directory'),system_identifier::text FROM pg_control_system()")).one()
        require(tuple(row)==('postgres','postgres','55433',PGDATA,pin))
    return engine


def roles_sql():
    from db.knowledge_worker_security import ROLES,READER,pilot_logins
    parts=['CREATE ROLE venkat LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE',
           'CREATE ROLE resolv_app NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE']
    for name in ROLES:
        parts.append(f'CREATE ROLE {name} NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE')
    parts.append('GRANT resolv_knowledge_security_owner,resolv_knowledge_binding_reader TO venkat WITH INHERIT FALSE,SET TRUE,ADMIN FALSE')
    for database in DATABASES:
        for login in pilot_logins(database):
            parts += [f'CREATE ROLE {login} NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2',
                      f'GRANT {READER} TO {login} WITH INHERIT TRUE,SET FALSE,ADMIN FALSE',
                      f"ALTER ROLE {login} VALID UNTIL '{(datetime.now(timezone.utc)+timedelta(hours=23)).isoformat()}'",
                     ]
    return parts


def db_action(action,pin,output=None):
    from sqlalchemy import text
    from db.knowledge_worker_security import BLOCKED_CATALOG_ROUTINES,pilot_logins
    from db.knowledge_worker_attestation import collect_attestation
    engine=admin('postgres',pin)
    try:
        if action=='setup':
            with engine.begin() as conn:
                for sql in roles_sql(): conn.exec_driver_sql(sql)
            with engine.connect().execution_options(isolation_level='AUTOCOMMIT') as conn:
                for database in DATABASES:
                    conn.exec_driver_sql(f'CREATE DATABASE {database} OWNER venkat TEMPLATE template0')
            with engine.begin() as conn:
                for database in ('postgres','template0','template1',*DATABASES):
                    conn.exec_driver_sql(f'REVOKE ALL ON DATABASE {database} FROM PUBLIC')
                for database in DATABASES:
                    conn.exec_driver_sql(f'GRANT CONNECT ON DATABASE {database} TO '+','.join(pilot_logins(database)))
            for database in DATABASES:
                child=admin(database,pin)
                try:
                    with child.begin() as conn:
                        conn.exec_driver_sql("CREATE EXTENSION vector WITH SCHEMA public VERSION '0.8.1'")
                        conn.exec_driver_sql('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
                        conn.exec_driver_sql('GRANT EXECUTE ON ALL ROUTINES IN SCHEMA public TO venkat,resolv_app')
                        conn.exec_driver_sql('REVOKE EXECUTE ON ALL ROUTINES IN SCHEMA public FROM PUBLIC,resolv_knowledge_reader')
                        for role in ('venkat','resolv_knowledge_security_owner','resolv_knowledge_binding_reader'):
                            conn.exec_driver_sql(f'ALTER DEFAULT PRIVILEGES FOR ROLE {role} REVOKE EXECUTE ON ROUTINES FROM PUBLIC')
                        conn.exec_driver_sql('ALTER DEFAULT PRIVILEGES FOR ROLE venkat IN SCHEMA public GRANT EXECUTE ON ROUTINES TO resolv_app')
                        routines=conn.execute(text("SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='pg_catalog' AND p.proname=ANY(:names)"),{'names':list(BLOCKED_CATALOG_ROUTINES)}).scalars()
                        for signature in routines:
                            conn.exec_driver_sql('GRANT EXECUTE ON FUNCTION '+signature+' TO venkat,resolv_app')
                            conn.exec_driver_sql('REVOKE EXECUTE ON FUNCTION '+signature+' FROM PUBLIC,resolv_knowledge_reader')
                finally: child.dispose()
        elif action in ('attest','snapshot','inventory'):
            with engine.connect().execution_options(isolation_level='REPEATABLE READ') as conn:
                tx=conn.begin()
                try:
                    conn.exec_driver_sql('SET TRANSACTION READ ONLY')
                    report=collect_attestation(conn,expected_system_identifier=pin)
                    report['active_workers']=[list(r) for r in conn.exec_driver_sql("SELECT pid,usename,datname,state FROM pg_stat_activity WHERE usename LIKE 'resolv_m3%' ORDER BY pid")]
                finally: tx.rollback()
            if action=='inventory':
                report={'receipt':receipt(), 'attestation':report, 'inventories':{}}
                for database in DATABASES:
                    child=admin(database,pin)
                    try:
                        with child.connect().execution_options(isolation_level='REPEATABLE READ') as conn:
                            tx=conn.begin()
                            try:
                                conn.exec_driver_sql('SET TRANSACTION READ ONLY')
                                report['inventories'][database]=inventory(conn)
                            finally: tx.rollback()
                    finally: child.dispose()
            require(output is not None and Path(output).parent==Path(CONTROL+'/evidence'))
            write_private(output,report)
        elif action=='passwords':
            with engine.connect() as conn:
                for database in DATABASES:
                    for login in pilot_logins(database):
                        if login.endswith(('a1','a3','b1','unbound')):
                            fresh=conn.execute(text('SELECT NOT rolcanlogin AND rolpassword IS NULL FROM pg_authid WHERE rolname=:login'),{'login':login}).scalar_one()
                            require(fresh, 'Password setup is one-shot; stop on an existing credential')
            for database in DATABASES:
                for login in pilot_logins(database):
                    if login.endswith(('a1','a3','b1','unbound')):
                        # Same psql session pins the server before its interactive
                        # password command. No plaintext SQL/argv/env password.
                        guard=("DO $$ BEGIN IF (SELECT system_identifier::text FROM pg_control_system())"
                               f"<>'{pin}' OR current_setting('data_directory')<>'{PGDATA}' THEN "
                               "RAISE EXCEPTION 'wrong C2 server'; END IF; END $$")
                        run(['/usr/bin/psql','-X','-v','ON_ERROR_STOP=1','-h',SOCKET,'-p','55433',
                             '-U','postgres','-d','postgres','-c',guard,'-c','\\password '+login])
        elif action=='enable':
            # Refuse early/repeated activation. Observe exact NEW seeded graphs
            # before the one atomic cluster-role activation transaction.
            for database in DATABASES:
                child=admin(database,pin)
                try:
                    with child.connect() as conn:
                        prefix='resolv_m3f_' if database==DATABASES[0] else 'resolv_m3u_'
                        actual=conn.exec_driver_sql('SELECT login_name::text,tenant_id,binding_generation,state FROM knowledge_security.worker_bindings ORDER BY login_name').all()
                        expected=[(prefix+'a1','c2-tenant-a',1,'active'),(prefix+'a3','c2-tenant-revoked',1,'active'),(prefix+'b1','c2-tenant-b',1,'active')]
                        require([tuple(r) for r in actual]==expected,'New controlled binding setup required')
                        for login in pilot_logins(database):
                            if login.endswith(('a1','a3','b1','unbound')):
                                eligible=conn.execute(text("SELECT NOT rolcanlogin AND rolpassword LIKE 'SCRAM-SHA-256$%' AND rolvaliduntil>statement_timestamp()+interval '15 minutes' AND rolvaliduntil<=statement_timestamp()+interval '24 hours' FROM pg_authid WHERE rolname=:login"),{'login':login}).scalar_one()
                                require(eligible, 'New disabled SCRAM credential with bounded expiry required')
                finally:child.dispose()
            with engine.begin() as conn:
                for database in DATABASES:
                    for login in pilot_logins(database):
                        if login.endswith(('a1','a3','b1','unbound')):
                            # Guard issuance requires NOLOGIN first; enable only
                            # after migrate/seed and interactive password setup.
                            conn.exec_driver_sql('ALTER ROLE '+login+' LOGIN')
        elif action=='disable':
            with engine.begin() as conn:
                for database in DATABASES:
                    for login in pilot_logins(database):
                        conn.exec_driver_sql('ALTER ROLE '+login+' NOLOGIN')
        else:
            raise RuntimeError('Unknown operator DB action')
    finally: engine.dispose()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=['preserve','preflight','create','start','setup','passwords','attest','snapshot','inventory','enable','disable','stop','db-child'])
    parser.add_argument('--ack'); parser.add_argument('--pin'); parser.add_argument('--output')
    parser.add_argument('--action',choices=['setup','passwords','attest','snapshot','inventory','enable','disable'])
    args=parser.parse_args()
    if args.phase=='preflight':
        print(json.dumps(preflight(),sort_keys=True)); return
    capsule_guard(); require(args.ack==ACK)
    if args.phase=='db-child':
        require(os.getuid()==pwd.getpwnam('postgres').pw_uid)
        db_action(args.action,args.pin,args.output); return
    require(os.getuid()==0, 'Operator launcher requires reviewed sudo invocation')
    if args.phase=='create': create(); return
    if args.phase=='preserve':
        value=json.loads(Path(RECEIPT).read_text())
        require(value['system_identifier']==args.pin and args.pin!=OLD_PIN)
        info=preflight()
        for field in ('host_namespace','host_listeners_sha256'):
            require(info[field]==value['host_before'][field], 'Host preservation observation changed')
        print('Host namespace/listener preservation observations match; no old DB queried.')
        return
    # Enter only the fixed namespace and invoke fixed root-owned source.
    command=['/usr/bin/env','-i',*['%s=%s'%x for x in ENV.items()],sys.executable,'-I','-B',str(Path(__file__).resolve())]
    if args.phase in ('start','stop'):
        value=json.loads(Path(RECEIPT).read_text())
        require(value['system_identifier']==args.pin and args.pin!=OLD_PIN)
        ns=os.stat('/run/netns/'+NAMESPACE)
        require((ns.st_dev,ns.st_ino)==(value['namespace_device'],value['namespace_inode']))
        data=os.stat(PGDATA); require((data.st_dev,data.st_ino)==(value['data_device'],value['data_inode']))
        pg=[BIN+'pg_ctl','-D',PGDATA,'-w',args.phase]
        if args.phase=='start':
            occupied=run(['/usr/sbin/ip','netns','exec',NAMESPACE,'/usr/bin/ss','-ltnH','sport = :55433'],capture_output=True,text=True).stdout
            require(not occupied and not Path(SOCKET+'/.s.PGSQL.55433').exists(), 'C2 internal port/socket collision')
            pg += ['-l',PGDATA+'/server.log']
        run(namespace_command('postgres',pg)); return
    require(args.pin is not None and args.pin!=OLD_PIN)
    child=command+['db-child','--ack',ACK,'--pin',args.pin,'--action',args.phase]
    if args.output: child += ['--output',args.output]
    run(namespace_command('postgres',child))


if __name__=='__main__':
    try: main()
    except Exception:
        raise SystemExit('C2 operator phase failed; stop and inspect private evidence. No automatic repair.') from None
