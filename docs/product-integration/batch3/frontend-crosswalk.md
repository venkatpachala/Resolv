# Frontend control to canonical route crosswalk

| Screen/control | Actual route | Canonical operation |
|---|---|---|
| Knowledge navigation / Policies tab | GET `/app/knowledge` | Stable document inventory, pointer and lifecycle status |
| Add policy / tab selection | GET `/app/knowledge/add?tab=paste|pdf|link` | V3 import form |
| Policies onboarding | GET `/app/setup/policies` | Canonical profile prerequisites and policies_available |
| Read policy | POST `/app/knowledge/import` | Stage canonical text/PDF/website draft; no live pointer |
| Review / resume saved draft | GET `/app/knowledge/review/{version_id}` | Immutable source, digest and captured revision |
| Processing status | GET `/app/knowledge/import/{version_id}` | Tenant-scoped persisted draft/published/cancelled status |
| Confirm and publish | POST `/app/knowledge/review/{version_id}/confirm` | Atomic compare-and-swap activation |
| Cancel draft | POST `/app/knowledge/review/{version_id}/cancel` | Cancel review state; retain evidence |
| Edit / history | GET `/app/knowledge/policy/{document_id}` | Versioned canonical document and stored content |
| Review changes | POST `/app/knowledge/policy/{document_id}` | Stage replacement at submitted expected_revision |
| Replace PDF | POST `/app/knowledge/import` with kind=pdf, document_id, expected_revision | Same canonical PDF parser and draft lifecycle |
| Version history | GET same policy route with `history=1` | Preserved history drawer |
| Restore / Undo deletion | POST `/app/knowledge/policy/{document_id}/restore/{version_id}` | Restore eligible historical content at expected_revision |
| Delete policy | POST `/app/knowledge/policy/{document_id}/delete` | Revision-bound deactivation; content retained |
| Coverage tab | GET `/app/knowledge?view=coverage` | Counts published sources by owner-selected source category; semantic coverage remains not_evaluated |
| Coverage read API | GET `/v1/desk/knowledge/coverage` | Same aggregate; supervisor/owner only |
| Unanswered tab | GET `/app/knowledge?view=unanswered` | Explicit unavailable state with canonical inbox link |
| Save and exit | GET `/app/home` | Server-saved drafts retained; unsent text is not claimed saved |
| Continue to Test | GET `/app/setup/test` | Existing prerequisite gating; no policy means no continuation |

Native writes require session-bound `_csrf` and trusted Origin. Client-supplied tenant identity is never used. No internal loopback HTTP call is used to reach a shared service. JSON compatibility routes remain documented separately.
