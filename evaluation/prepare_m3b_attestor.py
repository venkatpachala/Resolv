"""Export a minimal reviewed operator capsule; no install, sudo or DB access.

The owner installs this snapshot outside private homes. This does not export the
application, migrations, worker clients, tests, credentials or current worktree.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tomllib

REVIEWED_REVISION = '4b4074af512483c3727328fee96232b6400bcb1d'
SOURCES = ('db/__init__.py', 'db/knowledge_worker_security.py', 'db/knowledge_worker_attestation.py')
PACKAGES = frozenset(('sqlalchemy', 'psycopg2-binary', 'greenlet', 'typing-extensions'))

RUNNER = '''"""Root-owned minimal entry point; run with isolated Python (-I)."""
import sys
if not sys.flags.isolated:
    raise SystemExit('Operator capsule requires isolated Python (-I)')
import hashlib
import importlib.metadata
import json
from pathlib import Path
import runpy
import sys

root = Path(__file__).resolve().parent
manifest = json.loads((root / 'manifest.json').read_text())
for name, expected in manifest['files'].items():
    if hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
        raise SystemExit('Operator capsule integrity mismatch: ' + name)
for name, expected in manifest['packages'].items():
    if importlib.metadata.version(name) != expected:
        raise SystemExit('Operator dependency mismatch: ' + name)
sys.path.insert(0, str(root / 'src'))
if sys.argv[1:] == ['--check-imports']:
    import sqlalchemy
    import psycopg2
    from db import knowledge_worker_attestation
    print('Reviewed capsule imports verified; no database connection opened')
else:
    runpy.run_module('db.knowledge_worker_attestation', run_name='__main__')
'''


def locked_requirements(lock):
    packages = {p['name']: p for p in lock['package'] if p['name'] in PACKAGES}
    if set(packages) != PACKAGES:
        raise ValueError('Minimal operator dependency set missing from reviewed lock')
    lines = []
    for name, package in sorted(packages.items()):
        dependencies = {p['name'] for p in package.get('dependencies', [])}
        if not dependencies <= PACKAGES:
            raise ValueError('Operator dependency closure changed; review required')
        hashes = sorted({wheel['hash'] for wheel in package['wheels']})
        if not hashes or any(not value.startswith('sha256:') for value in hashes):
            raise ValueError('Reviewed binary-wheel hashes required')
        lines.append(name + '==' + package['version'] + ' \\\n' + ' \\\n'.join('    --hash=' + value for value in hashes))
    return '\n'.join(lines) + '\n', {name: p['version'] for name, p in packages.items()}


def prepare(output: Path, repository: Path):
    def blob(name):
        try:
            return subprocess.check_output(['git', '-C', str(repository), 'show', REVIEWED_REVISION + ':' + name],
                                           stderr=subprocess.PIPE)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError('Reviewed capsule Git blobs unavailable; fetch full history '
                               '(actions/checkout fetch-depth: 0). No worktree fallback is permitted') from exc
    lock_bytes = blob('uv.lock')
    requirements, versions = locked_requirements(tomllib.loads(lock_bytes.decode('utf-8')))
    files = {'src/' + name: blob(name) for name in SOURCES}
    files['requirements.txt'] = requirements.encode('utf-8')
    files['run_attestation.py'] = RUNNER.encode('utf-8')
    # Export fails on collision. Do not overwrite existing operator evidence/setup.
    output.mkdir(mode=0o700)
    (output / 'src').mkdir(mode=0o700)
    (output / 'src/db').mkdir(mode=0o700)
    manifest = dict(version=1, reviewed_revision=REVIEWED_REVISION,
        reviewed_lock_sha256=hashlib.sha256(lock_bytes).hexdigest(), packages=versions,
        files={name: hashlib.sha256(data).hexdigest() for name, data in files.items()})
    files['manifest.json'] = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode()
    sums = ''.join(hashlib.sha256(data).hexdigest() + '  ' + name + '\n' for name, data in sorted(files.items()))
    files['SHA256SUMS'] = sums.encode()
    for name, data in files.items():
        fd = os.open(output / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='New private staging directory; must not exist')
    args = parser.parse_args()
    prepare(args.output, Path(__file__).resolve().parents[1])
    print('Reviewed operator capsule exported; no install, privilege change or database operation performed')
