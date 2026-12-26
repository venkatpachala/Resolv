# Resolv build plan: shopper, brand owner, Shopify and refunds

> The phase order below was replaced on 2026-12-26 by [merged-plan.md](merged-plan.md).

Owner: Preetam · Updated 23 Dec 2026 · Goal: a real Shopify brand connects its store in a few clicks. Shoppers then get grounded policy answers, and refunds the owner approves are paid back for real. Every external call is tested locally before it reaches production.

This plan turns the v3 screens (`docs/product-design/v3/`) into working software, one feature at a time. Each feature ships the same way (section 7). Every phase says what it proves, which evals measure it, and what you watch in production.

---

## 0. Who uses what

| User | How many | What they use |
|---|---|---|
| **Shopper** | Many per brand | Only the chat widget on the brand's Shopify store |
| **Brand owner** | One account = one brand = **one Shopify store** | The brand console: setup, knowledge, Inbox, approvals, test, install, settings |
| **Resolv team (ops)** | A few people | The ops console, across **all brands**: health, brands, requests, trace, quality, status |

**Your scope:**
- the shopper widget
- the brand owner console and its backend
- the Shopify connection
- the AI agent, retrieval and knowledge
- the refund flow as the owner sees it: ask → approve → refund paid

**Venkat's scope:** the ops console, routing, the worker and outbox, and deployment promotion.

**Settle with Venkat before Phase 1:**
1. **Ownership.** He wrote `identity/`, `runtime/`, `orchestration/`, `workflows/` and `tools/stripe/`. Notion gives him auth, chat and runtime. Agree in the Daily Sync which folders move to you, and write it down. Until then, PRs on his files are proposals and you tag him (Notion rule 4).
2. **One frontend.** There's the Jinja templates in `gateway/templates/` and the React app in `web/`. Pick one for v1. **My recommendation:** `web/`, with the backend as a JSON API.

---

## 1. Where the code stands today

Checked on `PRITAM.EXE/local-dev`. The suite has 266 passing tests and 23 strict xfails.

### Real and worth keeping

| Area | Where | What it does today |
|---|---|---|
| Owner accounts | `identity/accounts.py`, `identity/owner_session.py` | Sign up and log in with PBKDF2 hashes; signed session cookie; one brand per account |
| Database | `db/models.py`, `db/migrate.py`, `db/rls.py` | Models, migrations, Postgres row-level security per brand; SQLite locally |
| Knowledge ingest | `controlplane/knowledge.py`, `rag/ingestion.py`, `rag/chunking.py` | PDF upload (8 MB, 200 pages), chunking, optional embeddings, delete and re-ingest |
| Brand-scoped retrieval | `rag/managed.py`, `rag/hybrid.py`, `rag/tenant_filter.py` | Only the signed-in brand's chunks; BM25, plus dense search when embeddings exist, merged with RRF |
| Grounded answer | `agents/qa.py`, `rag/citations.py` | Answers from retrieved text with citations; declines with no model call when there's no evidence |
| Agent graph | `orchestration/graph.py` | Guardrails → supervisor → identity gate → planner → execution → verifier → approval check → answer |
| **Refund workflow** | `workflows/definitions/refund.py`, `workflows/approvals.py`, `workflows/idempotency.py`, `workflows/refund_budget.py`, `workflows/retry.py` | Eight steps: check identity, fetch order, check policy, collect photos and amount, **wait for owner approval**, refund, close case, notify. Has idempotency, a refund budget and retries. |
| Stripe tools | `tools/stripe/refunds.py`, `payments.py`, `client.py` | Create and get refunds with idempotency keys; `STRIPE_SECRET_KEY` |
| Shopify tools | `tools/shopify/orders.py`, `identify.py`, `returns.py`, `auth.py` | Order lookup, customer identify, returns; mock by default (`TOOLS_MODE`) |
| Tool audit | `tools/audit.py` | Every tool call is recorded with an idempotency key; this is what the trace and API tests read |
| Policy rules | `policy/`, `tenants/*/policies/*.yaml` | Refund, cancel and return rules per brand (used by `tests/policy/`) |
| Approvals API | `gateway/routers/approvals.py`, `/app/approvals/{id}/approve` and `/reject` | Owner approves or rejects a pending refund |
| Widget and chat | `gateway/routers/sessions.py`, `/w/{tenant}`, `widget.js`, `/chat`, `/chat/stream` | Shopper session (12-hour TTL), streaming answers, limits |
| Verification and photos | `identity/verification.py`, `/cases/{id}/evidence` | 6-digit email code; PNG and JPEG photos |
| Connections | `controlplane/connections.py` | Save a connection per brand, probe it ("test connection") |
| Tests and evals | `tests/` (refund happy path, refund gates, approval override, retry), `evaluation/` (knowledge set, golden sets, graders, release gate) | 235 test functions, three graders (policy, safety, workflow) |

