# Merged plan: our phases and Venkat's checklist

Decided 2026-12-26. This replaces the phase order in `build-plan.md`. It joins our plan with Venkat's
frontend handoff (69 feature tasks, 15 browser tests).

## Who does what

| Preetam | Venkat |
|---|---|
| All screens and connecting them to the API | API, database, login, security, deployment |
| Policy reader: link to rules to owner confirmation | Knowledge storage and versions |
| Accuracy tests for policies | Bot runtime, speed, real providers |

These are the proposed lines; Venkat has not confirmed them yet. New backend code outside the policy
reader waits until his is pushed, so nothing is built twice.

**Phase numbers here are ours.** Venkat's own Phase 3A, 4 and 5 are always written "Venkat's Phase ...".

## Where we are

✅ built and tested in local-dev · 🟡 partly built · 🟠 only the older version exists, not the new design · ⬜ not started

| Phase | Status | Tasks | ✅ | 🟡 | 🟠 | ⬜ |
|---|---|---|---|---|---|---|
| 0 · Foundation | Built (our own, not in his list) | – | – | – | – | – |
| 1 · Accounts and website | Built | 8 | 8 | 0 | 0 | 0 |
| 2 · Policies | In progress | 9 | 6 | 3 | 0 | 0 |
| 3 · Join the two backends | Blocked: needs Venkat's push | 2 | 0 | 1 | 0 | 1 |
| 4 · Set up, test, go live | Waits for Phase 3 | 7 | 1 | 1 | 4 | 1 |
| 5 · Shopper chat and inbox | Waits for Phase 3 | 18 | 0 | 0 | 14 | 4 |
| 6 · Settings and ops console | Waits for Phase 3 | 12 | 0 | 1 | 5 | 6 |
| 7 · Real stores, orders and email | Waits for Venkat's Phase 5 | 9 | 1 | 0 | 4 | 4 |
| 8 · Launch checks | Last | 4 | 0 | 2 | 0 | 2 |
| **Total** | | **69** | **16** | **8** | **27** | **18** |

✅ means it works on our own backend. **None of the 69 is accepted by Venkat's definition yet**, because
that needs his API and a recorded browser test. 🟠 was matched from existing routes and pages, not tested one by one.

## Phase 0 · Foundation

Local setup in one command, search quality check, error tracking, Supabase project, test suites. See `phase-0-tracker.md`.

## Phase 1 · Accounts and website

**Goal:** A brand owner can sign up, log in, reset a password and come back. The public site is live.

**Status:** Built. **Venkat's batch:** FE-1, X07.

| ID | Task | Status |
|---|---|---|
| M01 | Sign up | ✅ |
| M02 | Log in | ✅ |
| M03 | Forgot password | ✅ |
| M04 | Reset password | ✅ |
| M05 | Session expiry and safe return | ✅ |
| M06 | Log out and change password | ✅ |
| M08 | Google login and bot check (Venkat must approve these to keep them) | ✅ |
| X07 | Landing page | ✅ |

## Phase 2 · Policies

**Goal:** The owner gives a link, PDF or text, checks the rules, confirms, and the bot answers from them.

**Status:** In progress. **Venkat's batch:** FE-2.

| ID | Task | Status |
|---|---|---|
| M10 | Policy setup step | ✅ |
| M23 | Knowledge overview | ✅ |
| M24 | Upload PDF | ✅ |
| M25 | Paste text | ✅ |
| M26 | Edit a policy (missing: warning when two people edit at once) | 🟡 |
| M27 | History and restore | ✅ |
| M28 | Delete and undo | ✅ |
| M29 | Coverage (built) and unanswered questions (not built) | 🟡 |
| M30 | Store import (public link built; connected Shopify not built) | 🟡 |

Still to do here, none of it waiting for Venkat: a repeatable accuracy test on Neeman's and Snitch,
the missed conflicts, the unanswered list, brand voice, and a run on Postgres. Details: `phase-2-tracker.md`.

## Phase 3 · Join the two backends

**Goal:** One login system, one database, one API client. Phases 1 and 2 work on Venkat's API.

**Status:** Blocked: needs Venkat's push. **Venkat's batch:** FE-1.

| ID | Task | Status |
|---|---|---|
| M07 | Browser security: same-origin check built, CSRF token missing | 🟡 |
| X05 | One shared API client and error handling | ⬜ |

In this order:

1. Venkat pushes his Phase 3A branch and contract files. On 2026-12-26 they were on no branch of either repository.
2. Compare his login with ours and keep one. His is the default; anything ours does that his lacks is raised with him.
3. Move accounts and brands to the one that stays. No passwords or sessions are copied by hand.
4. Point policy versions at his document tables, and keep the link reader and rules review on top of them.
5. Rebuild the screens' calls on the shared client, then run tests E01, E05 and E06.

