# Executed qualification commands and evidence

All commands run from the integration checkout unless noted. Historical logs remain ignored under `artifacts/batch3/`. Final commands reuse the frozen environment and browser dependencies. `TMPDIR=/dev/shm` is a Linux low-disk qualification setting, not a native Windows requirement.

```bash
# Read-only baseline/ref audit and local feature branch only.
git status --short --branch
git fetch origin
git ls-remote origin refs/heads/main refs/heads/feat/product-onboarding refs/heads/PRITAM.EXE/local-dev refs/heads/feat/product-knowledge
git switch -c feat/product-knowledge origin/main
sha256sum data/d2c_agent.db

# Existing local environment; no dependency sync required.
.venv/bin/python -m pytest -q
TMPDIR=/dev/shm PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q --disable-warnings --tb=short
TMPDIR=/dev/shm PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest tests/api/test_batch3_knowledge.py tests/platform/test_knowledge_fetch.py -q --disable-warnings --tb=short

# Explicit disposable database URLs for release scenarios and gate parent process.
TMPDIR=/dev/shm PYTHONDONTWRITEBYTECODE=1 \
  DATABASE_URL=sqlite:////dev/shm/resolv-section3-final-gate.db \
  MIGRATION_DATABASE_URL=sqlite:////dev/shm/resolv-section3-final-gate.db \
  TOOLS_MODE=mock LIVE_REFUNDS_ENABLED=0 KNOWLEDGE_EMBEDDINGS=none \
  .venv/bin/python -u -m evaluation.release_gate

# Existing native PostgreSQL 18 binary and disposable cluster were reused.
# First d2c_test was preserved as d2c_batch2_preserved_for_batch3;
# an empty d2c_test was created locally for fresh migrations.
export POSTGRES_TEST_ADMIN_URL=postgresql+psycopg2://testadmin@127.0.0.1:55432/d2c_test
.venv/bin/python -m evaluation.check_postgres
.venv/bin/python -m evaluation.check_postgres_phase2
POSTGRES_SECURITY_OUTPUT="$PWD/artifacts/batch3/postgres-security.json" .venv/bin/python -m evaluation.check_postgres_phase3
.venv/bin/python -m evaluation.check_postgres_batch1b
.venv/bin/python -m evaluation.check_postgres_google
.venv/bin/python -m evaluation.check_postgres_batch2
POSTGRES_KNOWLEDGE_OUTPUT="$PWD/artifacts/batch3/postgres-knowledge-final.json" .venv/bin/python -m evaluation.check_postgres_batch3
.venv/bin/python -m evaluation.check_phase4b --target local --authorize-synthetic-writes --label section3-knowledge
.venv/bin/python -m evaluation.check_shopper_fixture

# Actual V3 browser server and already installed Chromium.
# BROWSER_FIXTURE_STATE_FILE is an explicitly fresh unique ignored IPC path.
TMPDIR=/dev/shm BROWSER_FIXTURE_STATE_FILE="$fixture_path" BROWSER_FIXTURE_PORT=18330 .venv/bin/python tests/browser_server.py
TMPDIR=/dev/shm E2E_BASE_URL=http://127.0.0.1:18330 \
  BROWSER_FIXTURE_STATE_FILE="$fixture_path" \
  E2E_EVIDENCE_DIR="$PWD/artifacts/batch3/browser-final-qualified" \
  E2E_PYTHON="$PWD/.venv/bin/python" npm --prefix tests/browser-v3 test

uv lock --check
uvx --from pip-audit pip-audit --require-hashes --disable-pip -r requirements.txt
npm --prefix tests/browser-v3 audit --json
artifacts/batch1b/bin/actionlint
node --check resolv/web/static/js/draft.js
node --check tests/browser-v3/knowledge.mjs
artifacts/batch1b/bin/gitleaks git --staged --redact --no-banner
artifacts/batch1b/bin/gitleaks git --log-opts='origin/main..HEAD' --redact --no-banner
git diff --check
```

Model, provider, historical research and customer data were not used. No `git push`, merge, hosted schema migration or deployment command was executed. Large installation/export/container-build work was not introduced. An initial npm exec diagnostic attempted to resolve a Node package and exited unsuccessfully; subsequent browser commands used the existing Node executable directly or the package's test script. It is not counted as dependency qualification.

`evidence-manifest.json` binds selected local evidence file paths to SHA-256 hashes. Raw fixture state, encrypted mail keys and source examples are excluded from the committed evidence inventory. Browser network records contain method/path/status only; not request bodies, cookies or OTPs.
