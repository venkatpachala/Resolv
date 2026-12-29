"""Section 3 knowledge qualification on the fixed disposable PostgreSQL fixture."""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
import json
import os
import secrets


def _operation(tenant, action, identity, revision, ready):
    from controlplane.tenant_context import use_tenant
    from controlplane.knowledge_review import confirm
    from controlplane.knowledge_versions import VersionConflict, deactivate, restore
    from controlplane.knowledge import store_text
    ready.wait(timeout=15)
    with use_tenant(tenant):
        try:
            if action == 'confirm':
                return 200, confirm(tenant, identity, revision)['active_version_id']
            if action == 'restore':
                return 200, restore(tenant,identity[0],identity[1],revision)['active_version_id']
            if action == 'edit':
                return 200, store_text(tenant,'Race','other',identity[1],document_id=identity[0],expected_revision=revision)['id']
            if action == 'delete':
                return 200, deactivate(tenant, identity, revision)['active_version_id']
            result = store_text(tenant,'Concurrent source','other','Shipping takes seven days after dispatch.',draft=True)
            return 200, result['id']
        except VersionConflict:
            return 409, None


def race(tenant, operations):
    ctx = get_context('spawn')
    with ctx.Manager() as manager:
        ready = manager.Barrier(2)
        with ProcessPoolExecutor(2, mp_context=ctx) as pool:
            jobs = [pool.submit(_operation,tenant,*operation,ready) for operation in operations]
            return [job.result(timeout=30) for job in jobs]