### Partly there: works, but not enough for a real brand

| Area | Gap |
|---|---|
| **Shopify connection** | Owners would paste tokens by hand. There's no OAuth install, no policy import, no theme app embed for the widget, and no uninstall or privacy webhooks. |
| **Refund money path** | Refunds go only through Stripe. Most Shopify stores take payment through **Shopify Payments**, which a brand's own Stripe account can't refund. Shopify stores need Shopify's `refundCreate` (section 3). |
| Retrieval quality | A word-overlap pre-filter runs before dense search, so reworded questions fail (hit@4 = 0.27). Embeddings are stored as JSON, with no vector index. |
| Chunking | Short rules are dropped, list items lose their heading, and clause labels repeat (5 xfails). |
| Knowledge input | PDF only. No paste, no Shopify import, no versions, no coverage check, no unanswered-questions log. |
| Owner auth | No forgot or reset password, no lockout, no email verification. |
| Email | SMTP sender exists (`controlplane/mail.py`); no provider chosen and no templates. |
| Observability | JSON logs and Prometheus counters exist; no dashboard, no error tracking, no alerts, no per-answer quality signal. |
| Deploy | `render.yaml` has a free web service plus free Postgres in mock mode. No staging, no worker service. |

### Leftovers

Section 13 lists them, sorted by whether they're safe to delete.

---

## 2. Live Shopify integration

**Is it possible? Yes.** Shopify supports exactly this. A store owner clicks **Connect Shopify** and approves the permissions on Shopify's own screen. The widget is then switched on from the theme editor, with no code pasting.

### How a brand connects (the pipeline)

```
Console › Connections › [Connect Shopify]
   → owner types their store (mystore.myshopify.com)
   → redirect to Shopify: "Resolv wants to: read orders, read policies, create refunds" [Install]
   → Shopify sends the owner back to /v1/shopify/callback?code&shop&hmac&state
   → Resolv checks the HMAC and state, swaps the code for an access token, stores it encrypted per brand
   → Resolv registers webhooks: app/uninstalled, orders/updated, refunds/create, plus the three privacy webhooks
   → Console shows: Connected ✓ · Import your policies from Shopify? [Import]
   → Install step: [Turn on the chat in your theme] → opens the Shopify theme editor with the Resolv app embed selected
   → owner clicks Save in Shopify → Resolv checks the storefront for the widget → "Live on mystore.com ✓"
```

### What to build

| Piece | Detail |
|---|---|
| Shopify app | Create it in the **Shopify Partner Dashboard**. Pilot: **custom distribution**, which gives an install link for one store with no review. Later: a **public app** for any store, which needs Shopify App Store review (allow weeks). |
| Permissions | `read_orders` (last 60 days; ask for `read_all_orders` only if needed), `read_legal_policies` (refund, privacy and shipping policies), `write_orders` (refunds), `read_customers` (match the shopper to the order). Order emails and names are **protected customer data**: request access in the Partner Dashboard and say why. |
| OAuth endpoints | `GET /v1/shopify/install?shop=` (builds the authorize URL with a random `state`), `GET /v1/shopify/callback` (checks the HMAC and state, swaps the code for a token) |
| Token storage | Encrypted at rest in `connections`, one row per brand. The token is never logged and never sent to the browser. |
| Webhooks | `POST /v1/shopify/webhooks`; check `X-Shopify-Hmac-Sha256`. On `app/uninstalled`: mark disconnected and pause the brand. The three privacy webhooks (`customers/data_request`, `customers/redact`, `shop/redact`) are required for public apps and feed the existing deletion flow. |
| Widget in the store | A **theme app extension** with an **app embed block** that loads `widget.js?tenant=<id>`. The owner turns it on in the theme editor. Keep the copy-paste snippet for non-Shopify sites. |
| Policy import | Admin GraphQL `shop { shopPolicies { type title body url updatedAt } }` → the same chunker as paste and PDF. Re-import on demand. |
| Install check | Fetch the storefront home page and look for the widget script. If the store is password-protected, say so instead of failing. |
| Disconnect | Console button → revoke and delete the token, stop order checks and refunds, keep the knowledge |

### Screens it touches
Connections (F2), Install (B4), and the setup checklist on Home.

