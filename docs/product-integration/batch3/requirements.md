# Section 3 baseline and scope

Baseline: merged Section 2 PR #26, main `d3842136858bcac45450f13a0a3a3f02fa893e01` (parents `211076a`, `fca6fad`). PR checks: 14 passed, 2 skipped. Clean worktree before branch creation. Pritam reference remains `658f8bedc28ca79a9965f0dbb5ee516b90386e20`.

Baseline reproduction: `.venv/bin/python -m pytest -q`: **511 passed** in 28.05 seconds. Developer SQLite SHA-256 before work: `9f468844973cc94490233fd8d124b8211c3adde2fc3028134a0276a04820be7c`.

Use existing canonical snapshot/content/document/version tables for review drafts and compare-and-swap publication. No new tables, worker infrastructure, remote schema changes or model-based extraction. Processing is bounded synchronous ingestion; persistent review drafts survive restart. Existing direct-ingestion APIs retain their immediate-publication semantics. New V3 imports require explicit confirmation.

Preserve Pritam's page shells and controls where qualified. Unavailable semantic extraction, automated coverage evaluation and unanswered-question curation must be labeled unavailable rather than represented as working. Website import reads one explicitly selected public HTTPS policy page, without crawling or external model calls.

Source commits reviewed by changed-path inventory: `501b118` (collection), `93a5501` (extraction), `7f76629` (parallel publication), `40281ab` (review lifecycle), `4d275ef` (screens), `cfcc64d` (canonical registration bridge). Retain presentation; replace parallel storage/authentication with canonical services. No change to financial authority, provider execution or activation prerequisites.

All new changes remain local for owner review. No push, merge or deployment is authorized.