## Phase 4 · Set up, test, go live

**Goal:** A new owner goes from sign-up to a live bot, and only the real store owner can switch it on.

**Status:** Waits for Phase 3. **Venkat's batch:** FE-2.

| ID | Task | Status |
|---|---|---|
| M09 | Brand profile (missing: timezone, tone) | 🟡 |
| M11 | Test conversation step | 🟠 |
| M12 | Install step | 🟠 |
| M13 | Resume setup | ✅ |
| M14 | Go live | 🟠 |
| M31 | Merchant test chat | 🟠 |
| M33 | Installation check, with proof of store ownership | ⬜ |

## Phase 5 · Shopper chat and inbox

**Goal:** A shopper asks, the bot answers or hands over, a person replies, the case is resolved.

**Status:** Waits for Phase 3. **Venkat's batch:** FE-3, FE-5.

| ID | Task | Status |
|---|---|---|
| S01 | Chat widget | 🟠 |
| S02 | New and returning shopper | 🟠 |
| S03 | Message box and history | 🟠 |
| S04 | Bot answers | 🟠 |
| S05 | Offline, busy and retry states | 🟠 |
| S06 | Live streaming (after Venkat's Phase 4) | 🟠 |
| S07 | Handoff to a person | 🟠 |
| S08 | Talking to a person | 🟠 |
| M15 | Dashboard numbers | ⬜ |
| M16 | Inbox list and filters | 🟠 |
| M17 | Conversation page | 🟠 |
| M18 | Take over and hand back | 🟠 |
| M19 | Reply | 🟠 |
| M20 | Resolve and reopen | ⬜ |
| M21 | Where an answer came from | 🟠 |
| M22 | Two people on one conversation | ⬜ |
| X01 | Showing the bot's state honestly | 🟠 |
| X02 | Waiting and slow answers | ⬜ |

## Phase 6 · Settings and ops console

**Goal:** Owners control their bot. The Resolv team can see, pause and approve brands.

**Status:** Waits for Phase 3. **Venkat's batch:** FE-4.

| ID | Task | Status |
|---|---|---|
| M32 | Widget look and preview | ⬜ |
| M34 | Ask for order checks | ⬜ |
| M36 | Stripe settings (built as a key form; Venkat's rules need it changed) | 🟡 |
| M37 | Email alert settings | ⬜ |
| M38 | Pause and resume | 🟠 |
| M39 | API keys | 🟠 |
| M40 | Delete account and team | 🟠 |
| O01 | Ops login | 🟠 |
| O02 | Health overview | 🟠 |
| O03 | Brand list | ⬜ |
| O04 | Ops pause and resume | ⬜ |
| O05 | Order-check approvals | ⬜ |

## Phase 7 · Real stores, orders and email

**Goal:** Verified shoppers track and return real orders, tested on a development store. Money actions stay off.

**Status:** Waits for Venkat's Phase 5. **Venkat's batch:** FE-5.

| ID | Task | Status |
|---|---|---|
| M35 | Shopify connection (built; not proven on a live store) | ✅ |
| S09 | Order verification | 🟠 |
| S10 | Order tracking | 🟠 |
| S11 | Damaged item photos | 🟠 |
| S12 | Return, cancel, refund | 🟠 |
| X03 | Background jobs and notifications | ⬜ |
| O06 | Deletion and support requests | ⬜ |
| O07 | Trace a conversation | ⬜ |
| O09 | Incidents and public status | ⬜ |

## Phase 8 · Launch checks

**Goal:** All 15 browser tests pass on one agreed version, and both of you approve it.

**Status:** Last. **Venkat's batch:** FE-6.

| ID | Task | Status |
|---|---|---|
| X04 | Accessibility and phone layouts | 🟡 |
| X06 | Privacy and safe logging | 🟡 |
| O08 | Bot quality page | ⬜ |
| X08 | Keep the research model separate | ⬜ |

Browser tests by phase: E01, E05, E06 (Phases 3 and 4) · E02, E03, E04, E10, E11 (Phase 5) · E07, E08 (Phase 6) ·
E09, E14 (Phase 7) · E12, E13, E15 (Phase 8). None is recorded as passed yet.

## Rules that stay on

- Money actions (refunds, payments) stay off until both of us approve them.
- A feature that isn't ready is hidden or shown as unavailable, never faked.
- No secrets, tokens or customer details in the browser, logs or commits.
- Work goes to local-dev first, then main-test, then a pull request to Venkat's main.
