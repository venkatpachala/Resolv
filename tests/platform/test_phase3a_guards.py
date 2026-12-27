"""Safety guards must fail before a database or private credential is opened."""
import subprocess,sys
import pytest


@pytest.mark.parametrize('module,args',[
 ('evaluation.phase3a_staging',['--project-ref','wrong','--apply-authorized004']),
 ('evaluation.qualify_supabase_phase3a',['--project-ref','wrong','--authorize-synthetic-writes']),
 ('evaluation.recover_phase3a_security',['--project-ref','wrong','--run-id','p3a_123456abcdef','--authorize-synthetic-restore']),
 ('evaluation.profile_phase3a',['--target','staging','--project-ref','wrong','--authorize-synthetic-writes']),
 ('evaluation.reconcile_phase3a_keys',['--project-ref','wrong']),
])
def test_wrong_project_fails_before_network(module,args):
 result=subprocess.run([sys.executable,'-m',module,*args],capture_output=True,text=True,timeout=10)
 assert result.returncode!=0
 assert 'OperationalError' not in result.stderr and 'password' not in result.stdout.lower()
