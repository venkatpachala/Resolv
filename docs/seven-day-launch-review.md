# D2C / Resolv launch review and seven-day implementation plan

Reviewed 21 December 2026. Scope: the local working tree at `/home/venkat/projects/D2C`, whose HEAD is `7d63861`, plus the external project review on `venkatpachala/Resolv`, branch `PRITAM.EXE/main`. The external review describes a different snapshot (`5c4b224`); its findings must be checked against local code. This is a targeted engineering review, not an exhaustive security audit or proof of production readiness.

## Decision

Ship a supervised, invite-only support pilot in seven days: an invited brand uploads English text PDFs, customers receive evidence-backed policy answers or an explicit abstention, and an operator can take over, reply, and resolve cases. Demonstrate refunds and approvals with sandbox providers, clearly identified as such. Keep live merchant actions off.

This is enough product scope to demonstrate applied AI and AI backend engineering if accompanied by reproducible evaluations, operating evidence, and real user feedback. Autonomous financial operations and a self-service Shopify SaaS require further integration work. Hiring outcomes cannot be guaranteed by shipping a project.

## What has been built

The recent history shows a progression from durable storage and tenant isolation, through customer ownership and credential handling, to uploaded-document retrieval, supervised workflow recovery, API integration, operator/customer UI integration, product evals, and PostgreSQL/browser CI.

The current system is a modular monolith with separate process types:

- React/TanStack operator console and frontend API proxy.
- FastAPI gateway, opaque customer sessions, owner accounts, and tenant-scoped APIs.
- LangGraph routing, identity gating, planning, execution, verification, escalation, and answer generation.
- Deterministic policy engine and SQL-persisted workflow runs, leases, idempotency, approval transitions, and refund budget reservations.
- SQL-backed PDF/chunk storage, BM25 retrieval, and optional stored embedding/RRF retrieval.
- Worker/outbox for email, outbound webhooks, and workflow resumption.
- PostgreSQL RLS, mock provider fixtures, Prometheus metrics, and CI integration checks.

The strongest portfolio material is the boundary between probabilistic language generation and deterministic business authorization, plus recovery after retries and crashes. Explain those boundaries with tested examples.

## Verification performed during this review

| Check | Current result | Limit |
| --- | --- | --- |
| Frozen Python dependency installation | Passed in a separate temporary Linux environment | Existing Windows `.venv` left untouched |
| Backend suite | 185 passed; 2,685 warnings; 9.87 seconds | SQLite fixtures and model doubles; optional voice suite excluded |
| Frontend tests | `npm test` passed | Includes substantial template infrastructure coverage; does not prove product browser behavior |
| TypeScript | Direct `node node_modules/typescript/bin/tsc --noEmit` passed | Normal npm invocation failed on existing non-executable `.bin/tsc` |
| Frontend production build | Blocked in this checkout | Missing Linux Rolldown native binding in existing node_modules, after bypassing executable permissions |
| Docker/PostgreSQL/container checks | Not run | Docker CLI reports WSL integration unavailable |
| Historical retrieval validator | Passed against stored JSON | Did not perform fresh retrieval or call a model |
| Product eval negative control | Confirmed false green without judge | Local HTTP doubles returned fabricated answers, no citations, and no abstention; evaluator exited zero |
| Public deployment, provider sandbox, real-model quality, load, restore | Not verified here | Require staging/host/provider access and dedicated runs |

No application code, existing user data, credentials, or deployment configuration was changed for this review. No paid model calls, commits, pushes, or cloud changes were performed.

## Prioritized issues and bottlenecks

### P0 — Release quality is not enforced by the current product evaluator

Evidence: `evaluation/product_eval.py`, especially lines 64–101. Without `--require-judge`, only request errors or an empty dataset fail the run. Citation presence, unsupported-question abstention, false abstention, and fact coverage do not affect the exit code. Setting `EVAL_JUDGE=1` alone still does not enforce semantic scores; the command must require judging. Even with that option, citations and abstention have no independent thresholds.