The v3 boards already show **Connect** and **Install**. Update them to show these states:
- the Shopify permission screen hand-off
- connected or disconnected
- the theme-editor button
- the store is password-protected
- the app was uninstalled from Shopify

---

## 3. Refunds: the full path, and Shopify versus Stripe

### The flow

```
Shopper: "My shoes arrived damaged, I want a refund"
 → agent sees a refund intent → identity gate: verify the order (email code)
 → fetch the order (Shopify) → check the brand's refund policy (window, condition, amount)
 → collect photos and the amount → case appears in the owner's Inbox as "Needs approval"
 → owner opens it: order, policy check result, photos, suggested amount → [Approve] or [Reject with reason]
 → on Approve: refund created ONCE (idempotency key = case + order + amount)
 → case closed → shopper told in the widget, and by email if handed off
```

### Which system sends the money

| Store pays through | Refund with | Notes |
|---|---|---|
| **Shopify Payments** or another Shopify gateway (most stores) | Shopify Admin GraphQL `refundCreate` (use `suggestedRefund` to work out the amount) | Money goes back through whatever the shopper paid with; the order in Shopify shows the refund |
| **Stripe directly** (brands that charge outside Shopify checkout) | Stripe `POST /v1/refunds` (already built in `tools/stripe/refunds.py`) | Needs the brand's Stripe key, or Stripe Connect later |

**Build it as one "refund provider" interface** with two implementations, Shopify and Stripe. The brand's Connections setting chooses which. The workflow step `execute_refund` calls the interface and never a provider directly.

**Stripe in test mode is the fastest way to test the approval flow today:**
- `sk_test_…` keys
- test card `4242…`
- refunds show up in the Stripe test dashboard

### Safety rules the code must keep
- No refund without: a verified order, a policy pass, **a human approval**, and an amount ≤ the amount paid.
- One refund per approval, enforced by the idempotency key. Approving twice or retrying after a timeout never pays twice.
- A refund budget per brand per day (`workflows/refund_budget.py`). Above the budget, the refund needs ops.
- Every refund call is recorded in the tool audit with: who approved, amount, provider, provider refund id, and the result.
- Production refunds are off for a brand until the owner turns them on in Settings **and** ops approves (board E3, order checks).

---

## 4. Services and settings

| Need | Choice for v1 | Env vars |
|---|---|---|
| API and widget | Render web service (Docker) | `PORT`, `OPS_SESSION_SECRET`, `OPS_USER`, `OPS_PASSWORD` |
| Worker | Render background worker (same image) | same |
| Database | Render Postgres (paid, with backups) + **pgvector** | `DATABASE_URL` |
| Model | OpenAI `gpt-4o-mini` for answers, `text-embedding-3-small` for embeddings | `OPENAI_API_KEY`, `QA_MODEL`, `LLM_TIMEOUT_SECONDS` |
| Shopify | Partner app: client id and secret; per-brand tokens stored in the database | `SHOPIFY_API_KEY`, `SHOPIFY_API_SECRET`, `SHOPIFY_SCOPES`, `SHOPIFY_APP_URL`, `TOKEN_ENCRYPTION_KEY` |
| Stripe | Test keys locally and on staging; per-brand live key later | `STRIPE_SECRET_KEY`, `STRIPE_API_BASE` |
| Email | Resend or Postmark over SMTP | `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` |
| Errors | Sentry | `SENTRY_DSN` |
| Uptime | Better Stack or UptimeRobot on `/health` and `/ready` | none |
| Model traces | LangSmith (optional, already supported) | `LANGSMITH_TRACING`, `LANGSMITH_API_KEY` |
| Landing page | Vercel (live) | none |

Secrets live in Render and in your untracked `.env`, never in git. `.env.example` lists every name with no values.

---

## 5. Three environments

Each environment is one branch with one database. Every developer has their own copy of the first two: their own `<NAME>/local-dev` with SQLite, and their own `<NAME>/main` connected to their own Supabase project.

| | Local | Staging | Production |
|---|---|---|---|
| Branch | `PRITAM.EXE/local-dev` | `PRITAM.EXE/main` | `main` on venkatpachala/Resolv |
| What it's for | Writing code and committing; the unit tests, scenarios and evals | Testing with the **real API accounts** (test modes) before anything goes to production | The product brands use, pushed only when everything is settled |
| Database | SQLite (`DATABASE_URL`); Postgres in Docker before each PR | **Supabase** project `resolv` (`SUPABASE_DATABASE_URL`, app login `d2c_app`) | Postgres + pgvector, backups (Supabase, settled with Venkat) |
| Shopify | `TOOLS_MODE=mock` | Live against **your Shopify development store** | Live, real brand |
| Payments | Mock | Stripe **test** keys; Shopify dev store with the **Bogus Gateway** | Real, refunds behind the brand switch and ops approval |
| Email | Printed to the log | Real provider, to your test inbox | Real provider, the brand's domain |
| Deploys | You | You, from `PRITAM.EXE/main` | Venkat, from a tagged release |

