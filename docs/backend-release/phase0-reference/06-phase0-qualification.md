# Phase 0 qualification

Status: BLOCKED for baseline acceptance and production-pilot qualification. Phase 1 NOT STARTED.

## Executed baseline

Working HEAD d278ab0d20cde0862cf0ccd59027e8e3f7ae9709 plus preserved ML working changes. WSL, Python 3.12.16, uv 0.13.7, project .venv.

| Command | Actual result |
|---|---|
| uv sync --frozen --dry-run | Checked 120 packages, no changes needed |
| uv sync --frozen | Success, checked 120 packages, no dependency modifications |
| uv run --frozen pytest -q -rs | Exit 1; 206 cases executed: 196 passed, 10 failed; no skips/xfails/xpasses reported; 11.13 seconds, 2685 warnings |
| uv run --frozen python -m evaluation.release_gate | Exit 0; 136 scoped tests passed, 1719 warnings, 5.36 seconds; ten workflow scenarios S001–S010 PASS; unauthorized_side_effect=0 |
| PostgreSQL integration | NOT EXECUTED: Docker WSL unavailable, no local psql/server detected |
| HTTP goldens / multi-turn HTTP / retrieval | SKIPPED by release gate, not passes |
| Paid model/provider evaluation | NOT EXECUTED, per owner constraint |

Full logs: evidence/pytest.log and evidence/release-gate.log. Gate JSON generated at evaluation/reports/release_gate_20261224_074913.json (new audit artifact; retained). Tests/conftest.py:12 sets a fresh temporary synthetic SQLite database, mock tools and disabled model invocation callbacks. Release gate parent process additionally used a new TemporaryDirectory database, dummy OpenAI credential, no Pinecone credential, mock tools, disabled HTTP flags, no embeddings and disabled tracing. CountingTools in simulator never calls Stripe/Shopify. Existing customer databases were not opened by the baseline. No runtime server started.

## Failure interpretation

All ten full-suite failures are tests/resolv_edge/test_validation.py:
- Four regex mismatches: tests expect `requires conversation context`, implementation raises `requires active context`.
- Six semantic disagreements: pending_action alone, active_case_type alone or recent_history alone accepted by tests for continuation/switch but implementation requires active_intent (resolv_edge/validation.py:17).

These are existing unfinished ML changes; neither tests nor validation code were weakened or edited in Phase0. Owner must choose intended contract and fix in a separate ML task. Narrow release gate excludes tests/resolv_edge, hence GATE PASS does not mean full suite green. Do not hide failures by dropping that directory from full baseline.

## Acceptance blockers and limits

1. Full-suite failures unresolved, PostgreSQL/Supabase role and migration execution unqualified.
2. Screen matrix covers 50 workflow groups and captures all 206 screen identifiers; exact frontend DTO agreement, per-action persistence semantics and explicit assertions still need owner/Pritam review. Some response and authorization fields remain UNVERIFIED; textual test candidates are not sufficient proof of coverage.
3. All V3 screen HTML inventoried and DOCX extracted; representative PNG inspected. Full individual screenshot verification not completed; no frontend browser acceptance claimed.
4. No provider sandbox, SMTP delivery, load/recovery, restore, or production TLS/pool test executed.
5. Git malformed refs/placeholders preserved; detached audit in independent mirror works but primary-repo Git reconciliation requires separate owner-approved repair.

Audit deliverables are reviewable, not a pilot release approval. Owner acceptance can authorize the Phase1 proposal in 04; it cannot turn unexecuted tests into passes. No implementation, push, infrastructure change or main merge should follow until Venkat accepts.