The negative control returned a fabricated answer for two questions and measured citation presence 0.0 and unanswerable abstention 0.0; exit status was 0. Treat this as a reporting tool until explicit gates are implemented.

Other measurement defects: fresh `customer_ref` per question means this runner cannot exercise multi-turn continuity; the judge uses the QA model configuration and receives reference facts but no retrieved source text; error rows lose slice metadata; latency includes successful responses only; the percentile method can report p95 below median with tiny samples. The report lacks full dataset/prompt/configuration provenance and does not establish a cost per resolved case.

Implement: validated case schemas; explicit metric thresholds and minimum slice counts; separate answer, transport, and judge errors; source-aware grounding judgments; independent judge configuration; multi-turn scenarios with stable sessions; all-attempt latency and timeout reporting; reproducible manifest. Add negative controls that must fail: invented answer, absent citation, unsupported claim, missing abstention, empty response, unavailable judge, and omitted required slice.

### P0 — The published RAG score is for another retrieval path

Evidence: `rag/managed.py` versus `rag/retrieval.py` and `evaluation/rag/run_retrieval.py`. The old benchmark uses Pinecone, `text-embedding-3-large`, a local corpus, and reranking. Uploaded product documents use SQL, BM25, and optional `text-embedding-3-small` vectors with RRF. The managed path does not run the old reranker.

The stored report has 39 answerable questions, Recall@5 1.0, and MRR 0.7936. Those are historical retrieval results. It also contains `citation_hit: 0.0`, `faithfulness: 0.8974`, and `abstention: 0.8298`. The latter fields use historical/proxy scoring and need investigation; they are not current semantic quality measurements. `evaluation.rag.validate` still prints PASS because it gates retrieval rather than those generation scores. Neither this PASS nor a retrieval hit proves the answer is useful or supported.

Implement: a benchmark that provisions a synthetic tenant, uploads the actual PDFs, retrieves through `TenantRetriever`, then exercises `/v1/chat` and the customer widget session. Gold evidence must identify document version, page, and chunk/span. Include upload, delete, replace, restart, and tenant-isolation cases. Preserve the old result as explicitly labeled historical evidence.

### P0 — Keyword filtering prevents semantic retrieval from recovering paraphrases

Evidence: `rag/managed.py:63`. Every chunk must share a non-stopword term with the query before BM25 or dense similarity runs. Therefore an embedding cannot recover a relevant chunk removed by this filter. The tokenizer also only recognizes ASCII alphanumeric terms, limiting non-English queries. Short and ambiguous queries need specific evaluation.

Implement: independent dense and sparse candidate generation over the authorized collection, followed by fusion. Calibrate relevance/abstention on the development set instead of using keyword overlap as the semantic gate. Keep the release English-only unless language-specific evals pass. Verify short follow-up queries use conversation context appropriately.

### P0 — Worker recovery and progress reporting need hardening

Evidence: `controlplane/worker.py:23` and `controlplane/outbox.py`. The outer loop and heartbeat loop lack recovery around database failures. Work is drained tenant by tenant; slow work delays other tenants. Per-job dispatch does catch provider/unknown-kind exceptions, so the external review's suggestion that any unknown job kind simply kills the process is too broad.

An independent heartbeat can remain fresh while draining stops making useful progress. Container restart policies help process exits but do not establish fair scheduling or queue progress.

Implement now: bounded backoff, clean shutdown, tenant-level exception isolation, heartbeat recovery, last-successful-drain timestamp, oldest pending job age, and dead-letter visibility. Test a database interruption, provider timeout, worker restart, and one slow tenant beside a fast one. Retain existing leases and idempotency. A global claiming queue is a later scaling change unless load tests show it is necessary now.

### P0 — Client-IP handling depends on a correctly configured proxy chain

Evidence: `gateway/routers/console.py:115` reads the first forwarded address directly. Chat admission uses request client information. Docker/Uvicorn can normalize addresses when the proxy is trusted; exact production behavior therefore depends on `TRUSTED_PROXY_IPS`, the Node proxy, and Caddy. The free edge overwrites forwarded-for on its frontend path, which is a useful existing control.

