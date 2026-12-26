# Phase 2 · Policies go in: tracker

**Goal:** a Shopify brand owner gives us a link, or nothing at all if we already have their website. We
find their policies, turn them into a short list of rules, and they confirm it. Target: under 3 minutes.

**The rule for the whole phase:** Resolv does the reading, the owner does the approving. Nothing reaches
shoppers until the owner confirms it.

Research behind this plan: [phase-2-research.md](phase-2-research.md). Built on `PRITAM.EXE/local-dev`,
new code in `resolv/`, tests in `tests/phase2/`. A part is ticked only when its tests pass.

## 1. The standard: one policy sheet for every brand

Whatever comes in (link, Shopify, paste, PDF) ends up in this same sheet.

**Must have.** Missing ones are asked as short questions.

| Topic | Rules we need |
|---|---|
| Returns | Accepted or not · how many days · counted from delivery or purchase · condition of the item · what can't be returned · who pays return shipping, and any fee |
| Refunds | How it is paid (original method, store credit, bank for cash on delivery) · how many days it takes |
| Damaged or wrong item | How many days to report · photo or video needed · refund or replacement |
| Exchange | Offered or not · how many days |
| Cancellation | Allowed until when |
| Shipping | Time to dispatch · delivery time · where to · cost |
| Contact | Email, phone or WhatsApp · hours |

**Extras.** Kept when found, never required: sale-item rules, warranty, international orders,
subscriptions, gift cards, cash-on-delivery charges, and any FAQ answer.

**Brand voice.** Suggested from the About page: one line on what the brand is, a tone (friendly, formal,
playful), words to use or avoid, and topics that always go to a person.

Every rule carries its **value**, the **exact sentence** it came from, the **source link or file**, and a
**state**: found, missing, conflict, or confirmed. The original text is kept too, because the short rules
can't hold every exception.

## 2. The pipeline

| Step | What happens | Safeguard |
|---|---|---|
| 1 Collect | Try in order: connected Shopify, website from setup, a link, paste, PDF. On a website, read the standard policy pages plus linked return, shipping, cancellation, FAQ and About pages | Only public addresses, a small page limit, time and size limits |
| 2 Clean | Keep the policy text; drop menus and footers | A page with only a title counts as missing; a scanned PDF asks for paste |
| 3 Extract | The model fills the policy sheet | A value is dropped unless its quoted sentence is really in the source. Policy text is treated as data, never as instructions |
| 4 Check | Mark what is missing and where two sources disagree | Conflicts are never settled by the bot |
| 5 Confirm | Owner sees the rules, fixes, answers gaps, confirms | Nothing is live before this |
| 6 Publish | Save a version; the bot answers from it at once | The old version stays live until the new one is ready |
| 7 Keep fresh | "Check for changes" reads the pages again and shows only what changed | Owner confirms again |

**Money is separate.** A confirmed "refund in 7 days" lets the bot explain the rule. It never lets the bot
pay a refund by itself; that needs the owner's own limit in Phase 7.

## 3. What the owner sees

1. **"We found your policies."** Starts by itself with the website from the brand step.
2. **"Are these your rules?"** One card per topic, plain sentences, each with *Edit* and *See where this
   came from*. Conflicts come first: "Your refund page says 7 days, your return page says 10. Which is right?"
3. **"Three quick questions."** Only what is missing, mostly buttons.
4. **"Confirm and use these rules."**

Paste, PDF and "Skip for now" are always available.

## 4. Workflows: same codes, what changes

| Flow | Stays | Changes |
|---|---|---|
| B2 Setup policies | Import, paste, PDF, missing-topic questions | Import comes first and starts itself. **New screens:** review rules, conflict, brand voice |
| D1 Add policy | Dialog, Ingesting, Live, Failed | Accepts any link; ends in the review step |
| D2 Edit | Editor, versions, replace | Can edit a single rule too |
| D3 Restore | History, restore, undo | — |
| D4 Delete | Confirm, 10-second undo | — |
| D5 Coverage gap | Covered or Missing | Judged by the rules in the sheet, so it can say what exactly is missing |
| D6 Unanswered | Answer, dismiss | An answer is added to the sheet as an extra |

"Import from store" was planned for Phase 6. It moves here. Phase 6 keeps installing the chat,
webhooks and uninstall handling.

## 5. Already there, and what is new

