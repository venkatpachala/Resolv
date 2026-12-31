"""Fresh-process import/execution with forbidden services and writes blocked."""
import os
from pathlib import Path
import subprocess
import sys


def test_import_and_mock_execution_without_services_secrets_network_or_downloads():
    root=Path(__file__).resolve().parents[2]
    script=r'''
import importlib.abc
import sys
class NoServices(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        denied = ('db','sqlalchemy','psycopg2','openai','httpx','requests','torch',
                  'transformers','langchain','langchain_openai','dotenv','urllib.request','http.client')
        if any(fullname == x or fullname.startswith(x + '.') for x in denied):
            raise AssertionError('forbidden dependency: ' + fullname)
sys.meta_path.insert(0, NoServices())
def audit(event, args):
    if event.startswith('socket.') or event in ('os.mkdir','os.remove','os.rename','os.system','subprocess.Popen'):
        raise AssertionError('forbidden external operation: ' + event)
    if event == 'open':
        mode=args[1]
        flags=args[2]
        if (isinstance(mode,str) and any(x in mode for x in 'wax+')) or (isinstance(flags,int) and flags & (1|2|64|512|1024)):
            raise AssertionError('filesystem write is forbidden')
sys.addaudithook(audit)
from tests.knowledge_processing_fixtures import request,parsed,plan,batch,FixtureTokenizer,Control
from controlplane.knowledge_processing.processing_validation import validate_chunk_plan
from controlplane.knowledge_processing.mock import DeterministicMockEmbeddingProvider
from controlplane.knowledge_processing.embedding_validation import validate_embedding_result
validate_chunk_plan(request(),parsed(),plan(),FixtureTokenizer())
r=batch()
result=DeterministicMockEmbeddingProvider(FixtureTokenizer()).embed(r,Control())
assert len(validate_embedding_result(r,result,FixtureTokenizer()).items)==2
assert request().request_fingerprint(trusted_tenant_id='tenant-a')
assert not any(x == 'db' or x.startswith('db.') for x in sys.modules)
print('pure import and offline execution passed')
'''
    env={'PATH':os.defpath,'PYTHONPATH':str(root),'PYTHONDONTWRITEBYTECODE':'1'}
    result=subprocess.run([sys.executable,'-c',script],cwd=root,env=env,capture_output=True,text=True,timeout=20)
    assert result.returncode==0, result.stderr
    assert result.stdout.strip()=='pure import and offline execution passed'