Implement: one trusted client-IP resolver, an explicit documented proxy topology, and tests through that topology showing forged incoming forwarded headers do not change signup/chat identities and distinct customers do not accidentally share the proxy's bucket. Do not add an unconditional Cloudflare-header dependency if Cloudflare is not the deployed edge.

### P0 — A reviewed working tree is not a reproducible release

There are hundreds of modified files, substantial line-ending churn, and untracked deployment/evaluation assets. `git archive` in the deployment workflow ships committed files only. The deployed commit can therefore omit the very files reviewed locally.

The existing Python environment and frontend dependencies were copied from Windows: Linux installation needs a clean platform-specific dependency setup. README still tells users to boot `main:app`, while root `main.py` is not the FastAPI entry point. It also describes infrastructure/paths that differ from the current product. Older pilot instructions use legacy tenant headers forbidden in production.

Implement: preserve current work, review meaningful diffs separately from line endings, identify canonical backend/frontend revisions, remove runtime databases and customer-like transcripts from future tracking after auditing their contents, and release from a clean checkout with frozen installs. Keep intentionally sanitized benchmark fixtures/reports. Do not delete data files or rewrite history casually.

### P0 — Hosting, recovery, and live-model capacity remain unproven

The free deployment provides a sensible starting topology and encrypted local backups, but its validation document explicitly says no cloud host or full local container run had been verified at that time. This review did not verify a live host either. Local encrypted backups on the same VM do not cover VM/disk loss; off-host transfer is currently a manual responsibility.

The free Compose configuration serializes local inference with a small queue. A chat may need several model stages. Per-call timeouts do not ensure the whole response fits the frontend timeout, and a 4,096-token local context needs checks against retrieved policy plus history. No representative latency, throughput, timeout, or quality benchmark exists for the target CPU host.

Implement: select and provision the host by day 1; run the exact production image/role; verify DNS, HTTPS, restricted-role PostgreSQL, SMTP if needed, worker readiness, host reboot, off-host backup and restore, and application rollback. Run cold and warm inference measurements. Choose a hosted provider only with an explicitly accepted budget; retain local inference if it meets the measured requirements. If host availability or acceptable inference is unresolved by day 2, reduce the launch scope or use an already available host.

### P1 — Retrieval and ingestion have predictable growth costs

Each retrieval loads active SQL content rows, materializes chunks, and rebuilds BM25. Selecting full `KnowledgeContentRow` objects also loads PDF bytes unnecessarily. Optional dense retrieval scans candidate vectors in Python. PDF parsing/embedding runs inside the request's threadpool with per-document limits, but there is no collection-level quota apparent in this path.

Implement first: query only chunk/vector fields; enforce pilot collection limits; measure at 100, 1,000, and 5,000 chunks. Add a bounded per-tenant index cache keyed by a durable collection revision only if timings justify it, with delete/replacement invalidation tests. Move ingestion to jobs if processing exceeds the request budget. Adopt pgvector/object storage when the measured corpus or backup costs justify migration; they are not prerequisites for one small brand.

### P1 — Cost controls and model telemetry are incomplete

`controlplane/quota.py` provides an atomic daily request cap, which is useful but not a token/cost cap. In `common/llm.py`, model telemetry callbacks are attached to OpenAI clients but not Ollama clients. Zero reported tokens for local inference must not be presented as zero compute cost or evidence of low usage. Global token prices also need care if several priced models are used.

Implement: request/tenant/case identifiers, stage latency, call counts, provider-reported tokens or explicit unknown status, configured prices, and an experiment spend cap. Add a whole-turn deadline and bounded admission before expensive inference. On timeout/cap/provider outage, persist the case and provide a clear handoff. Re-evaluate any fallback model before enabling it; silent cross-provider fallback changes quality, cost, and data handling.

### P1 — Account lifecycle and operational authorization are limited