def main():
    from sqlalchemy.engine import make_url
    from sqlalchemy import text, select, func
    url=make_url(os.environ['POSTGRES_TEST_ADMIN_URL'])
    if (url.host,url.port,url.database,url.username) != ('127.0.0.1',55432,'d2c_test','testadmin'):
        raise RuntimeError('Dedicated disposable PostgreSQL d2c_test required')
    os.environ.update(DATABASE_URL=url.set(username='d2c_test_app',password='integration-test-only').render_as_string(hide_password=False),
                      APP_ENV='test',AUTH_EMAIL_MODE='capture',TOOLS_MODE='mock',LIVE_REFUNDS_ENABLED='0',
                      KNOWLEDGE_EMBEDDINGS='none',OPS_SESSION_SECRET=secrets.token_hex(32))
    from controlplane import knowledge_review as review
    from controlplane.knowledge import store_text, knowledge_signature
    from controlplane.knowledge_versions import restore
    from controlplane.tenant_context import use_tenant
    from controlplane.profile import setup, lock_config, save_settings
    from gateway.contracts import BrandSettingsUpdate
    from db.models import KnowledgeDocumentRow, KnowledgeVersionRow, PlatformTenantRow
    from db.session import SessionLocal, engine
    from identity.accounts import signup
    from rag.managed import TenantRetriever

    checks={}
    with engine.connect() as db:
        assert db.execute(text('SELECT current_user,rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user')).one() == ('d2c_test_app',False,False)
        for table in ('knowledge_documents','knowledge_snapshots','knowledge_contents','knowledge_versions'):
            assert db.scalar(text('SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE oid=to_regclass(:table)'),{'table':table})
    checks['restricted_role_and_force_rls']='PASS'
    tenant=signup(uuid4().hex+'@example.test','synthetic-password')['tenant_id']
    other=signup(uuid4().hex+'@example.test','synthetic-password')['tenant_id']
    with use_tenant(tenant):
        source=store_text(tenant,'Returns','returns','Returns require original packaging within thirty days.')
        a=store_text(tenant,'Returns','returns','Returns require inspection within seven days.',draft=True,document_id=source['document_id'],expected_revision=1)
        b=store_text(tenant,'Returns','returns','Returns require a receipt within fourteen days.',draft=True,document_id=source['document_id'],expected_revision=1)
        assert review.policy(tenant,source['document_id'])['active_version_id']==source['id']
    outcomes=race(tenant,[('confirm',a['id'],1),('confirm',b['id'],1)])
    assert sorted(code for code,_ in outcomes)==[200,409]
    active=next(identity for code,identity in outcomes if code==200)
    checks['cross_process_competing_confirmation']='PASS: exactly one publication and one stale denial'
    outcomes=race(tenant,[('confirm',active,1),('confirm',active,1)])
    assert outcomes==[(200,active),(200,active)]
    with use_tenant(tenant), SessionLocal() as db:
        assert db.get(KnowledgeDocumentRow,source['document_id']).revision==2
        assert db.scalar(select(func.count()).select_from(KnowledgeVersionRow).where(KnowledgeVersionRow.document_id==source['document_id']))==3
    checks['cross_process_idempotent_retry']='PASS: no revision or version duplication'
    outcomes=race(tenant,[('import','',0),('import','',0)])
    assert outcomes[0]==outcomes[1] and outcomes[0][0]==200
    checks['cross_process_import_deduplication']='PASS: identical draft identity'
    with use_tenant(other), SessionLocal() as db:
        assert db.get(KnowledgeDocumentRow,source['document_id']) is None
        assert db.execute(text('UPDATE knowledge_documents SET deleted=true WHERE id=:id'),{'id':source['document_id']}).rowcount==0
        db.rollback()
    checks['foreign_read_and_sql_write_denial']='PASS'
    with use_tenant(tenant):
        candidate=store_text(tenant,'Returns','returns','Returns require sealed packaging.',draft=True,document_id=source['document_id'],expected_revision=2)
        real_activate=review.activate
        def fault(*args,**kwargs):
            real_activate(*args,**kwargs)
            raise RuntimeError('synthetic post-activation fault')
        with patch.object(review,'activate',fault):
            try:review.confirm(tenant,candidate['id'],2)
            except RuntimeError:pass
            else:raise AssertionError('fault not injected')
        assert review.policy(tenant,source['document_id'])['active_version_id']==active
        assert review.review(tenant,candidate['id'])['status']=='draft'
        assert review.confirm(tenant,candidate['id'],2)['revision']==3
    checks['publication_rollback_and_retry']='PASS: pointer and draft restored atomically'
    with use_tenant(tenant), SessionLocal() as db:
        save_settings(db,tenant,BrandSettingsUpdate(brand_name="Knowledge fixture",website_url="shop.example.test",support_email="support@example.test"))
        db.commit()
    with use_tenant(tenant), SessionLocal() as db:
        _,config=lock_config(db,tenant)
        values=dict(config.config_json or {})
        values['setup_progress']={**values.get('setup_progress',{}),'test_accepted':True,'accepted_knowledge_signature':knowledge_signature(db,tenant)}
        config.config_json=values
        db.commit()
    with use_tenant(tenant):
        with SessionLocal() as db:
            assert setup(db,tenant).test_accepted
        store_text(tenant,"Unpublished note","other","A saved draft must not invalidate current Test acceptance.",draft=True)
        with SessionLocal() as db:
            assert setup(db,tenant).test_accepted
        restore(tenant,source['document_id'],source['id'],3)
        docs=TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
        assert docs and all(d.metadata['knowledge_snapshot']==source['id'] for d in docs)
        from controlplane.knowledge_versions import deactivate
        deactivate(tenant,source['document_id'],4)
        assert not TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
        with SessionLocal() as db:
            assert not setup(db,tenant).test_accepted
    checks['restore_delete_retrieval_and_acceptance_invalidation']='PASS'
    with use_tenant(tenant):
        race_source=store_text(tenant,'Race','other','The amberproof return receipt is required.')
        unaffected=store_text(tenant,'Independent','shipping','The violetproof delivery window is five days.')
    edits=race(tenant,[('edit',(race_source['document_id'],'The cobaltproof receipt is required.'),1),
                       ('edit',(race_source['document_id'],'The silverproof receipt is required.'),1)])
    assert sorted(code for code,_ in edits)==[200,409]
    checks['cross_process_conflicting_edits']='PASS: one committed replacement; loser transaction rolled back'
    outcomes=race(tenant,[('restore',(race_source['document_id'],race_source['id']),2),
                          ('delete',race_source['document_id'],2)])
    assert sorted(code for code,_ in outcomes)==[200,409]
    with use_tenant(tenant):
        result=review.policy(tenant,race_source['document_id'])
        assert result['revision']==3
        assert review.policy(tenant,unaffected['document_id'])['active_version_id']==unaffected['id']
        with SessionLocal() as db:
            assert db.scalar(select(func.count()).select_from(KnowledgeVersionRow).where(KnowledgeVersionRow.document_id==race_source['document_id']))==2
    checks['cross_process_restore_delete_and_unrelated_document']='PASS: one revision winner; independent document unchanged'
    report={'status':'PASS','scope':'disposable restricted PostgreSQL 18; separate spawned processes',
            'checks':checks,'external_models':'NOT EXECUTED','hosted_database':'NOT EXECUTED'}
    output=Path(os.getenv('POSTGRES_KNOWLEDGE_OUTPUT','artifacts/batch3/postgres-knowledge.json'))
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
