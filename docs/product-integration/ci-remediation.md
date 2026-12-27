# CI remediation and local qualification

The original release-gate push and PR passed all 439 Python tests before `pip-audit` failed. The browser job timed out after `POST /signup` returned 403. Its frontend proxy passed the browser Origin on port 8080 to a fixture that only recognized the backend on port 8000. The independent gate passed. Historical PostgreSQL jobs passed on the original branch. [Release push](https://github.com/venkatpachala/Resolv/actions/runs/51927204397) · [Release PR](https://github.com/venkatpachala/Resolv/actions/runs/51928356867) · [Browser evidence](https://github.com/venkatpachala/Resolv/actions/runs/51928356967) · [Independent gate](https://github.com/venkatpachala/Resolv/actions/runs/51928356942)

| Python package | Original lock | Integration lock |
|---|---:|---:|
| certifi | 2026.6.17 | 2026.11.20 |
| pypdf | 6.21.1 | 7.4.2 |
| orjson | 3.11.9 | Removed |
| langsmith | 0.10.6 | 0.18.3 |
| langgraph-sdk | 0.4.8 | 0.4.17 |
| meteorjson | Absent | 3.13.0 |
| filelock | 3.32.2 | 4.7.0 |
| tzdata | Optional transitive pin | 2026.3, direct requirement for native Windows |

The patched certifi and pypdf releases address the reported advisories. The newest orjson release was still affected. Compatible upstream LangSmith and LangGraph SDK releases replace it with MeteorJSON. A pinned-closure scan also identified vulnerable filelock and the updated lock clears its findings. The regenerated `uv.lock` and hashed `requirements.txt` stay aligned. The hosted workflow retains normal `pip-audit` without ignored findings. [Certifi advisory](https://osv.dev/vulnerability/PYSEC-2026-4320) · [pypdf advisory](https://github.com/py-pdf/pypdf/security/advisories/GHSA-vxwm-8m4v-3m2w) · [orjson advisory](https://osv.dev/vulnerability/PYSEC-2026-4405)

The old npm install reported 16 vulnerable packages. The integration removes that frontend and its Nitro, Vite, Better Auth and npm runtime dependencies. The browser tooling lock contains Playwright and GSAP, audits cleanly, and verifies the two deployed GSAP bundles against upstream package bytes. Node checks the V3 scripts' syntax. The V3 gateway entry does not need a Node production build.

The browser fixture now drives the gateway directly on a single loopback origin. A native form initially emitted `Origin: null` because of the framework response's `no-referrer` policy. Canonical HTML form responses use `same-origin` referrers, retaining origin validation and withholding the referrer from other origins. Cookie mutations continue to require the production session-bound proof. Native server-rendered forms carry it in `_csrf` with bounded form handling, while JSON calls send the header. The legacy widget JavaScript uses safe Jinja JSON serialization, so its canonical shopper session works. Boundaries are covered by tests for missing proof, foreign origins, stale sessions, unauthenticated case reads, and separation of customer and merchant contexts. The original operator side-effect assertions are covered through the canonical API in Playwright, with legacy UI interaction used where that interface is implemented. V3 inbox interaction is Batch 7.

| Local check | Result |
|---|---|
| Accepted backend baseline `pytest tests -q --disable-warnings` | 439 passed at 8e51885 in the existing Python 3.12 environment |
| Pritam source baseline `pytest tests/phase1 tests/phase2 tests/widget -q --disable-warnings` | 295 passed from a clean 658f8be archive, on an explicitly isolated SQLite database with test doubles. Auth, policy/console and S01–S05 source contracts only |
| Integration `uv run --frozen pytest tests -q --disable-warnings` | 443 passed |
| `uv run --frozen python -m evaluation.release_gate` with paid evaluations disabled | 379 scoped tests and 10/10 scenarios passed. Zero unauthorized side effects |
| Complete Python pinned-closure audit `uvx --python 3.12 pip-audit --disable-pip --no-deps -r requirements.txt` | Zero known vulnerabilities. The exported list contains the transitive closure and hashes |
| `npm --prefix tests/browser-v3 audit` and GSAP byte comparison | Zero known vulnerabilities. Both vendored files match GSAP 3.15.1 |
| `npm --prefix tests/browser-v3 test` | Pass. V3 desktop/mobile landing, animation bundles and canonical account/PDF/setup/shopper/operator workflow with real Chromium and HTTP |
| `uv run --frozen python -m evaluation.check_shopper_fixture` | Pass. Real subprocess startup and full Linux HTTP conversation, history, handoff and reply |
| Workflow lint, free-host Compose config and deploy script parsing | Pass with actionlint and synthetic host configuration |
| Gitleaks scan of staged diffs and branch commits | Pass with redacted output and no findings |
| Fresh PostgreSQL, native Windows and production container jobs for this head | Pending hosted CI. The local Docker engine was unavailable |

## CI and deployment

`product-integration.yml` runs the V3 browser check and records sanitized network status and landing screenshots. It also runs the full shopper fixture on Ubuntu and native Windows and retains the isolated PostgreSQL service. `release-gate.yml` runs full Python tests, dependency audit, 10 scenarios and fresh PostgreSQL migrations, role/RLS checks and Phase 4B fencing. The independent gate remains in place. `free-deploy.yml` validates Caddy, builds the gateway image, and runs a restricted-role migration-first PostgreSQL container smoke test without an inference service. Only an explicitly enabled `main` production environment can deploy. The integration branch's workflows and Docker packaging have been prepared locally for owner review.

Local Docker did not start containers. Hosted actions, production container execution, native Windows, and integrated PostgreSQL remain to be verified on publication. No staging or production data, paid models, live email or provider calls were used. No deployment was attempted. The report does not imply full V3 qualification or sign-off by either owner.
