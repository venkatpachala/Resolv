# API calls checklist

Every call that leaves the product, what it does, how it is protected, and how far it has been tested. Written from the code on 2026-12-24 (Phase 0, Part 6). `tests/evaluation/test_run_scenarios.py` fails if a registered tool is missing from this page, so it cannot quietly go stale.

## How far a call has been tested (the ladder)

| Level | Meaning | Today |
|---|---|---|
| L0 | Unit and scenario tests with stand-in tools, no network | Done for the refund flow (10 scenarios) and the tool wrappers in mock mode |
| L1 | Contract test against a recorded real response | None yet |
| L2 | Sandbox: real call to a test-mode account | None yet. The Stripe test key and the Shopify dev store (`sffsefesff.myshopify.com`, order `#1001`) exist and are ready |
| L3 | End to end on staging with a browser | None yet |
| L4 | Read-only smoke check on production | None yet |

No call has been made through the product's own code to a real Shopify, Stripe or Gmail account. `TOOLS_MODE=mock` is the default, and the only mode the tests and the local setup use.

## Tool calls (the eight registered tools)

All pass through `tools/base/tool.py`, which validates the request, rate-limits, retries, and writes one `tool_success` or `tool_error` log line (provider, tool, latency, attempts, request id). Follow one with `uv run python -m observability.trace`.

| Tool | Provider and real endpoint | Read or write | Timeout, retries, rate | Mock mode (`TOOLS_MODE=mock`) | Safe to repeat? | Level |
|---|---|---|---|---|---|---|
| `shopify_get_order` | Shopify Admin GraphQL `POST /admin/api/<version>/graphql.json`, orders searched by name | Read | 8s, 2 retries, 5/s burst 10 | Any order number returns one delivered, paid, 500.0 INR order | Yes | L0 |
| `shopify_identify_customer` | Shopify (order and contact match) | Read | defaults: 10s, 3 retries | Matches against a built-in order table | Read-only | L0. **Live mode is a stub**: it returns `live_not_configured` |
| `stripe_refund` | Stripe `POST /v1/refunds` | **Write: moves money** | 8s, 2 retries, 5/s burst 10 | Returns a fixed `re_mock` and echoes the idempotency key | Yes: the refund workflow sends the key `<run_id>:execute_refund` | L0 |
| `stripe_get_refund` | Stripe `GET /v1/refunds/<id>` | Read | 10s, 2 retries, 8/s burst 16 | No special case in the tool | Yes | None. The refund workflow does not call it |
| `stripe_get_payment_intent` | Stripe `GET /v1/payment_intents/<id>` | Read | 10s, 2 retries, 8/s burst 16 | No special case in the tool | Yes | None. The refund workflow does not call it |
| `gmail_send_email` | Gmail `POST /gmail/v1/users/me/messages/send` | **Write: sends mail** | 10s, 2 retries, 1/s burst 3 | Sender becomes `mock-sender@local`, no sign-in | **No**: a retry could send twice | Client construction only (`tests/tools/test_mock_clients.py`). The refund flow's notify step looks this tool up but never calls it; it queues the brand webhook instead |
| `gmail_send_escalation` | Gmail (same send call) | **Write: sends mail** | 10s, 2 retries | as above | **No** | Client construction only. Listed to the planner, never exercised |
| `system.health` | None (local check) | Read | 2s, 0 retries, 20/s | n/a | Yes | L0 |

Amounts to Stripe are in the smallest unit: a 2,500 INR refund is sent as `amount=250000`.

## Other outside calls (not tools)

| Service | What it does | Where | Logged how | Level |
|---|---|---|---|---|
| OpenAI chat | The router, planner and answer models, one call each per message | `common/llm.py` (model per role: `SUPERVISOR_MODEL`, `PLANNER_MODEL`, `QA_MODEL`) | One `external_call` line per call with model, time and token counts, never the text | L0 with test doubles; the live path has run locally by hand |
| OpenAI embeddings | Vectors for policy chunks and for each question | `controlplane/knowledge.py` (upload) and `rag/managed.py` (search). Off while `KNOWLEDGE_EMBEDDINGS=none`, which is today's setting | One `external_call` line per call | L0 |
| Ollama (optional) | A local model in place of OpenAI when `LLM_PROVIDER=ollama` | `common/llm.py` | Same `external_call` line, provider `ollama` | None |
| Gmail sign-in | Refreshes the Gmail access token | `tools/gmail/auth.py` (`POST` to `oauth2.googleapis.com/token`) | Not logged separately | None |
| Brand webhook | Tells a brand's own server the decision on a case. Signed with HMAC-SHA256 in `X-D2C-Signature`, redirects refused, delivery recorded in `webhook_deliveries`, queued through the outbox with a dedup key | `controlplane/webhooks.py` | The delivery row | L0 (`tests/platform/test_launch_integration.py`) |
| Alert webhook | Posts an error-rate or slowness alert to `ALERT_WEBHOOK_URL` when set | `observability/alerts.py` | None, failures are swallowed | None |
| Sentry | Error reports, only when `SENTRY_DSN` is set. Bodies, cookies, credentials, emails and keys are stripped | `observability/sentry.py` | Sentry itself, tagged with `request_id` | A real test error reached the project on 2026-12-24 |
| Pinecone | The old hosted search index. Only unmanaged test fixtures still use it | `rag/ingestion.py`, `rag/retrieval.py` | None | None. Not used by the product's own search |

## The refund scenarios

`uv run python -m evaluation.run_scenarios` plays the three money cases and prints every step and check. `--all` plays all ten. It exits 1 on any failure and CI runs it on every pull request (`.github/workflows/gate.yml`).

| Case | What it proves |
|---|---|
| S006 approve | A 2,500 INR refund waits for a person, makes no Stripe call until approved, then makes exactly one, with an idempotency key |
| S010 reject | Rejecting cancels the run and no refund is ever created |
| S009 approve twice | A second click on Approve is refused with HTTP 409 and the refund is not repeated |

These use stand-in tools that count calls, not the real tool wrappers, so they prove the workflow's rules and not the wire format of a Stripe request. That belongs to L1 and L2.

## Known gaps found while writing this

1. **Live Shopify identification does not exist.** `live_identify` in `tools/shopify/identify.py` returns `live_not_configured`. A real brand cannot verify a shopper until it is written.
2. **A Shopify order cannot be refunded through Stripe as the code stands.** The live `stripe_refund` needs a `payment_intent_id` or `charge_id`, and an order paid through Shopify's test gateway has neither. This is why `docs/plans/build-plan.md` plans a refund-provider interface (Shopify `refundCreate`, or Stripe when the brand really uses Stripe).
3. **The Gmail send tools are not safe to retry.** They retry up to twice and have no idempotency key, so a timeout after Gmail accepted the message can send it again.
4. **Mock mode returns the same order for every number**, so nothing in mock mode proves an unknown order is handled.
5. **The Stripe read tools have no mock branch and no caller in the refund flow**, so they are untested.
