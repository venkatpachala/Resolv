"""Minimal operator packaging, byte provenance and import checks; no server access."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from evaluation.prepare_m3b_attestor import prepare, REVIEWED_REVISION, SOURCES, PACKAGES, locked_requirements

ROOT = Path(__file__).resolve().parents[2]


def test_capsule_is_exact_reviewed_minimal_snapshot_and_refuses_overwrite(tmp_path):
    target = tmp_path / 'operator'
    manifest = prepare(target, ROOT)
    assert manifest['reviewed_revision'] == REVIEWED_REVISION
    assert set(manifest['packages']) == PACKAGES
    assert len(list((target / 'src/db').glob('*.py'))) == 3
    for source in SOURCES:
        original = subprocess.check_output(['git','-C',str(ROOT),'show',REVIEWED_REVISION+':'+source])
        assert (target / 'src' / source).read_bytes() == original
        assert hashlib.sha256(original).hexdigest() == manifest['files']['src/'+source]
    assert {p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()} == {
        *('src/'+p for p in SOURCES),'requirements.txt','run_attestation.py','manifest.json','SHA256SUMS'}
    with pytest.raises(FileExistsError):
        prepare(target, ROOT)


def run_capsule(target, *, isolated=True):
    args=[sys.executable,*(['-I'] if isolated else []),str(target/'run_attestation.py'),'--check-imports']
    return subprocess.run(args,env={'PATH':os.defpath,'PYTHONPATH':'/nonexistent-user-imports'},
                          cwd='/',capture_output=True,text=True,timeout=20)


def test_isolated_import_smoke_uses_only_vetted_sources_and_does_not_collect(tmp_path):
    target=tmp_path/'operator'
    prepare(target,ROOT)
    result=run_capsule(target)
    assert result.returncode==0,result.stderr
    assert result.stdout.strip()=='Reviewed capsule imports verified; no database connection opened'
    result=run_capsule(target,isolated=False)
    assert result.returncode!=0
    assert 'requires isolated Python' in result.stderr


def test_source_tampering_fails_before_collector_import_or_connection(tmp_path):
    target=tmp_path/'operator'
    prepare(target,ROOT)
    path=target/'src/db/knowledge_worker_security.py'
    path.write_text(path.read_text()+'\n# changed\n')
    result=run_capsule(target)
    assert result.returncode!=0
    assert 'capsule integrity mismatch' in result.stderr
    assert {p.name for p in target.glob('*.json')} == {'manifest.json'}
    assert not (target/'report.json').exists()


def test_minimal_dependency_closure_is_pinned_or_fails_review():
    import tomllib
    lock=tomllib.loads(subprocess.check_output(['git','-C',str(ROOT),'show',REVIEWED_REVISION+':uv.lock']).decode())
    requirements,versions=locked_requirements(lock)
    assert set(versions)==PACKAGES
    assert all(name+'=='+version in requirements for name,version in versions.items())
    assert '--hash=sha256:' in requirements
    assert 'torch' not in requirements and 'openai' not in requirements
    package=next(p for p in lock['package'] if p['name']=='sqlalchemy')
    package['dependencies'].append({'name':'unreviewed-client'})
    with pytest.raises(ValueError,match='closure changed'):
        locked_requirements(lock)


def test_missing_reviewed_git_objects_fails_before_export(tmp_path, monkeypatch):
    import evaluation.prepare_m3b_attestor as exporter

    def missing(*args, **kwargs):
        raise subprocess.CalledProcessError(128, args[0], stderr=b'missing Git object')

    monkeypatch.setattr(exporter.subprocess, 'check_output', missing)
    target = tmp_path / 'operator'
    with pytest.raises(RuntimeError, match='fetch full history'):
        prepare(target, ROOT)
    assert not target.exists()