| Piece | Today | Phase 2 |
|---|---|---|
| Bot search (`rag/managed.py`) | Searches all live documents of a brand | Reused as is; publishing writes to the tables it reads |
| PDF reading (`controlplane/knowledge.py`) | Works, 8 MB limit | Reading reused; upload and page replaced |
| Splitting text (`rag/chunking.py`) | Splits on numbered clauses, so ordinary web policies become one big block | New split by topic and heading |
| Delete | Erases for good | Hidden first, erased later, so Undo works |
| Brand website | Collected in B1 | Used to start the import |
| Shopify connection | Reads orders and customers | Also asks for `read_legal_policies`; stores already connected must reconnect. Needs API 2026-10 (local default is 2026-07) |
| Refund rule engine (`policy/`) | Reads files in `tenants/` | Untouched until Phase 7, but the sheet uses names it can read later |
| Versions, sheet, sources, review, unanswered log | Nothing | New |

**Venkat's work.** His last pushes (24–25 December) are the `resolv_edge/` model, which decides what a
shopper wants. None of it touches policy intake, and the live app does not call it yet. The base for this
phase is his October code: PDF storage and per-brand search. The topics above line up with his labels
(`return`, `refund`, `cancel`, `damaged_return`, `policy_query`), so the two fit later. Anything he has not
pushed is not visible here.

## 6. Backend

**New tables** (all locked per brand): `resolv_policy_imports` (one run and its progress),
`resolv_policy_sources` (page, file or paste, with the text), `resolv_policies` and
`resolv_policy_versions`, `resolv_policy_rules` (the sheet), `resolv_unanswered`.

**New code:** `resolv/knowledge/` with `sheet.py`, `collect.py`, `clean.py`, `extract.py`, `check.py`,
`publish.py`, `versions.py`, `unanswered.py`; pages in `resolv/web/knowledge_routes.py`.

| Route | Does |
|---|---|
| `POST /app/knowledge/import` | Start from Shopify, a link, paste or PDF |
| `GET /app/knowledge/import/{id}` | Progress |
| `GET` / `POST /app/knowledge/review/{id}` | Show the rules / save fixes and confirm |
| `GET /app/knowledge` | Policies, coverage and unanswered tabs |
| `POST /app/knowledge/{id}/edit`, `/restore`, `/delete`, `/undo` | D2, D3, D4 |
| `POST /app/knowledge/unanswered/{id}/answer`, `/dismiss` | D6 |

## 7. Parts, in build order

**First version, 2026-12-26 (local-dev only).** ✅ built and tested, 🟡 partly, ☐ not started.
Part 3 works on real stores but its accuracy has not been measured against an answer key. Part 8 shows
coverage; the unanswered list is not built. Not yet run on Postgres. The sources and the sheet live as JSON
on `resolv_policy_imports`, so `resolv_policy_sources` and `resolv_policy_rules` were not needed.
Policy pages use `/app/knowledge/policy/{id}`, with `/delete` and `/restore/{version}`.

| ✓ | Part | Flows | Done when |
|---|---|---|---|
| ✅ | 0 · Returns bug | — | A new brand's return question is answered from its policy, not sent to a person (`orchestration/escalation_policy.py:103`) |
| ✅ | 1 · Policy sheet, versions and tables | base | A confirmed version is what the bot answers from; an unconfirmed one never is |
| ✅ | 2 · Paste and PDF into clean text | B2, D1 | Good, empty, scanned, oversized and broken inputs each end correctly |
| 🟡 | 3 · Extract and check | B2 | Accuracy targets below are met |
| ✅ | 4 · Review and confirm screens | B2, D1 | Owner can fix, settle a conflict, answer gaps and confirm |
| ✅ | 5 · Import from a link | B2, D1 | Standard, custom, empty and blocked pages handled; private addresses refused |
| ☐ | 6 · Import from connected Shopify | B2, D1 | Policies and return rules read from the dev store |
| ✅ | 7 · Knowledge page: edit, history, delete | D1–D4 | Restore and Undo change what the bot says |
| 🟡 | 8 · Coverage and unanswered questions | D5, D6 | A question the bot missed shows once with a count; answering it fixes it |
| ☐ | 9 · Brand voice | B2 | The bot's tone follows the confirmed voice, without changing any rule |
| ☐ | 10 · Measure | all | Numbers on `/metrics`: imports by result, time to confirm, edits per sheet, unanswered per day |

## 8. How we know it works

| Check | Target |
|---|---|
| Must-have rules read correctly, against a hand-made answer key (the 3 real PDFs we have, the dev store, and made-up tricky policies) | 95% |
| Rules with no matching sentence in the source | 0 |
| Conflicts and missing topics noticed on the made-up policies | All |
| Time from link to confirmed, on the dev store | Under 3 minutes |
| Things the owner must type | 5 or fewer |
| Search quality ratchet | No worse than today |
| One brand seeing another brand's policy | Never (tested on SQLite and Postgres) |

## 9. Not in Phase 2

Better search for reworded questions (Phase 3), the Test screen (Phase 4), paying refunds from these rules
(Phase 7), Word files, Google Docs, and automatic daily re-checks.
