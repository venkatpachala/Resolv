# Section 3 baseline and scope

Baseline: merged Section 2 PR #26, main `d3842136858bcac45450f13a0a3a3f02fa893e01` (parents `211076a`, `fca6fad`). PR checks: 14 passed, 2 skipped. Clean worktree before branch creation. Pritam reference remains `658f8bedc28ca79a9965f0dbb5ee516b90386e20`.

Baseline reproduction: `.venv/bin/python -m pytest -q`: **511 passed** in 28.05 seconds. Developer SQLite SHA-256 before work: `9f468844973cc94490233fd8d124b8211c3adde2fc3028134a0276a04820be7c`.

Use existing canonical snapshot/content/document/version tables for review drafts and compare-and-swap publication. No new tables, worker infrastructure, remote schema changes or model-based extraction. Processing is bounded synchronous ingestion; persistent review drafts survive restart. Existing direct-ingestion APIs retain their immediate-publication semantics. New V3 imports require explicit confirmation.

Preserve Pritam's page shells and controls where qualified. Unavailable semantic extraction, automated coverage evaluation and unanswered-question curation must be labeled unavailable rather than represented as working. Website import reads one explicitly selected public HTTPS policy page, without crawling or external model calls.

Source commits reviewed by changed-path inventory: `501b118` (collection), `93a5501` (extraction), `7f76629` (parallel publication), `40281ab` (review lifecycle), `4d275ef` (screens), `cfcc64d` (canonical registration bridge). Retain presentation; replace parallel storage/authentication with canonical services. No change to financial authority, provider execution or activation prerequisites.

All new changes remain local for owner review. No push, merge or deployment is authorized.

## Resumption and preservation

Execution was interrupted during qualification. Completed reports were inspected before restarting anything. The successful 554-test run was retained; an empty release-gate report and empty Google log were not counted as successes. No matching processes/listeners remained. A stale postmaster lock whose PID was not a PostgreSQL process was moved to ignored local evidence before recovering the existing disposable cluster. Empty interrupted fixture-state files were retained, and fresh unique IPC paths were used.

Low Windows host space was checked throughout. Final qualification used RAM-backed temporary SQLite/Chromium storage where applicable. No model export, environment reinstall or historical artifact cleanup was performed. The owner subsequently confirmed freeing host space. The original developer database hash remained unchanged.
