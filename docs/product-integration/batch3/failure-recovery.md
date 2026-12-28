# Failure recovery and consistency audit

Preparation precedes activation. PDF parse, normalization and optional legacy embedding failure cannot replace the active pointer. Rejected inputs either fail before insertion or retain an error snapshot/version with a generic non-sensitive failure reason. No success is returned from V3 publication before the database commit completes.

Draft content/version rows are immutable; reviewed source identity and base revision are retained in content JSON. Confirmation uses the canonical tenant lock and document compare-and-swap. Concurrent edits, confirmation and restore/delete races have exactly one revision winner. Losing transactional replacements do not leave a second active pointer or an unnecessary content version. Fault injection after the provisional activation rolls back status, pointer and revision; retry succeeds.

The actual gateway-restart runner starts two separate loopback gateway processes against one newly created synthetic database. Owner session, active version and unpublished draft survive restart. Confirmation after restart activates exactly that draft. This runner is included in Linux and Windows CI, using new temporary storage, not the developer database.

Retrieval is SQL-backed, so there is no independent filesystem index activation step. The same TenantRetriever instance consults active SQL state on each retrieval; superseded/deleted/draft content is excluded from new reads. The unused standalone PolicyCache helper keys entries by knowledge signature; the canonical managed retrieval path does not use that response cache.

**In-flight boundary:** deletion excludes subsequent retrievals, but an already materialized immutable read may finish using the snapshot it read before deletion. A deterministic blocked-search test records this behavior. This is not a guarantee that deletion cancels every answer already in flight. Phase 4B case/session/provider fencing is preserved; no new knowledge-wide cancellation infrastructure is introduced.

Real embedding/vector-service cross-system atomicity, crash durability under host failure, parser sandboxing, automatic retention/reconciliation and live-service operational latency are not established by these tests. No 2–4 second production latency claim is made.

The audit additionally found that a QA abstention flag was absent from graph state and HTTP output, causing no-evidence replies to be labeled answered. The flag now survives graph execution and produces `disposition=abstained` and `abstained=true` on the buffered response. This is an additive outcome-contract correction, without automatic handoff creation, provider execution or financial authority changes. Clients with a closed disposition enum must accept the new value. Existing successful answers and handoff/blocked/human-owned outcomes retain their meaning.
