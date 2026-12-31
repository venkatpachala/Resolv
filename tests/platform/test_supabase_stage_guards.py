"""Staging tooling must reject a wrong target before opening any connection."""
import sys
import pytest


def test_admin_runner_rejects_wrong_project_before_connection(monkeypatch):
    from evaluation import supabase_stage
    monkeypatch.setattr('sys.argv',['stage','bootstrap','--project-ref','another-project','--authorize-staging-writes'])
    monkeypatch.setattr(supabase_stage,'bootstrap',lambda *args:pytest.fail('Wrong project reached bootstrap'))
    with pytest.raises(SystemExit)as error:supabase_stage.main()
    assert error.value.code==2


def test_qualification_runner_requires_explicit_write_scope(monkeypatch):
    from evaluation import qualify_supabase_phase2b
    monkeypatch.setattr('sys.argv',['qualify','--project-ref',qualify_supabase_phase2b.PROJECT])
    with pytest.raises(SystemExit)as error:qualify_supabase_phase2b.main()
    assert error.value.code==2


@pytest.mark.skipif(sys.platform == "win32", reason="needs Unix file ownership")
def test_secret_file_refuses_group_or_public_read_access(tmp_path):
    from evaluation.supabase_stage import private_read
    path=tmp_path/'synthetic-secret'
    path.write_text('not-a-real-secret')
    path.chmod(0o644)
    with pytest.raises(RuntimeError,match='owner-only'):private_read(path)
    path.chmod(0o600)
    assert private_read(path)=='not-a-real-secret'


def test_restore_runner_rejects_wrong_project_before_docker(monkeypatch):
    from evaluation import recover_supabase_phase2b
    monkeypatch.setattr('sys.argv',['restore','--project-ref','wrong-project','--authorize-synthetic-export-restore'])
    monkeypatch.setattr(recover_supabase_phase2b.subprocess,'run',lambda *args,**kwargs:pytest.fail('Wrong target reached Docker'))
    with pytest.raises(SystemExit)as error:recover_supabase_phase2b.main()
    assert error.value.code==2
