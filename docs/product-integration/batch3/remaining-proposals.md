# Remaining Section 3 proposals and approval boundaries

## Structured extraction and contradiction review

Pritam's extraction/check/sheet components define a fixed rule sheet, exact source quotes and numeric checks, but their store imports competing policy/import models and invokes a configured model. A future canonical adaptation should store source-bound extracted candidates separately from published knowledge, retain quotes and confidence/validation results, expose contradictions for explicit owner adjudication and publish only the confirmed canonical version. Establish independent quality/security fixtures before connecting a paid or real model. A new persisted extraction-job schema, background processing or external model configuration requires a separate design/approval; none is provisioned here.

## Coverage

Current `/v1/desk/knowledge/coverage` measures active published document counts by owner-selected category. A future rule-sheet completeness score must name its required rule set and source evidence, distinguish missing/unverified/conflicting statements and avoid claiming answer correctness from field presence. It must not silently control activation or automatic handoff routing. The descriptive inventory is not a substitute for independently evaluated retrieval and answer quality.

## Unanswered-question curation

Canonical conversations have provenance, citations, outcomes and handoff information, but these do not uniquely identify a missing-knowledge question. Propose a tenant-scoped classification/adjudication record referencing immutable conversation/message evidence, with LIVE/TEST/LEGACY filtering, bounded retention, revision-bound dismissal and answer-to-draft linkage. Classification needs explicit operational definitions and independent labeling. Do not import Pritam's parallel conversation store or treat every escalation as an unanswered question. Schema/model/provider changes need owner review before implementation.

## Operational hardening

Review parser subprocess isolation, async job/timeout semantics, source/history pagination, draft retention/purge, egress controls, live website compatibility, non-UTF8 extraction and crawler scope. Any process/queue/storage service or hosted grant/DDL proposal must specify ownership, limits, retry behavior, migration and rollout independently. No such infrastructure is enabled in this Section 3 checkpoint.
