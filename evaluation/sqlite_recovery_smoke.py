"""Synthetic SQLite backup smoke; explicitly NOT PostgreSQL/Supabase DR qualification."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def main():
    out=Path('docs/backend-release/evidence/phase2/sqlite-recovery.json')
    with tempfile.TemporaryDirectory(prefix='resolv-recovery-synthetic-') as directory:
        source=Path(directory)/'source.db'; backup=Path(directory)/'backup.db'; restored=Path(directory)/'restored.db'
        env=dict(os.environ,DATABASE_URL='sqlite:///'+str(source),TOOLS_MODE='mock',LIVE_REFUNDS_ENABLED='0',KNOWLEDGE_EMBEDDINGS='none',PINECONE_API_KEY='')
        seed='''
from db.session import init_db,SessionLocal,ensure_schema
from db.models import SessionRow,CaseRow,WorkflowRunRow
from controlplane.provenance import provenance_scope
from controlplane.knowledge import store_text
init_db()
for tenant,origin in [('synthetic-a','LIVE'),('synthetic-b','TEST')]:
 with provenance_scope(origin),SessionLocal() as db:
  db.add(SessionRow(session_id=tenant,tenant_id=tenant,customer_id=tenant));db.flush()
  db.add(CaseRow(case_id=tenant,session_id=tenant,tenant_id=tenant,customer_id=tenant));db.flush()
  db.add(WorkflowRunRow(id=tenant,tenant_id=tenant,case_id=tenant,workflow_name='refund',status='waiting_input'));db.commit()
 store_text(tenant,'Returns','returns','1. Returns are accepted within thirty days when unused and in original packaging.')
ensure_schema()
'''
        subprocess.run([sys.executable,'-B','-c',seed],env=env,check=True,capture_output=True)
        start=time.perf_counter()
        with sqlite3.connect(source) as src, sqlite3.connect(backup) as dest:
            src.backup(dest)
        backup_seconds=time.perf_counter()-start
        start=time.perf_counter()
        with sqlite3.connect(backup) as src, sqlite3.connect(restored) as dest:
            src.backup(dest)
        restore_seconds=time.perf_counter()-start
        with sqlite3.connect(source) as src,sqlite3.connect(restored) as dest:
            tables=[r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            counts={t:src.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tables}
            assert counts=={t:dest.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tables}
            assert dest.execute('SELECT count(*) FROM cases c JOIN sessions s ON s.session_id=c.session_id WHERE c.tenant_id<>s.tenant_id').fetchone()[0]==0
            assert dest.execute('SELECT count(*) FROM knowledge_documents WHERE active_version_id IS NOT NULL').fetchone()[0]==2
            assert dest.execute("SELECT count(*) FROM cases WHERE provenance='TEST'").fetchone()[0]==1
        env['DATABASE_URL']='sqlite:///'+str(restored)
        verify='''
from db.session import init_db,ensure_schema
from db.migrate import verify_schema
from rag.managed import TenantRetriever
init_db();verify_schema();ensure_schema()
for tenant in ('synthetic-a','synthetic-b'):
 docs=TenantRetriever().retrieve('returns original packaging',metadata_filter={'tenant_id':tenant})
 assert docs and all(d.metadata['tenant_id']==tenant for d in docs)
assert not TenantRetriever().retrieve('returns',metadata_filter={'tenant_id':'absent'})
'''
        subprocess.run([sys.executable,'-B','-c',verify],env=env,check=True,capture_output=True)
        out.write_text(json.dumps({'engine':'SQLite synthetic smoke only','backup_bytes':backup.stat().st_size,
            'backup_seconds':backup_seconds,'restore_seconds':restore_seconds,'row_counts':counts,
            'source_preserved':True,'restored_schema_and_retrieval':'PASS','postgresql_rls':'NOT EXECUTED',
            'postgresql_recovery':'NOT EXECUTED','supabase_recovery':'NOT EXECUTED'},indent=2))
        print('SQLite-only recovery smoke PASS; PostgreSQL recovery NOT EXECUTED')


if __name__=='__main__':main()