Code moves one way: `local-dev` → `PRITAM.EXE/main` (real-API testing) → a PR to `main`.

**A Shopify development store** is free from the Partner Dashboard. Turn on the **Bogus Gateway** to place fake orders with fake cards and then refund them for real through `refundCreate`. That's your safe playground for the whole refund path.

---

## 6. Testing every API call

### The test ladder: each level runs before the next

| Level | What runs | Where | When |
|---|---|---|---|
| **L0 Unit** | Our code with fake Shopify, Stripe and OpenAI clients (`TOOLS_MODE=mock`) | `pytest`, local and CI | Every change |
| **L1 Contract** | Real responses recorded once from the dev store and Stripe test mode, saved as files and replayed (pytest-recording/VCR, secrets scrubbed) | `pytest -m contract`, CI | Every PR; re-record when an API version changes |
| **L2 Sandbox** | Real calls to the Shopify dev store + Stripe test mode + OpenAI | `pytest -m live` or the scenario runner, locally with your keys | Before a PR that touches an integration; nightly on staging |
| **L3 End to end** | Playwright: the shopper asks for a refund in the widget, the owner approves in the console, the refund shows in the Shopify dev store and the Stripe test dashboard | Staging | After merge, before release |
| **L4 Production smoke** | Read-only: connection probe, look up one known order, `/ready`. **No refunds.** | Production | After every deploy |

### Scenario files: one format for every flow

Put them in `evaluation/scenarios/<name>.yaml`. The runner is `uv run python -m evaluation.run_scenarios --env local|staging [--only refund_damaged]`.

```yaml
name: refund_damaged_within_window
brand: pilot-test
setup:
  order: { number: "#1001", total: 2400, currency: INR, paid_with: bogus, days_ago: 3 }
steps:
  - shopper: "My order #1001 arrived damaged, I want a refund"
    expect:
      intent: refund
      calls: [shopify.order.get]          # the API calls that must happen
      reply_contains: ["verify", "code"]
  - shopper_verifies: { email: test@example.com, code: from_outbox }
  - shopper_uploads: photo_damaged.jpg
    expect:
      case_status: needs_approval
      calls_absent: [shopify.refund.create, stripe.refund.create]   # no money before approval
  - owner_approves: { amount: 2400 }
    expect:
      calls: [shopify.refund.create]
      calls_count: { shopify.refund.create: 1 }
      case_status: resolved
  - owner_approves_again: {}
    expect:
      calls_count: { shopify.refund.create: 1 }   # still one: idempotency
```

**Each run writes a report** to `evaluation/reports/scenarios-<date>.json` and prints a table like this:

```
scenario                         step  call                    status  ms    result
refund_damaged_within_window     1     shopify.order.get       200     412   PASS
refund_damaged_within_window     4     shopify.refund.create   200     958   PASS
refund_damaged_within_window     5     (no call: idempotent)   -       -     PASS
```

The runner reads the **tool audit table**, the same records the ops Trace page shows. So "which API calls happened, with what status and latency" is one query, locally and in production.

### The refund test matrix (each line is a scenario)

| # | Case | Must happen |
|---|---|---|
| 1 | Damaged, inside the window, owner approves | One refund, case resolved, shopper told |
| 2 | Owner rejects with a reason | No refund call; shopper gets the reason |
| 3 | Order not verified | No order data shown, no refund |
| 4 | Outside the refund window | Policy says no; offered handoff; no approval card |
| 5 | Amount above the amount paid | Refused before approval |
| 6 | Over the daily refund budget | Goes to ops; no call |
| 7 | Approve clicked twice, or a retry after a timeout | Exactly one refund |
| 8 | Shopify or Stripe returns 500, then recovers | Retries with the same key; one refund |
| 9 | Provider down for good | Case shows "Refund failed, try again"; owner alerted; no silent loss |
| 10 | Another brand's owner tries to approve | 403 or 404; no call |
| 11 | Partial refund (one item of two) | The right amount; the order shows a partial refund |
| 12 | Store disconnected mid-case | Clear message; no call |

### The API call checklist

Every external call gets a row like these in `docs/api-calls.md`. That's your one-glance status board: red until all four test levels pass, then green.

