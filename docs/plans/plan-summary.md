# Build plan summary

A short version of [build-plan.md](build-plan.md): live Shopify, refunds, testing every API call, the phases, and evals.

## 1. Connecting real Shopify stores: yes, it works
Shopify supports exactly this:
- The owner clicks **Connect Shopify**, types their store, and approves the permissions on Shopify's own screen.
- They come back connected. Resolv offers to **import their refund, shipping and privacy policies straight from Shopify**.
- The chat is switched on with one toggle in the Shopify theme editor (a "theme app extension"). No code or token pasting.

To get there you need:
- a Shopify Partner account (free)
- a free development store for testing
- read-orders, read-policies and write-orders permissions
- approval from Shopify to read customer data like order emails
- the three privacy webhooks Shopify requires

For the pilot, use **custom distribution**: an install link for one store, with no Shopify review. Listing on the App Store for any store comes later and takes weeks of review.

**Problem with refunds through Stripe.** Most Shopify stores take payment through Shopify Payments. The brand's own Stripe account can't refund those orders. So refunds for Shopify stores go through Shopify's own refund API, and Stripe covers brands that charge through Stripe directly. The plan builds one refund step that can use either.

The refund flow is already in the code: check identity, fetch the order, check the policy, collect photos, **wait for owner approval**, refund, close the case. It has protection against paying twice and a daily refund budget.

Who uses what:
- Shopper: only the chat widget.
- Brand owner: one account, one brand, **one Shopify store**.
- Resolv ops team: **every brand**.

## 2. Testing every API call
**Five levels**, each passing before the next:

| Level | What it tests |
|---|---|
| L0 | Fake Shopify and Stripe responses |
| L1 | Real responses recorded once and replayed |
| L2 | Live calls to the Shopify dev store (its fake card gateway allows real refunds) and Stripe test mode |
| L3 | Browser test on staging: shopper asks for a refund, owner approves, the refund shows in Shopify |
| L4 | Production checks that only read data and never refund |

**Scenario files** (`evaluation/scenarios/*.yaml`) describe each flow step by step and say which API calls must and must not happen. For example, there must be no refund call before approval, and exactly one after approving twice. The runner prints each call's status, speed and pass or fail.

There's also a **12-case refund matrix**, from happy path, rejection and double approval to a provider being down or another brand trying to approve. And a checklist in `docs/api-calls.md` with a row per external call that turns green as each level passes.

## 3. The phases

**Phase 0 · Foundation**
- **Goal:** one command starts everything, CI passes, a staging server exists, and every request is logged.
- **Evals:** freeze today's numbers as the baseline: 94% direct, 27% reworded, 38% wrong passages.
- **Watch:** health checks, request IDs on every log line.

**Phase 1 · Owner login**
- **Goal:** owners sign up, log in, reset a forgotten password and log out safely.
- **Evals:** security tests for lockout, reset links reused or expired, sneaky redirects, and revealing which emails have accounts.
- **Watch:** counts of logins, lockouts and resets.

**Phase 2 · Knowledge in**
- **Goal:** even messy, incomplete policies go in easily (paste, PDF, later Shopify import), and the owner sees what's missing.
- **Evals:** does the coverage check flag the right missing topics?
- **Watch:** failed uploads, unanswered questions per day.

**Phase 3 · Retrieval you can trust**
- **Goal:** find the right passage even when the shopper uses different words, and return nothing when the policy doesn't cover the question.
- **Evals:** the headline number. Reworded questions 27% → 75%+, wrong passages 38% → 10% or less, tested against simpler bots.
- **Watch:** search speed, search scores, how often it declines.

**Phase 4 · Grounded answers**
- **Goal:** the bot only says what the policy says, and hands off instead of guessing.
- **Evals:** a 100-question set (direct, reworded, unanswerable, trick questions). Targets: 0 made-up claims, 95% correct handoffs.
- **Watch:** answer outcomes, speed, cost per conversation.

**Phase 5 · Shopper widget**
- **Goal:** on a test store, a shopper can ask, hand off, send a photo and verify an order, and every error screen can be reproduced on purpose.
- **Evals:** browser tests, scenario files.
- **Watch:** handoff rate, verification success rate, widget errors.

**Phase 6 · Connect Shopify (live)**
- **Goal:** a store connects, imports its policies and goes live in a few clicks.
- **Evals:** recorded and live tests for every Shopify call. Time from sign-up to live under 15 minutes.
- **Watch:** connection failures by reason, webhook deliveries, disconnected stores.

**Phase 7 · Refunds end to end**
- **Goal:** each approved refund is paid exactly once, through the right provider, with a full record.
- **Evals:** the 12-case matrix. Unauthorized refunds = 0, double refunds = 0, correct amount = 100%.
- **Watch:** refund results, how long approvals wait, an instant alert on any failure or any refund with no approver.

**Phase 8 · Home and alerts**
- **Goal:** the owner knows what's happening without opening every chat.
- **Evals:** Home numbers match a hand count on test data.
- **Watch:** alert emails sent and failed.

**Phase 9 · Pilot**
- **Goal:** one real brand runs for two weeks with 0 made-up answers and 0 wrong refunds.
- **Evals:** each week, grade 20 real conversations by hand and add every miss to the test set.
- **Watch:** everything above, live.

## 4. Evals: when, where, and how to prove it's better
- **When they run:**
  - every PR: search eval, recorded API tests, refund scenarios
  - nightly: full answer eval plus live test-store runs
  - before each release: the release gate
  - in production: every answer logs its search score, outcome, speed and cost, plus weekly hand grading
- **Where they're shown:**
  - Ops › Quality page: trend and failing questions
  - Owner Home: real usage numbers only
  - Eval reports in the repo, with a chart in the README
  - "How we measure" on the landing page
- **Proving it's better:** run the same questions through four systems:
  - a keyword FAQ bot
  - "paste the whole policy into GPT"
  - basic vector search
  - Resolv

  Compare right-passage rate, made-up claims, correct handoffs, speed and cost per 1,000 questions. Use only numbers from real runs.
- **Sharpen the thinking:**
  - Keep search failures separate from answer failures, so you know which half to fix.
  - Check the AI grader against hand grading on 30 answers.
  - Treat every handoff in the pilot as a new test question.
  - Always show cost and speed next to quality.

## 5. Cleanup list
```
# SAFE TO DELETE NOW (nothing imports them)
rag/setup_pinecone.py
rag/ingest_zepto_full.py
rag/ingest_test.py
rag/ingest.py
frontend/voice.html
ops/index.html
widget/index.html
evaluation/reports/*.json   (33 old reports, Jul–Aug 2026)
data/d2c_agent.db           (remove from git only + add data/*.db to .gitignore)

# DELETE AFTER A SMALL CODE CHANGE
rag/retrieval.py + rag/reranker.py   (rag/managed.py and 4 eval scripts import them)
rag/bm25_corpus.pkl                  (referenced in controlplane/knowledge.py, eval scripts, README)
voice/ + /app/sandbox/voice route    (Venkat's code: ask him first)
attachments/Zepto Terms of Use.pdf   (the "use sample pack" button loads it: swap in real policy PDFs first)

# KEEP (refunds need these)
workflows/  tools/stripe/  orchestration/planner.py  orchestration/execution.py
approvals pages  tenants/zepto/policies/*.yaml  tenants/otherbrand/
```
