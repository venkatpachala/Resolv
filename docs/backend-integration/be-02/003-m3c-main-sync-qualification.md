# M3-B branch publication and M3-C synchronization gate

Executed 2027-01-01. This evidence is separate from the accepted M3-B native and
offline evidence; no historical result is replaced or relabeled.

## Publication receipt

The owner-authorized normal push published exactly the sixteen reviewed commits
listed in the [preflight](003-m3b-publication-preflight.md), ending at
`ad59eaa58afd7ad5b1dd7055f5686895da40a954`. Remote ancestry/race, all 53 introduced
blob versions, migration numbering and deployment-filter checks passed again.

`git push -u origin HEAD:refs/heads/feat/be-02-m3b-integration` succeeded.
A subsequent `git ls-remote --heads origin refs/heads/feat/be-02-m3b-integration`
returned exactly that SHA. Only that branch ref was pushed. No main update,
workflow dispatch or deployment was performed. No new PR was requested/created.
The existing tracked database finding is [separately recorded](003-repository-database-hygiene.md).

## Normal local synchronization

Fetched main: `9cb2f437a8dd6ea1074e17e8ebbfd690f6971fcd`.
Local merge commit: `5ad46cdb6f23ed0afd15db1e9d243f8fea11f248`.
Parents: published `ad59eaa` and reviewed main `9cb2f43`.

`git merge --no-ff origin/main -m "merge: synchronize accepted BE-02 security with current main"`
completed without conflicts. All twenty upstream paths, including existing
frontend changes and Python route adapters, were preserved by the normal merge.
No substantive API/authorization/migration conflict arose. No historical commit,
SQL migration, runtime security definition or owner diagnostic was rewritten.
The merge and subsequent local work have not been pushed.

## Combined acceptance gate — actual new executions

| Check | Result |
|---|---|
| Frozen offline environment dry run | 126 installed packages checked; would make no changes. Existing Python 3.12.16 environment reused. |
| Full combined Python suite | **1,574 passed, 104 gated skips**, 11,885 warnings, 64.41s. |
| Focused API and identity suite | **306 passed**, 7,009 warnings, 32.32s. Includes authentication/onboarding/knowledge/desk API tests. |
| Browser suites | **8 passed, zero failed/skipped/cancelled**: product 1, onboarding 3, knowledge 2, auth 1, policy-change 1. |

The frozen commands used `UV_PROJECT_ENVIRONMENT` pointing to the existing
integration Python environment and `uv run --frozen --offline --no-sync` after
`uv sync --frozen --offline --dry-run` verified no dependency changes. Environment
variables were allowlisted via `env -i` with dotenv disabled. Tests selected only
disposable SQLite fixtures and model/tool doubles; native gates remained disabled.
No preserved PostgreSQL database, provider, production credential or paid model
was accessed. The 104 skips are gated coverage, not new native passes.

The loopback browser server used its existing TemporaryDirectory SQLite fixture,
synthetic models and synthetic website transport. Existing matching Playwright
1.64.0 dependencies and cached headless Chromium were reused; no download.
Browser fixture IPC and screenshots remain outside Git. The temporary local
node_modules symlink is not a tracked change and is removed after qualification.
This is Chromium/browser execution correctness, not real-provider quality,
production latency, native Windows or hosted CI qualification.

Two launch-only harness failures preceded the successful browser run: sanitized
PATH omitted npm, then the restarted fixture rejected the previous O_EXCL IPC
filename. No browser test executed in either failed launch. The corrected run
used the existing Node v24.20.0 PATH and a fresh private IPC filename; no test or
application assertion was weakened. Both failure logs remain private evidence.

## Reproduction

Run from this checkout, with an already frozen matching environment:

```bash
UV_PROJECT_ENVIRONMENT=/home/venkat/projects/D2C-backend-integration/.venv uv sync --frozen --offline --dry-run
UV_PROJECT_ENVIRONMENT=/home/venkat/projects/D2C-backend-integration/.venv uv run --frozen --offline --no-sync python -m pytest tests -q --disable-warnings
UV_PROJECT_ENVIRONMENT=/home/venkat/projects/D2C-backend-integration/.venv uv run --frozen --offline --no-sync python -m pytest tests/api tests/identity -q --disable-warnings
```

Use the committed product-integration browser job's commands with an unused
loopback port, fresh private BROWSER_FIXTURE_STATE_FILE, explicit E2E_PYTHON and
private E2E_EVIDENCE_DIR. Preserve unrelated listeners/files, never reuse an IPC
filename, and stop the task-owned fixture server afterwards. In this run browser
commands used `npm --prefix tests/browser-v3 test` against port 18080.

## Private evidence integrity

Private group: `~/.local/state/resolv-m3c-qualification/resolv-m3c-sync.JGGuBCEX`.
Raw files are mode 0600 beneath a mode-0700 directory; no raw output or credential
material is committed. Hashes attest file integrity, not an independent signature.

| File | Bytes | SHA256 |
|---|---:|---|
| `browser-server-attempt3.txt` | 1292370 | `8e38a1fa12dfc76690bb10b1991e53d6546fa19c027cf4a7a623775670759646` |
| `browser-server-rerun.txt` | 636 | `49e74bf2b16add84ecc9216c8aa1dfd3fd5a5b5ee0c3b0a8ada734c7c357e628` |
| `browser-server.txt` | 806 | `96fd1679c2b7c8b90d849e616687d69173a112f2d190246514db200df042a91b` |
| `browser-tests-attempt3.txt` | 1544 | `09e5d430b8bd006b7221f915aef994b6c6788853750358da2491caa745ab411f` |
| `browser-tests.txt` | 86 | `f0f721db9101a8ad08380c45ad37319978f2a7c1852f725d08a1a69f5d346f5b` |
| `focused-api.txt` | 436 | `c6abf4cd147932cd635bc7a1381d4d4aa13e62ae130606a1411b917c4c39acb7` |
| `full-offline.txt` | 1981 | `f876226585c180f5aafecad3d16232ad7522f0d807681e3c0084a98ab69421f8` |

## Decision boundary

The owner-required combined synchronization gate passed before any C1 code was
written. Only C1 pure contract implementation is now authorized. No native rerun,
C2 connection admission, pool, worker, provider, registry mutation, migration,
source access or credential change follows. Original M3-B terminal fixtures and
private evidence remain preserved. M3-B's 1,556/104 prior result remains distinct.