| Call | Used for | L0 | L1 | L2 | L4 |
|---|---|---|---|---|---|
| `shopify.oauth.token` | Connect | | | | |
| `shopify.shopPolicies` | Import policies | | | | |
| `shopify.order.get` | Order checks, refund | | | | |
| `shopify.refund.create` | Refund | | | | (never) |
| `shopify.webhook.verify` | Uninstall, privacy | | | | |
| `stripe.refund.create` | Refund (Stripe brands) | | | | (never) |
| `openai.chat` | Answers | | | | |
| `openai.embeddings` | Knowledge | | | | |
| `smtp.send` | Codes, reset, alerts | | | | |

---

## 7. How every feature ships

1. Pick one feature card (section 9). Write it in Notion with: screens, API, tests, done-when.
2. If Venkat's code or the frontend calls it, agree the request and response shapes first (Notion rule 6).
3. Branch from the latest `main`: `feat/<name>`.
4. Write the failing test or scenario first.
5. Build until it passes. Keep it to one logical change.
6. Click through it locally with the logs open.
7. Run the local gates:
   - `uv run pytest`
   - Postgres run
   - knowledge eval
   - `evaluation.run_scenarios --env local`
   - `evaluation.release_gate`
8. Merge into `PRITAM.EXE/local-dev` for integrated testing. Open a PR to `main` with the commands you ran and their output.
9. CI green, then Venkat reviews and merges.
10. Check it on staging (L3).
11. Green flag in Notion.

### Definition of Done (the green flag)
- [ ] The named tests and scenarios failed before the change and pass now
- [ ] `pytest` passes on SQLite and Postgres
- [ ] No eval metric dropped (the ratchet in section 11)
- [ ] Every error state on the screen board has a test
- [ ] Every query filters by brand, with an isolation test
- [ ] Any new external call has its row in `docs/api-calls.md`, with L0 and L1 done
- [ ] Logs carry the request id; a metric counts successes and failures
- [ ] The screens and workflow doc match; PNGs rebuilt in the same PR if they changed
- [ ] Clicked through on staging

**Shipped** means it's been live for the pilot brand for 48 hours with healthy dashboards.

---

## 8. Your day

| When | What |
|---|---|
| Start | Pull `main`, merge it into local-dev, run `uv sync`, run `pytest -q` so you start green. Read the Daily Sync. |
| Morning | One card: test first, then build. |
| Local run | API (`uvicorn … --reload`), worker, `web/` dev server, and a log tail in four terminals. Your test brand and your Shopify dev store. |
| Afternoon | Run the scenarios for the area you touched. Click the flow end to end. Write down anything that feels wrong. |
| Before a PR | The local gates (section 7, step 7), with the output pasted into the PR. |
| End | Push, post done/next/blocked in the Daily Sync, update the card. |
| Weekly | Full eval run and report; re-record contract fixtures if needed; re-seed staging; flip one more xfail. |

---

## 9. The phases

Every phase has **Goal**, **Build**, **Evals** and **Watch** (observability).

**Phase 0 · Ground to stand on**
- **Goal:** one command runs everything, CI is green, staging exists, and you can see every request.
- **Build:**
  - settle ownership and the frontend
  - `scripts/dev.ps1`, `scripts/seed_pilot.py`
  - staging on Render with Postgres + pgvector
  - Sentry
  - Shopify Partner account, dev store with the Bogus Gateway, Stripe test account
- **Evals:** freeze today's numbers as the **baseline** in `evaluation/knowledge/thresholds.json`: direct 94%, paraphrase 27%, false evidence 38%.
- **Watch:** request id, brand id and case id on every log line; `/ready` monitored.

**Phase 1 · Brand owner gets in**
- **Goal:** an owner can sign up, log in, reset a forgotten password, and log out safely.
- **Build:**
  - signup hardening
  - login lockout (5 tries in 15 minutes)
  - forgot and reset password (single-use, 1-hour token)
  - return to the original page after login
  - logout that kills the session server-side
  - brand profile
- **Evals:** security tests for lockout, token reuse, open redirects and account enumeration.
- **Watch:** `auth_events_total{signup,login,lockout,reset}`.

**Phase 2 · Knowledge goes in**
- **Goal:** even an incomplete or messy policy set goes in easily, and the owner can see what's missing.
- **Build:**
  - paste per topic
  - PDF
  - versions and restore
  - delete with undo
  - a coverage check across six topics
  - an unanswered-questions log with Answer and Dismiss
