# Functional inventory and source reconciliation

Pritam source tip: `658f8bedc28ca79a9965f0dbb5ee516b90386e20`, unchanged after fetch. Presentation source is already preserved in the integration tree. No wholesale branch merge was used.

| Component | Disposition | Reason |
|---|---|---|
| `setup_policies.html`, `setup_review.html` | Adapt preserved wizard | Existing layout, stepper, typography and reusable controls; canonical setup read model |
| `knowledge.html`, `knowledge_add.html` | Adapt preserved console/list/import shells | Canonical document identities and draft status replace parallel policy records |
| `knowledge_review.html` | Adapt source review | Inspect immutable source text and digest; no fabricated extracted rules |
| `knowledge_policy.html` | Adapt existing editor/history drawer | Canonical IDs and revisions replace numbered parallel policy versions |
| `knowledge_reading.html`, `knowledge.js` polling | Preserve source; do not expose fake background job | Processing completes synchronously; HTTP response leads directly to durable review |
| `_drop.html`, `_console.html`, `_wizard.html`, `_ui.html`, CSS | Reuse | No replacement design system or alternate frontend runtime |
| `_rules.html`, `_coverage.html` | Preserve source; not wired to unqualified semantics | Model-generated rule sheet and semantic topic coverage are not implemented |
| `resolv/web/knowledge_routes.py` on source branch | Reference only | Its owner principal and separate profile/setup/store services are competing authority |
| Source `resolv/knowledge/store.py` | Exclude implementation | Imports competing `PolicyImportRow`, `PolicyRow`, `PolicyVersionRow`; background threads and parallel history |
| Source `fetch.py`, `clean.py`, `collect.py` | Adapt bounded collection ideas | New canonical fetcher has stricter HTTPS-only scope, pinned public DNS, bounded redirects/body/deadline; no crawler |
| Source `extract.py`, `check.py`, `sheet.py` | Defer model-based extraction | Requires a separately qualified model/exact-quote/conflict workflow; no paid execution authorized |

Relevant source commits: `501b118` collection; `93a5501` rule extraction/validation; `7f76629` separate store/publication; `40281ab` review/edit/history; `4d275ef` screens; `cfcc64d` bridge to canonical retrieval. The separate store is not imported even though the later bridge wrote to canonical chunks.

Implemented: source inventory, PDF/text/single-page website import, durable drafts, status, review/cancel/confirm, revision-bound edits, PDF replacement, immutable history, restore, deactivate/undo, setup resume and descriptive source-category inventory.

Deferred: automated rule extraction/conflict interpretation, semantic coverage assessment, unanswered-question classification/dismissal/answer curation, store crawling and connected Shopify ingestion. These controls are not presented as functioning. Existing inbox evidence remains available without relabeling every handoff as a knowledge gap.