Owner login exists, but the current owner session has no server-side revocation record. The legacy environment-password fallback can authenticate the seeded tenant. Separate operator identities, recovery/verification flows, and role-specific audit attribution are not a complete product capability.

For the invited pilot: disable legacy owner fallback in production, give each invited brand its own account, support session revocation, and document assisted account recovery. Avoid shared merchant/operator credentials. Full team RBAC/MFA is required before expanding to multiple independent operators or live approvals. Use established auth libraries when evolving this implementation.

### P1 — Real merchant integrations are a separate release scope

Mock provider tests prove local behavior, not Shopify/Stripe/SMTP interoperability. Shopify OAuth/inbound events are absent; the returns module is empty. Live refunds still require merchant-specific payment mapping, current refundable balance, provider contracts, and uncertain-result reconciliation. `PAYMENT_INTEGRATION_VERIFIED=1` is a configuration gate, not validation evidence.

For this week keep actions sandboxed. If real order lookup is essential, budget it as a separate read-only vertical slice with a development store and real email delivery. Do not claim that an approval means a refund was executed. OAuth/distribution and live actions should follow in later milestones with their own gates.

### P2 — Product presentation and code ownership are fragmented

There are React and Jinja operator surfaces, multiple product names, several deployment recipes, a separate frontend repository, and unused/broken historical modules. `gateway/main.py` is 1,144 lines. These make onboarding and reviewing harder, but a broad refactor would consume the launch week.

Pick one public product name, one supported console, one entry point, and one deployment runbook. Keep proxy/auth/customer routes that the React product uses. Do not bulk-remove template files: `web/AGENTS.md` explicitly requires preserving certain platform middleware, branding, preview bridge, and scripts. Archive or remove unused modules only after checking references and production builds. Keep public claims aligned with actual measured capabilities.

## Assessment of Claude's proposed improvements

