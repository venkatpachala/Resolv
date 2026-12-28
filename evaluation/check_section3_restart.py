"""Actual gateway restart against a newly created synthetic SQLite database only."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import requests


def main():
    with tempfile.TemporaryDirectory(prefix='resolv-section3-restart-') as directory:
        root=Path(directory)
        from cryptography.fernet import Fernet
        values=dict(DATABASE_URL='sqlite:///'+str(root/'restart.db'), MIGRATION_DATABASE_URL='',
                    APP_ENV='test',TOOLS_MODE='mock',AUTH_EMAIL_MODE='capture',KNOWLEDGE_EMBEDDINGS='none',
                    PYTHON_DOTENV_DISABLED='1',PINECONE_API_KEY='',OPENAI_API_KEY='unconfigured',
                    LLM_PROVIDER='openai',SUPERVISOR_MODEL='gpt-4o-mini',PLANNER_MODEL='gpt-4o-mini',QA_MODEL='gpt-4o-mini',
                    OPS_SESSION_SECRET=secrets.token_hex(32),CREDENTIAL_ENCRYPTION_KEYS=Fernet.generate_key().decode(),
                    RESOLV_GOOGLE_OAUTH_ENABLED='0',LIVE_REFUNDS_ENABLED='0',COOKIE_SECURE='0',SMTP_HOST='',
                    LANGCHAIN_TRACING_V2='false',LANGSMITH_TRACING='false')
        os.environ.update(values)
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));port=listener.getsockname()[1]
        base=f'http://127.0.0.1:{port}'
        values.update(PUBLIC_APP_URL=base,TRUSTED_BROWSER_ORIGINS=base)
        os.environ.update(values)
        from db.session import init_db, SessionLocal, engine
        from identity.accounts import signup
        from controlplane.tenant_context import use_tenant
        from controlplane.knowledge import store_text
        from controlplane.profile import save_settings
        from gateway.contracts import BrandSettingsUpdate
        init_db()
        email=secrets.token_hex(10)+'@example.test';password=secrets.token_urlsafe(20)
        tenant=signup(email,password)['tenant_id']
        with use_tenant(tenant),SessionLocal() as db:
            save_settings(db,tenant,BrandSettingsUpdate(brand_name='Restart fixture',website_url='shop.example.test',support_email='support@example.test'))
            db.commit()
        with use_tenant(tenant):
            active=store_text(tenant,'Active policy','other','Returns require an amberproof receipt.')
            draft=store_text(tenant,'Active policy','other','Returns require a cobaltproof receipt.',draft=True,
                             document_id=active['document_id'],expected_revision=1)
        engine.dispose()
        logpath=Path(os.getenv('SECTION3_RESTART_LOG','artifacts/batch3/audit-restart-server.log'))
        logpath.parent.mkdir(parents=True,exist_ok=True)
        def start(output):
            child=subprocess.Popen([sys.executable,'-m','uvicorn','gateway.main:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],
                env=dict(os.environ,**values),stdout=output,stderr=subprocess.STDOUT)
            for _ in range(80):
                if child.poll() is not None:raise RuntimeError('Disposable gateway stopped during startup')
                try:
                    if requests.get(base+'/health',timeout=1).status_code==200:return child
                except requests.RequestException:pass
                time.sleep(0.1)
            child.terminate();child.wait(timeout=10)
            raise RuntimeError('Disposable gateway startup timed out')
        def stop(child):
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5)
        with logpath.open('w') as output,requests.Session() as client:
            child=start(output)
            try:
                response=client.post(base+'/login',json={'email':email,'password':password},timeout=10)
                assert response.status_code==200
                assert client.get(base+'/v1/knowledge/'+active['document_id']+'/active',timeout=5).json()['active_version_id']==active['id']
                assert client.get(base+'/app/knowledge/import/'+draft['id'],timeout=5).json()['status']=='draft'
            finally:stop(child)
            child=start(output)
            try:
                assert client.get(base+'/v1/auth/session',timeout=5).status_code==200
                assert client.get(base+'/app/knowledge/import/'+draft['id'],timeout=5).json()['status']=='draft'
                headers={'Origin':base,'X-CSRF-Token':client.cookies['d2c_csrf']}
                response=client.post(base+'/app/knowledge/review/'+draft['id']+'/confirm',headers=headers,
                    data={'expected_revision':'1'},allow_redirects=False,timeout=10)
                assert response.status_code==303
                after=client.get(base+'/v1/knowledge/'+active['document_id']+'/active',timeout=5).json()
                assert after['revision']==2 and after['active_version_id']==draft['id']
            finally:stop(child)
        report={'status':'PASS','scope':'two actual loopback gateway processes; new isolated SQLite file',
                'checks':['owner session survives gateway restart','active source preserved','draft remains unpublished across restart',
                          'post-restart confirmation publishes exactly the intended version'],
                'paid_models':'NOT EXECUTED','external_delivery':'NOT EXECUTED'}
        destination=Path(os.getenv('SECTION3_RESTART_OUTPUT','artifacts/batch3/audit-restart.json'))
        destination.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report,indent=2))


if __name__=='__main__':main()
