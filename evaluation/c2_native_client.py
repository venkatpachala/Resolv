"""Explicit namespace-local migration/fixture/review CLI, never runtime workers.

Only owner-authorized new resources. No native work occurs during import.
"""
import argparse
from dataclasses import asdict
from datetime import datetime,timezone
import getpass
import os
from pathlib import Path
import subprocess
from uuid import uuid4

from evaluation.c2_native_support import (
    ACK,DATABASES,digest,inventory,load_private,owner_engine,profile_target,receipt,require,write_private,
    require_client_identity,
)


def guard():
    require(os.getuid()!=0 and os.getenv('C2_NATIVE_ACK')==ACK)
    require_client_identity()
    control=receipt()
    actual=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    require(actual==control['source_commit'], 'Worktree/capsule revision mismatch')
    require(not subprocess.check_output(['git','diff','--name-only','HEAD']).strip(), 'Dirty tracked source')
    require(os.getenv('C2_NEW_CLUSTER_PIN')==control['system_identifier'])
    from db.knowledge_worker_attestation import validate_attestation
    validate_attestation(load_private(os.environ['C2_ATTESTATION_FILE']),
                         expected_system_identifier=control['system_identifier'])
    return control


def migrate():
    from db.migrate import apply_migrations,verify_schema
    for database in DATABASES:
        engine=owner_engine(database)
        try:
            from sqlalchemy import inspect
            require(not inspect(engine).get_table_names(), 'New empty C2 database required')
            apply_migrations(engine,through_revision='008_knowledge_worker_security')
            verify_schema(engine,through_revision='008_knowledge_worker_security')
        finally:engine.dispose()


def seed():
    from sqlalchemy import text
    from db import models
    from db.models import TenantAccountRow
    from tests.knowledge_processing_schema_fixtures import (
        source,owned_job,attempt_graph,embedding_graph,Q)
    from db.knowledge_worker_security import OWNER
    for database in DATABASES:
        engine=owner_engine(database)
        try:
            with engine.connect() as conn:
                require(conn.execute(text('SELECT count(*) FROM tenants')).scalar_one()==0,
                        'Fixture seed is one-shot; never clears existing tenants')
            for label in ('a','b','revoked'):
                tenant='c2-tenant-'+label
                with engine.begin() as conn:
                    conn.execute(TenantAccountRow.__table__.insert().values(id=tenant))
                    graph=embedding_graph(conn,attempt_graph(conn,owned_job(conn,tenant)))
                    conn.execute(Q.insert().values(id=uuid4().hex,tenant_id=tenant,job_id=graph['job'],
                        attempt_id=graph['attempt'],fence_generation=1,operation_kind='embedding.batch-v1',
                        operation_key='c2-synthetic',operation_fingerprint='a'*64,state='reserved',
                        calls_ceiling=1,embedding_tokens_ceiling=22,vector_bytes_ceiling=16,
                        reserved_at=datetime.now(timezone.utc).replace(tzinfo=None)))
                    # A second legacy source uses bounded UTF-8/quote/backslash
                    # identifiers to exercise native JSON wire limits. It does
                    # not enter a processing-request DTO or public API.
                    from controlplane.knowledge_processing.canonical import text_sha256
                    sid=uuid4().hex;did='c2-ñ-"-\\-'+uuid4().hex
                    checksum=text_sha256('Synthetic C2 policy.')
                    conn.execute(models.KnowledgeSnapshotRow.__table__.insert().values(id=sid,tenant_id=tenant,filename='C2 fixture',status='ingested'))
                    conn.execute(models.KnowledgeContentRow.__table__.insert().values(id=sid,tenant_id=tenant,pdf=b'',chunks_json=[],sha256=checksum))
                    conn.execute(models.KnowledgeDocumentRow.__table__.insert().values(id=did,tenant_id=tenant,title='C2 fixture',active_version_id=None))
                    conn.execute(models.KnowledgeVersionRow.__table__.insert().values(id=sid,tenant_id=tenant,document_id=did,source_type='text',content_digest=checksum))
                    conn.execute(models.KnowledgeDocumentRow.__table__.update().where(models.KnowledgeDocumentRow.id==did).values(active_version_id=sid))
                    conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
                    conn.exec_driver_sql('SET CONSTRAINTS ALL DEFERRED')
                suffix={'a':'a1','b':'b1','revoked':'a3'}[label]
                login=('resolv_m3f_' if database==DATABASES[0] else 'resolv_m3u_')+suffix
                with engine.connect().execution_options(isolation_level='SERIALIZABLE') as conn:
                    with conn.begin():
                        conn.exec_driver_sql('SET LOCAL ROLE '+OWNER)
                        conn.execute(text("INSERT INTO knowledge_security.worker_bindings "
                            "(login_oid,login_name,tenant_id,binding_generation,issue_reason,change_ref,valid_until) "
                            "SELECT oid,rolname,:tenant,1,'initial','c2-native-fixture',rolvaliduntil "
                            "FROM pg_roles WHERE rolname=:login"),{'tenant':tenant,'login':login})
        finally:engine.dispose()