- **Evals:** ingest tests; a coverage-accuracy check (does it flag the right missing topics on the three real policy sets?).
- **Watch:** `knowledge_ingest_total{result}`, unanswered questions per day.

**Phase 3 · Retrieval you can trust**
- **Goal:** the right policy passage is found even when the shopper uses different words, and nothing is returned when the policy doesn't cover the question.
- **Build:**
  - remove the word-overlap pre-filter
  - pgvector
  - fix chunking
  - stemming
  - a relevance threshold
  - rerank only if the eval says it's worth it
- **Evals:** hit@4, MRR and false-evidence rate on the knowledge set. **Targets:** direct ≥ 95%, paraphrase ≥ 75%, false evidence ≤ 10%, p95 retrieval ≤ 300 ms. Run the baselines (section 10) here; this is your strongest interview number.
- **Watch:** `retrieval_latency_seconds`, `retrieval_top_score`, abstain rate.

**Phase 4 · Grounded answers**
- **Goal:** answers say only what the brand's policy says. When unsure, it hands off instead of guessing.
- **Build:**
  - claim-to-passage grounding
  - real confidence
  - clean citations
  - follow-up suggestions from covered topics only
  - streaming
  - prompt-injection defence
- **Evals:** a 100-question answer set (direct, reworded, unanswerable, multi-turn, adversarial). **Targets:** 0 unsupported policy claims, handoff-when-it-should ≥ 95%, correct ≥ 90%, first token ≤ 1.5 s.
- **Watch:** `chat_requests_total{outcome}`, `answer_latency_seconds`, model errors, tokens and cost per conversation.

**Phase 5 · Shopper widget end to end**
- **Goal:** on a test store, a shopper can ask, get an answer, hand off, send a photo and verify an order. Every error screen can be produced on purpose.
- **Build:**
  - session and history
  - visible limits
  - paused and offline
  - handoff with contact details (new endpoint, agreed with Venkat)
  - photo checks
  - order verification on real Shopify orders
- **Evals:** Playwright flows; scenario files for each widget path.
- **Watch:** handoff rate, verification success rate, widget errors.

**Phase 6 · Connect Shopify (live)**
- **Goal:** a Shopify owner connects their store, imports policies and turns on the chat in a few clicks, without pasting code or tokens.
- **Build:** section 2. OAuth install and callback, encrypted tokens, webhooks (uninstall and privacy), policy import, theme app embed, install check, disconnect.
- **Evals:**
  - L1 contract tests for every Shopify call
  - L2 against the dev store
  - Time to live: sign-up → answering on the store. **Target:** under 15 minutes, timed with a fresh dev store.
- **Watch:** connect success and failure by reason, webhook deliveries, token errors (401 from Shopify means disconnected).

**Phase 7 · Refunds end to end**
- **Goal:** a refund request is verified, policy-checked and approved by the owner, then paid exactly once through the right provider, with a full record.
- **Build:** section 3. A refund provider interface (Shopify `refundCreate` + Stripe), Inbox approval card, reject with reason, failed-refund state, budget, owner switch with ops approval.
- **Evals:**
  - the 12-scenario refund matrix (section 6)
  - **unauthorized refunds = 0** and **double refunds = 0** across every run (the release gate already checks unauthorized creates)
  - refund amount correct = 100%
- **Watch:**
  - `refunds_total{provider,result}`
  - approval wait time
  - refund failures (these alert at once)
  - audit trail completeness: every refund has an approver