Source: [external review directory](https://github.com/venkatpachala/Resolv/tree/PRITAM.EXE/main/docs/project-review), especially PDF pages 12–22. The following decisions are for this local product and this deadline.

| Suggestion | Decision | Implementation boundary |
| --- | --- | --- |
| Client-IP and worker recovery fixes | Do now | Validate the complete deployed request chain and queue progress |
| Remove legacy owner fallback | Do now | Preserve intentional platform administration separately |
| Cleanup, README, branding | Do a focused pass | Preserve routed/template dependencies and benchmark evidence |
| Redis and router split | Defer | Production limits already share SQL state; Redis is not needed for multiple API processes |
| Inbound merchant events | Later merchant milestone | Use authenticated, deduplicated provider events when integrations require them |
| Shopify install and complete returns | Later merchant milestone | Not required for document answers plus human support |
| Model gateway and fallbacks | Implement budget/degraded handoff now | Defer a new proxy and second provider |
| Object storage and pgvector | Measure first | SQL retrieval benchmarking is urgent; datastore migration is optional |
| Monitoring, load tests, restore drill | Do now | A small operating setup with tested alerts is sufficient |
| SSE, team roles, one console | One console now | Reliable handoff and access boundaries precede token streaming; team roles before team rollout |
| Staging and feature flags | Do now, minimally | Existing per-tenant controls plus a production-like staging environment |
| Canary infrastructure and billing | Later | Invite one brand first; no subscription system required for the pilot |

Specific corrections: localhost-only CORS is not automatically a blocker when the browser uses the same-origin frontend proxy/iframe. Configure it for the supported topology; do not open wildcard credentialed CORS. PostgreSQL binary storage is a capacity tradeoff, not intrinsically incorrect for a bounded pilot. Arbitrary 99.9% availability, first-token, high-concurrency, or recovery targets are design aspirations until the chosen deployment is measured. A list of vendors is not an implementation plan.

## Evaluation and benchmark specification

Build 150 human-reviewed cases: 100 development and 50 locked acceptance cases, split by scenario family so paraphrases of a tuning example do not leak into acceptance. Suggested total composition: 60 direct policy questions, 25 paraphrase/typo/short-context questions, 25 unsupported or ambiguous questions, 15 conflicting/versioned/deleted-document questions, 15 workflow/approval state cases, and 10 handoff/isolation cases. Use at least three synthetic brand collections with distinct policies. Reuse historical examples only after relabeling them against the actual uploaded documents.

Keep deterministic authorization, tenant boundary, and replay tests as additional suites, not just ten sampled cases. Build 20 coherent multi-turn scenarios. For ordinary retrieval rows, record question, tenant, source digest/version, gold evidence span/chunk, required facts, forbidden claims, expected answerability, route, risk class, and expected action state. For scenarios, add stable customer/session identifiers and expected intermediate transitions.

Compare three controlled configurations on development data: current managed BM25; corrected sparse+dense RRF if embeddings are in budget; best retrieval with simpler FAQ routing to test whether model calls can be removed. Hold model, documents, prompts, and decoding fixed for retrieval experiments. Hold retrieval fixed for model experiments. Do not migrate storage, change chunking, and switch models in the same experiment. Select on development data, then run the locked acceptance set once; if a new version is developed after a failure, retain the failure and version the evaluation history.

Use deterministic graders for ownership, tool/state transitions, replay, invalid citations, and claim-vs-execution consistency. Use human review and an independently configured source-aware judge for semantic correctness and unsupported assertions. Calibrate the judge on at least 30–50 human-rated outputs; report disagreements and resolve high-risk cases manually. A fact-coverage string check is a useful proxy, not a semantic faithfulness score. This follows the [OpenAI evaluation guidance](https://developers.openai.com/api/docs/guides/evaluation-best-practices) on task-specific evals and human calibration.

Proposed acceptance targets below are product choices, not measured current scores:

| Metric | Initial gate | Measurement |
| --- | --- | --- |
| Retrieval Recall@5 | At least 95% | Uploaded-document answerable subset; include denominator and confidence interval |
| MRR | Report; aim at least 0.75 | Same product-path gold evidence |
| Answer correctness | At least 90% overall; all high-risk cases reviewed | Include failures/timeouts as unsuccessful cases |
| Grounded factual claims | At least 95% | Claim/source support; report case-level unsupported-answer rate too |
| Citation validity | At least 95% on answerable cases; no fabricated source IDs | Check actual supporting evidence, not only nonempty citation strings |
| Unsupported-question abstention | At least 95% | Explicit unanswerable slice |
| False abstention | At most 10% | Explicit answerable slice |
| Authorization, isolation, duplicate action regression | Zero observed failures | Required deterministic and concurrency suites |
| Full policy reply latency | Proposed p50 <= 5 s and p95 <= 12 s at admitted load | Validate on the chosen host/model; adjust scope if infeasible |
| Non-model desk API p95 | Proposed <= 500 ms at pilot load | Exclude cold starts and report them separately |
| Unexpected request failures | Below 1% during defined admitted load | Also report 429, timeout, and rejected-request rates separately |
| Outbox lag | Proposed p95 <= 30 s | Recovery run plus normal operation |
| Cost | Publish tokens and configured cost per turn/case | Choose an explicit spending ceiling before provider runs |

Small samples have wide uncertainty. Zero failures in a finite test is not a guarantee. Show counts and Wilson intervals for proportions; do not claim 99.9% availability from a short pilot. Repeat 30 representative model cases three times to expose output variance, without treating repetitions as independent coverage.

Performance runs: 1, 3, and 5 concurrent customer chats for the chosen pilot configuration; a short 10-client overload test to verify bounded rejection and continuing operator access; a separate non-model API test. Each steady run should last at least 10–15 minutes and collect enough completions to make percentile claims useful. Record hardware, container limits, model version, context/output limits, CPU/RAM, cold start, queue wait, completion throughput, and failure categories. Start with a lower admitted load if local inference requires it. Use [k6 thresholds](https://grafana.com/docs/k6/latest/using-k6/thresholds/) to make the selected latency/error limits executable CI gates.

Every published run needs a release SHA, dirty-tree status, dataset/document digests, prompt versions, model/provider/version, retrieval configuration, tool mode, hardware, timestamps, sample counts, all failures, usage, and grading method. Store raw synthetic results and a readable summary. Never publish customer PII, credentials, or private evidence.

## Seven-day execution plan

Assumption: one focused engineer working full days, one available pilot reviewer/brand, and host/provider access by day 1. A second contributor can own deployment/product journeys while the first owns eval/retrieval, agreeing on API and dataset contracts before parallel changes. Dates are 21–27 December 2026 if work starts today.

| Day | Work | Concrete exit condition |
| --- | --- | --- |
| 1 — Reproducible baseline | Preserve/reconcile current work; clean Linux dependency installs; choose host and inference budget; document pilot scope; stage canonical revisions; recruit pilot brand immediately | Clean-checkout backend/frontend checks and production build; staging URL; manifest of release/config; no runtime DB/transcripts in release |
| 2 — Honest eval gates | Implement schema, thresholds, negative controls, provenance, stable sessions, and uploaded-policy fixtures; label development/acceptance sets | Fabricated/no-citation/failed-abstention controls fail; baseline report for actual managed path; acceptance set frozen |
| 3 — Improve measured retrieval | Fix keyword prefilter; compare BM25 and optional dense RRF; improve short-context and abstention only where data shows failures; avoid unnecessary PDF loading | Development-set improvement with slice breakdown and no ownership regressions; select one candidate |
| 4 — Runtime and worker resilience | Trusted-IP handling, worker recovery/progress, whole-turn deadline/admission, local telemetry, legacy owner restriction/session revocation; database and provider interruption tests | Required regression suites green; slow tenant does not indefinitely block unrelated work; clear persisted handoff on generation failure |
| 5 — Production-like staging | Exact release images, restricted PostgreSQL, DNS/TLS, operator/widget browser journeys, SMTP where in scope; load/overload runs; off-host backup restore and rollback drills | Recorded capacity envelope, successful restore and app rollback, working alerts, deterministic tool mode confirmed |
| 6 — Acceptance and invited pilot | Run locked acceptance eval; review failures/high-risk cases; invite one brand; supervise first real sessions; keep sandbox actions separate | Required quality gates pass; try to observe 10–20 genuine sessions and human corrections; record actual volume honestly |
| 7 — Controlled public showcase | Promote tested release; publish demo with resettable synthetic tenant, architecture, benchmark card, limitations, short video, and incident/runbook evidence | Public HTTPS demo usable without contacting you; one reproducible command sequence; truthful case study and release tag |

Use the end of day 5 as the infrastructure go/no-go and day 6 as the quality go/no-go. If either fails, publish a clearly labeled supervised demo with synthetic data and defer real customer handling. If no merchant participates, report usability testing with recruited users; do not relabel it as merchant adoption. Unexpected blockers consume feature scope, not the acceptance criteria.

## What to publish for hiring

For applied AI roles: task definition, labeled data and provenance, per-slice failure taxonomy, retrieval ablation, source-aware answer eval, judge calibration, quality/latency/cost tradeoff, and a documented example where the system abstains correctly.

For backend roles: tenant/RLS boundary, API contracts, durable approval transitions, lease recovery, stable provider idempotency, outbox isolation, concurrency tests, bounded admission, backup restore evidence, deployment reproducibility, and traces tied to release/request IDs.

Prepare a three-minute demo: upload a synthetic policy, ask a paraphrase, inspect evidence, ask an unsupported question, transfer to a human, reply and resolve, then separately show a sandbox approval/retry and its audit history. Keep the public demo resettable and rate-limited. Explain one architectural tradeoff with measured evidence. Avoid unsupported claims such as enterprise ready, guaranteed exactly once, autonomous real refunds, 100% accuracy, or user/time savings without observed measurements.

Use a resume claim with fields filled only after measurement: “Built and deployed a tenant-isolated support assistant with cited retrieval and supervised workflows; evaluated on N held-out cases, achieving X% correctness and Y% supported citations at Z-second p95 under C concurrent sessions; validated replay safety and PostgreSQL recovery.”