def review(candidate_path,profiles_path,secrets_path,review_path):
    """Interactive human approval, never auto-bless the captured inventory."""
    control=guard(); candidate=load_private(candidate_path)
    require(candidate['receipt']==control)
    from db.knowledge_worker_attestation import validate_attestation
    validate_attestation(candidate['attestation'],expected_system_identifier=control['system_identifier'])
    require(set(candidate['inventories'])==set(DATABASES))
    # Operator reviews full JSON + canonical DDL before the exact approval text.
    require(input('After reviewing every CHECK/index/HBA definition, type CHECKS-INDEXES-HBA-REVIEWED: ')
            =='CHECKS-INDEXES-HBA-REVIEWED')
    targets=[]; secrets={}
    from controlplane.knowledge_processing.worker_security import (
        CredentialReference,ReviewedLocalWorkerProfile,TrustedWorkerTarget,WorkerResourceBounds)
    for database in DATABASES:
        engine=owner_engine(database)
        try:
            with engine.connect() as conn:
                require(inventory(conn)==candidate['inventories'][database], 'Inventory changed since review')
                for suffix,label in [('a1','a'),('b1','b'),('a3','revoked'),('unbound','unbound')]:
                    login=('resolv_m3f_' if database==DATABASES[0] else 'resolv_m3u_')+suffix
                    from sqlalchemy import text
                    oid=conn.execute(text('SELECT oid FROM pg_roles WHERE rolname=:login'),{'login':login}).scalar_one()
                    ref=CredentialReference(str(uuid4()),str(uuid4())); authority=str(uuid4())
                    profile=ReviewedLocalWorkerProfile(str(uuid4()),authority,control['system_identifier'],
                        database,'c2-tenant-'+label,login,oid,1,ref,
                        transport='namespace-loopback-tcp-scram',port=55433,
                        namespace_name='resolv_c2',namespace_device=control['namespace_device'],
                        namespace_inode=control['namespace_inode'],
                        host_namespace_device=control['host_before']['host_namespace'][0],
                        host_namespace_inode=control['host_before']['host_namespace'][1])
                    target=TrustedWorkerTarget(authority,profile.tenant_id,login,database,oid,1,ref,
                        WorkerResourceBounds(100,65536,4096,100,5000,2000,250),profile)
                    targets.append(asdict(target))
                    password=getpass.getpass('Repeat NEW synthetic credential for '+login+': ')
                    require(bool(password)); secrets[ref.reference_id]=password
        finally:engine.dispose()
    candidate['operator_review']='CHECKS-INDEXES-HBA-REVIEWED'
    profiles={'receipt':control,'targets':targets}
    candidate['profiles_sha256']=digest(profiles)
    write_private(profiles_path,profiles)
    write_private(secrets_path,secrets)
    write_private(review_path,candidate)
    print('C2_REVIEW_SHA256='+digest(candidate))


def cleanup():
    from sqlalchemy import text
    from db.knowledge_worker_security import OWNER
    for database in DATABASES:
        engine=owner_engine(database)
        try:
            with engine.connect().execution_options(isolation_level='SERIALIZABLE') as conn:
                with conn.begin():
                    conn.exec_driver_sql('SET LOCAL ROLE '+OWNER)
                    conn.execute(text("UPDATE knowledge_security.worker_bindings SET state='revoked',"
                        "revoked_at=statement_timestamp(),revoked_by=SESSION_USER,"
                        "revoke_reason='qualification_cleanup' WHERE state='active'"))
        finally:engine.dispose()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=['migrate','seed','review','cleanup'])
    for name in ('candidate','profiles','secrets','review'):parser.add_argument('--'+name)
    args=parser.parse_args();guard()
    if args.phase=='migrate':migrate()
    elif args.phase=='seed':seed()
    elif args.phase=='cleanup':cleanup()
    else:review(args.candidate,args.profiles,args.secrets,args.review)


if __name__=='__main__':
    try:main()
    except Exception:
        raise SystemExit('C2 client phase failed; stop without automatic remediation.') from None