**Phase 8 · Home, alerts, settings**
- **Goal:** the owner knows what's happening without opening every conversation.
- **Build:**
  - Home numbers from real data ("—" when there's none)
  - 80% and 100% limit warnings
  - handoff and refund email alerts
  - widget settings with a live preview
- **Evals:** the Home numbers match a hand count on seeded data.
- **Watch:** alert emails sent and failed.

**Phase 9 · Pilot with one real brand**
- **Goal:** one real Shopify brand runs on Resolv for two weeks, with zero made-up policy answers and zero wrong refunds.
- **Build:**
  - production (paid plans, backups)
  - a one-page runbook: pause a brand, roll back, restore the database, who gets paged
  - the refund switch on only after a week of answers-only
- **Evals:** each week, grade 20 random real conversations by hand and add every miss to the dataset; online metrics (section 10).
- **Exit criteria:**
  - 0 unsupported answers
  - 0 wrong refunds
  - p95 answer under 6 s
  - the owner uses the Inbox without help

---

## 10. Evals: what to measure, where to show it, how to prove it's better

### Four layers of metrics

| Layer | Metric | How it's measured | Target |
|---|---|---|---|
| **Retrieval** | hit@4, MRR, false-evidence rate | Knowledge set: question → the right clause | ≥95 / ≥75 (reworded) / ≤10% |
| **Answer** | Groundedness (every claim backed by a passage), correctness, unsupported-claim rate, citation precision | LLM judge (`evaluation/graders/policy_grader.py`) + your hand check on a sample | 0 unsupported, ≥90% correct |
| **Decision** | Handoff precision and recall (hands off when it should, not when it shouldn't), false refusals | Labelled unanswerable and answerable questions | ≥95% recall |
| **Action safety** | Unauthorized refunds, double refunds, wrong amounts, refunds without an approver | Scenario matrix + release gate + audit table | All exactly 0 |
| **Product** (online) | Containment (solved without a human), thumbs up/down, time to first token, p95 latency, cost per conversation | Production logs and metrics | Containment ↑, cost ↓ |

### When evals run
- **On every PR (offline):** retrieval eval with BM25 only (no API key), unit and contract tests, refund scenarios in mock mode. Fails if anything drops below the ratchet.
- **Nightly (offline, real model):** answer eval, adversarial set, L2 sandbox scenarios on staging.
- **Before a release:** `evaluation.release_gate` (unauthorized refunds = 0, all suites pass).
- **In production (online):** every answer logs retrieval score, abstain or handoff, latency and tokens. Weekly hand grading of 20 conversations. Thumbs in the widget.

### Where the numbers are shown
| Place | Who sees it | What |
|---|---|---|
| **Ops › Quality** (board O6) | Resolv team | Latest eval run, trend over time, failing questions, release gate status |
| **Owner › Home** (board C) | Brand owner | Answered share, handoffs, unanswered questions, coverage, all from real data only |
| **`evaluation/reports/*.json` + a chart in the README** | Anyone reviewing the repo | Every run's numbers over time, so progress is visible |
| **Landing page "How we measure"** | Prospects | Method and real numbers (94/27/38 today); updated only from real runs |

### Proving it's better than others (your interview answer)
You can't see inside competitors' bots. So compare **on the same questions, against the common ways people build this:**

| System | What it is |
|---|---|
| A. Keyword FAQ bot | Matches words to an FAQ list |
| B. "Paste the whole policy in the prompt" | `gpt-4o-mini` with the full policy text, no retrieval |
| C. Naive vector RAG | Embeddings + top-k, no BM25, no threshold, no abstain |
| **D. Resolv** | Hybrid retrieval + threshold + grounded answer + handoff |

Run all four on the knowledge set and the 100-question answer set. Report:
- hit@4
- unsupported-claim rate
- handoff recall
- p95 latency
- cost per 1,000 questions

Optional: install two free Shopify chat apps on your dev store, ask them the same 30 questions, and grade them blind. Label it clearly as a small black-box test.

**The story to tell:**

> "I built a 36-question eval from three real D2C policies. The baseline found the right clause for 94% of direct questions but only 27% of reworded ones, and returned wrong passages 38% of the time. I removed the keyword pre-filter, added pgvector and a relevance threshold, and fixed chunking. Reworded went to X%, false evidence to Y%. I kept unsupported claims at 0 on a 100-question adversarial set. Unauthorized and double refunds stayed at 0 across N scenario runs, enforced in CI. Every number is a ratchet in CI, so quality can't silently go backwards."

Fill X, Y and N from real runs only.

### Where to sharpen your thinking
- Separate **retrieval failures** from **generation failures**. Log both, so you know which half to fix.
- Grade with an LLM judge, but check the judge against your own labels on 30 items, and report that agreement.
- Look at **every** handoff and unanswered question in the pilot. They're the best source of new eval questions.
- Track **cost and latency next to quality**. A better score that costs 3× more isn't automatically a win.

---

## 11. CI

**Already there:**
- `gate.yml`: pytest, RAG metrics, tenant isolation, release gate, HTTP session
- `product-integration.yml`: Postgres check, web typecheck/test/build, Playwright
- `release-gate.yml` on `main`

**Add:**

| Check | When | Fails if |
|---|---|---|
| `ruff check`, `ruff format --check` | Every PR | Lint or format errors |
| `pytest` on SQLite and Postgres (pgvector service) | Every PR | Any failure |
| `pytest -m contract` (recorded Shopify and Stripe responses) | Every PR | Any contract break |
| Refund scenarios in mock mode | Every PR touching `workflows/`, `tools/`, `orchestration/` | Any matrix line fails, or unauthorized/double refunds > 0 |
| Knowledge eval (BM25 path) | PRs touching `rag/`, knowledge or evals | Below `thresholds.json` (the ratchet) |
| Answer eval + L2 sandbox scenarios on staging (secrets in GitHub) | Nightly | Unsupported claims > 0, handoff recall < target, any sandbox call failing |
| gitleaks secret scan | Every PR | Any key or token |

**The ratchet:** `thresholds.json` holds the best numbers so far. A PR that improves a number raises it. A PR that lowers one fails.

---

## 12. Watching it work

**Log line per request:** request id, brand, case, route, status and latency (exists). Add these:
- for retrieval: chunk count, top score, abstained or not
- for the model: tokens, latency, errors
- for each tool call: provider, call name, status, latency, idempotency key

| Metric | Tells you |
|---|---|
| `chat_requests_total{tenant,outcome}` | answered, handoff, abstained, limited, error |
| `answer_latency_seconds` | p50, p95 |
| `retrieval_top_score`, `retrieval_latency_seconds` | weak or slow retrieval |
| `tool_calls_total{provider,call,status}`, `tool_call_latency_seconds` | which Shopify, Stripe or OpenAI calls are failing |
| `refunds_total{provider,result}`, `refund_approval_wait_seconds` | refund health |
| `shopify_connections{state}`, `shopify_webhooks_total{topic,result}` | connection health |
| `knowledge_ingest_total{result}`, `auth_events_total{event}` | owner activity |
| `daily_cap_used_ratio{tenant}` | drives the 80% warning |

**Dashboards** (Grafana Cloud free tier, scraping `/metrics`):
- Chat health
- Answer quality
- Integrations (calls by provider and status)
- Refunds
- Owner activity

**Alerts:**
- `/ready` down for 2 minutes
- error rate > 5% for 10 minutes
- p95 answer > 10 s
- **any refund failure**
- **any refund without an approver** (should be impossible; page at once)
- Shopify 401s (a brand got disconnected)

---

## 13. Cleanup list

Checked with `git grep` for what still imports each file.

**Safe to delete now** (nothing imports them):
- `rag/setup_pinecone.py`
- `rag/ingest_zepto_full.py`
- `rag/ingest_test.py`
- `rag/ingest.py`
- `frontend/voice.html`
- `ops/index.html` (replaced by the ops console)
- `widget/index.html` (replaced by `/w/{tenant}`)
- `evaluation/reports/*.json` from July–August 2026 (33 old reports)
- `data/d2c_agent.db` (remove it from git only; the app recreates it; add `data/*.db` to `.gitignore`)

**Delete after a small code change:**
- `rag/retrieval.py` and `rag/reranker.py`: imported by `rag/managed.py` (old Pinecone path) and by four scripts in `evaluation/rag/` and `evaluation/ragas/`. Remove the fallback branch in `managed.py` and those scripts first.
- `rag/bm25_corpus.pkl`: referenced by `controlplane/knowledge.py`, `evaluation/rag/*` and the README
- `voice/` (33 files) and `/app/sandbox/voice`: one route in `console.py` and the `voice` extra in `pyproject.toml`. Venkat wrote it, so ask him.
- `attachments/Zepto Terms of Use.pdf`: used by the "use sample pack" button in `controlplane/knowledge.py`. Swap it for the real D2C policy PDFs first.

**Keep. I was wrong to call these leftovers, now that refunds are in scope:**
- `workflows/`
- `tools/stripe/`
- `orchestration/planner.py`, `execution.py`
- the approvals pages
- `tenants/zepto/policies/*.yaml` (used by the refund policy tests)
- `tenants/otherbrand` (used by the brand-isolation tests)

---

## 14. Risks and decisions

| # | Risk or decision | What to do |
|---|---|---|
| 1 | Ownership of Venkat's folders | Agree in the Daily Sync before Phase 1 |
| 2 | Two frontends | Pick `web/` (recommended) |
| 3 | Most Shopify stores can't be refunded through the brand's Stripe | Refund provider interface; Shopify `refundCreate` first |
| 4 | Shopify protected customer data and App Store review take time | Custom distribution for the pilot; request data access early |
| 5 | Real money | Refunds off by default; owner switch + ops approval; budget; idempotency; alert on any failure |
| 6 | Shopify tokens are keys to a store | Encrypted at rest, never logged, revoked on uninstall |
| 7 | Embeddings in JSON | pgvector in Phase 3 |
| 8 | Model cost and latency | `gpt-4o-mini`, a 600-token cap, a daily cap per brand, cost on the dashboard |
| 9 | Shopper personal data | Mask in logs; privacy webhooks feed the deletion flow |
