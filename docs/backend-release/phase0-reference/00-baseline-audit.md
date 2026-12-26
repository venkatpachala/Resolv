# Phase 0 baseline audit — 2026-12-24 UTC

Audit target is the working tree, not just a commit. HEAD: `d278ab0d20cde0862cf0ccd59027e8e3f7ae9709`; branch: `feat/resolv-edge`. Initially unstaged: pyproject.toml, uv.lock; untracked: resolv_edge/, tests/resolv_edge/. No staged application changes. Exact status and inventories are in evidence/git-*.txt. These changes were preserved. No ML environment or dataset was rewritten. No frontend, deployment, production DB, or financial configuration changed.

Origin is still `https://github.com/venkatpachala/AI-Customer-Support-.git`; GitHub repository requested by owner is `venkatpachala/Resolv`. Do not rewrite origin silently. Live upstream main is `6754fbaa32c168d4b216d61741ccdd0c77ae6722`; local HEAD is 0 ahead / 9 behind that main. Local main is older (`a2e2573`). Upstream additions include product design documentation; main being ahead does not prove a better backend.

## PR reconciliation (GitHub read during this audit)

| PR | State / head | Local reconciliation |
|---|---|---|
| [2](https://github.com/venkatpachala/Resolv/pull/2) | Draft open, conflicting; d751326f63488f4219c7ac431b9c8628700f2c0a | Head is NOT ancestor of current HEAD. Nevertheless customer/desk APIs, evidence, verification, outbox, leases and refund reservations exist locally. Tree comparison reports 34 files changed between heads; do not merge wholesale or assume all PR2 work absent. |
| [8](https://github.com/venkatpachala/Resolv/pull/8) | Open, conflicting; c8be4209f00fad31cf5904b1ff4e399b04e779b2 | SHA unchanged from owner-supplied revision; docs-only V3 is absent from working branch. Detached inspection and conflict proposal in 05. |
| [9](https://github.com/venkatpachala/Resolv/pull/9) | Open; 8eae1876171ee27308b5a4edc0a1bde6e3074990 | New knowledge dataset/tests remain on PR; advertised 81 pass/23 xfail is contributor evidence, NOT local execution. GitHub release-gate check failing. Do not run paid retrieval. |
| [10](https://github.com/venkatpachala/Resolv/pull/10) | Open; 7de9f5441b7928708b17a0df8f8f272983101cf2 | Documentation discussion only; no qualified Supabase replacement. GitHub release-gate check failing. Retain existing deployment configurations. |

## Environment and preservation

WSL Linux, Python 3.12.16 in project .venv; uv 0.13.7. Inspected installed environment first: `uv sync --frozen --dry-run` reported no changes; actual `uv sync --frozen` checked 120 packages without installation. Resolv Edge's separate environment was not synced. Lockfile preserved. No paid evaluations or live tool calls executed.

No root AGENTS.md found in repository; web/AGENTS.md read (frontend-specific build instructions; frontend not modified). Detached design contains only its web/AGENTS.md. Existing ../D2C-design-pr8 and later phase0-named directories had zero-byte .git and document placeholders, so were not reused or repaired. Existing zero-byte refs/audit/phase0/* prevent normal fetching in the main git database (`bad object`); preserved, not deleted. A fresh bare mirror at /home/venkat/projects/D2C-phase0-audit-mirror.git supplied verified detached worktrees instead. It does not change origin or current branch.

Current local/provider configuration still requires reconciliation before a live baseline: common/llm.py:8 validates provider/model compatibility; no live model quality is claimed.
