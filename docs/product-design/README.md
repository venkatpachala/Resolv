# Resolv product design plan

This is the end-to-end product design for Resolv v1. It covers the three users, the brand direction for the landing page and console, every page with what its buttons do and what happens when something fails, and the order to build it in.

It is a design plan, not a description of what exists today. The [gap table](#9-gap-against-the-current-product) shows what is already built.

- **Scope:** one brand, policy questions (returns, refunds, shipping, cancellation, exchange), local development first.
- **Out of scope for v1:** real refund execution, order-status lookups, many-brand operations.
- **Wireframes:** low fidelity, in [`wireframes/`](wireframes/). The text in them is example content, and none of the numbers are real measurements except on the Quality screen.

---

## 1. Design method

The plan follows the standard product-design process: research, concept, prototype, test, final design, launch, evaluate.

| Step | Applied to Resolv |
|---|---|
| Research | Shopify merchants keep policies as text in *Settings → Policies*, not as PDFs. Order status, returns and refunds make up most support tickets. Shopify now ships its own AI knowledge base. |
| Users and pain points | Three users, each with a goal and a fear ([section 2](#2-users)) |
| Concept | *"Your store's policies, answered correctly, 24/7. You only see what needs you."* |
| Prototype | The wireframes in this document. Figma frames come next, then the build. |
| Test | Every flow has a "done when" check and an error path, verified by the test suite and the knowledge evals |
| Evaluate | Share answered by the bot, handoff rate, unanswered questions, time to first answer |

**The hard rule:** every element has a purpose, and nothing is shown that does not work. A feature that is not wired up is hidden, not drawn as a placeholder.

---

## 2. Users

| User | Goal | Fear | Where they work |
|---|---|---|---|
| **Shopper** (the brand's customer) | A clear answer in seconds | Being fobbed off or told something false | Chat widget on the brand's website |
| **Brand owner** (Shopify merchant) | Stop answering the same emails | The bot promising something wrong | Resolv console |
| **Resolv team** (developers and operators) | Know the system is healthy and the quality is real | Silent failures, data leaking between brands | Ops console, logs, evals |

Support agents invited by the owner later are a role inside the owner account. They use only the Inbox.

### End-to-end flow

![End-to-end flow map](wireframes/00-flow-map.svg)

Every path ends in either an answer with a source or a person. Policies feed every answer. Anything the bot cannot answer reaches the owner's Inbox, and the owner's reply returns to the shopper.

---

## 3. Brand and visual direction

### Landing page

The landing page borrows its *design language* from [invisibletech.ai](https://invisibletech.ai/), not its content, fonts or layout details:

- white background, near-black text `#0F0F0F`, one lime highlight `#DCF58F`, pale blue `#E6F1FF` as the second colour
- very large headings (64 and 48 px) on 18 px body text
- pill-shaped buttons: lime filled, or white with a black outline
- square-edged module cards on a 4 px spacing grid
- a calm, low-energy, professional tone

Their fonts are custom licensed fonts. Resolv uses free alternatives: **Geist** or **Inter Tight** for headings, **Inter** for body text.

### Console

The console borrows the feel of a modern finance dashboard:

- a light grey canvas holding white cards with large rounded corners (16–20 px)
- a left sidebar where the active item is a tinted pill
- pill-shaped primary buttons with an icon
- status chips with a coloured dot
- coloured bands across the top of cards to show state
- one large-number hero card with a soft gradient

| Pattern | Resolv use |
|---|---|
| Large-number hero card | Home: "86% answered by Resolv today" |
| State bands on cards | Conversations: **Needs you** (amber), **Bot handled** (blue), **Resolved** (green) |
| Status chips | Documents: Ingesting, Failed, Live. Conversations: open, resolved. |
| Points or progress card | **Coverage card:** a ring showing policy topics covered, for example 5 of 6 |
| Streak card | **Setup checklist**, shown until all four setup steps are done |

### Design tokens

The landing page and console share one set of colours so they read as one brand.

| Token | Value | Use |
|---|---|---|
| Ink | `#0F0F0F` | Text, secondary buttons |
| Lime | `#DCF58F` | Brand highlight: landing calls to action, active sidebar item, coverage ring |
| Sky | `#2BB6E6` | Primary action buttons in the console |
| Canvas | `#F4F5F7` | Console background |
| Amber, Red, Green, Blue | soft tints | Needs you, Failed, Resolved, Bot handled |

### Motion

Motion is small and always tells the user something:

- hover lifts a card 2 px with a soft shadow, over 150 ms
- pressing a button shrinks it to 98%
- loading shows skeleton placeholders, never a blank screen
- toasts slide in from the bottom right
- the chat shows a typing indicator while the bot answers
- numbers on Home count up on first load
- all motion is turned off when the operating system's "reduce motion" setting is on

### Further reference

AI support inbox designs on Dribbble, such as the Assistio inbox and content-setup screens and the zippix AI-powered inbox, are useful for three patterns: source cards inside the conversation, a suggested-reply chip the owner can edit, and a content setup screen that reads as a checklist rather than a file manager.

---

## 4. Landing page

![Landing page wireframe](wireframes/02-landing.svg)

| Section | Purpose |
|---|---|
| Navigation | Logo, How it works, Product, FAQ, **Log in**, **Start free** |
| Hero | The promise in one line. **Start free** opens sign up. **See it live** opens a working demo widget. |
| How it works | Three steps: connect, review, go live |
| Building blocks | Knowledge, grounded answers, human handoff, Inbox |
| Trust | "It never invents a policy", shown with a real answer and its source |
| FAQ | The three questions merchants ask first |
| Final call to action | Start free |

A logo strip of customers is only added once there are real customers.

---

## 5. Shopper flow: the chat widget

![Shopper widget states](wireframes/01-shopper-widget.svg)

```
Launcher → Greeting → Ask → Answer + source → Follow-up or done
                          ↘ Unsure, not in policy, or "I want a person"
                              → collect email (+ order number) → "A person will reply"
                              → owner replies in Inbox → reply appears in the chat and by email
```

| Element | Purpose | Error or fallback |
|---|---|---|
| Launcher | Opens the chat, in the brand's colour and position | Brand paused: "Support is offline right now" plus the support email. Never a broken chat. |
| Greeting and suggested questions | Shows what the bot can do; one tap gives a first answer | — |
| Message box and Send | Free text. Enter sends, Shift+Enter adds a line, input is trimmed, maximum 1000 characters. | Empty message: Send stays disabled |
| Answer with a source chip | Builds trust. Tapping the chip shows the exact clause. | No supporting clause: "Our policy doesn't cover this", plus **Talk to a person** |
| Talk to a person | A clear way out at any time | Invalid email: inline error, the message is kept |
| Off-topic or unreadable input | Steers back politely | — |
| Network or model failure | Never silent | "Something went wrong. Your message is saved." **Retry**, plus the email fallback. |
| New visit | Old cases do not colour new questions | Same browser and a recent visit continues the thread. Otherwise it starts fresh. |

---

## 6. Brand owner flow

### 6.1 Account

![Sign up, log in and reset](wireframes/03-account.svg)

| Page | Actions | Errors |
|---|---|---|
| Sign up | Brand name, email, password. **Create account** opens setup step 1. | Email already used: "Log in instead?". Weak password: inline rule. Server error: retry, and the form keeps what was typed. |
| Log in | **Log in** goes to Home, or back to the page the owner was on | Wrong details: one generic message that does not reveal which accounts exist. Wait period after repeated failures. |
| Forgot password | **Send reset link** | Always "If an account exists, we sent a link" |

### 6.2 Setup wizard

![Setup wizard](wireframes/04-setup-wizard.svg)

Shown once after sign up, with a progress bar. Progress is saved, so the owner can leave and return.

| Step | Actions | Done when | Errors and rollback |
|---|---|---|---|
| 1. Brand | Name, website, support email, hours, logo, colour, **Continue** | Required fields valid | Logo too large: inline error with the size limit |
| 2. Policies | **Paste text** into labelled boxes, **Import from store**, or **Upload PDF**. The **Coverage check** lists found and missing topics. **Answer missing topic** opens short questions. | Returns or refunds covered, or **Skip for now**, which leaves a warning on Home | Import fails: the reason, and an offer to paste instead. Scanned PDF: "No text found, paste instead". Failed input is never stored as live. |
| 3. Test | Chat preview with questions generated from the owner's own policy. **Looks good**, or **Fix a policy** to return to step 2. | At least one question asked | Model error: shown inline with **Retry** |
| 4. Install | **Copy** the snippet, Shopify steps, **Check installation** | Widget detected, or **I'll do it later** | Not detected: a checklist of common causes |
| Go live | One switch | Live | Can be switched off instantly from Home or Settings |

### 6.3 Home

![Console home](wireframes/05-console-home.svg)

Home answers one question: *what needs me today?*

- **Hero card:** the share of conversations answered by the bot today, with **Open Inbox**
- **Coverage card:** topics covered, the missing topic, the unanswered count, **Fix in Knowledge**
- **Needs you:** the newest conversations waiting for a person, each with **Open**
- **Pause bot:** the instant off switch
- **Empty state:** "No conversations yet. Share your store link to start", with **Check installation**. The setup checklist sits here until all four steps are done. No placeholder numbers.

### 6.4 Inbox

![Console inbox](wireframes/06-console-inbox.svg)

| Area | Actions | Errors |
|---|---|---|
| Filters | Needs you, Bot handled, Resolved | — |
| Conversation list | State band, subject, shopper, time | — |
| Thread | Messages, **why it handed off**, the **sources the bot checked** | — |
| Header | **Take over**, **Hand back to bot**, **Resolve** | Another teammate has it open: "Being handled by …" |
| Composer | Suggested reply chip, free text, **Reply** | Send fails: the draft is kept, with **Retry**. The reply reaches the chat and the shopper's email. |

**Approvals:** real refunds are off in v1, so there is no separate Approvals page. Refund requests appear in the Inbox as *Needs you*. The page returns when refunds actually run.

### 6.5 Knowledge

![Console knowledge](wireframes/07-console-knowledge.svg)

| Area | Actions | Errors and rollback |
|---|---|---|
| Policies | Status chips (Live, Ingesting, Failed), **Edit**, **Replace**, **Delete**, **+ Add policy** (paste, store import or PDF) | A failed upload never replaces the live version. The failure reason is shown on the row. |
| Versions | Every save is a version. **Restore** any earlier one. | — |
| Coverage | Topics found and missing | — |
| Unanswered questions | Questions the bot could not answer, how often they were asked, **Add answer** | — |
| Delete | Asks for confirmation, then shows **Undo** for 10 seconds | — |

### 6.6 Test and Install

![Console test and install](wireframes/08-console-test-install.svg)

- **Test** never reaches real shoppers and is never counted on Home or in the Inbox. **New conversation** clears any earlier case state. Suggested questions come from the owner's own policy.
- **Install** gives the snippet, the Shopify steps and **Check installation**, which reports the exact URL it checked. If the widget is not found it lists the usual causes.

### 6.7 Settings

![Console settings](wireframes/09-console-settings.svg)

| Section | Actions | Guards |
|---|---|---|
| Brand and widget | Display name, greeting, support email and hours, accent colour, position, **live preview**, **Save changes** | Leaving with unsaved changes asks first |
| Connections | **Shopify**: import policy pages. **Email**: alerts when a shopper needs a person. | Disconnect asks first. A sync error shows the reason and **Reconnect**. |
| Account | Email, **Change password**, **Log out**, **Delete brand** | Deleting requires typing the brand name |

The widget settings are deliberately limited to six fields: name, logo, accent colour, greeting, position, and support email and hours. Everything else is fixed so a widget cannot end up looking broken.

Stripe appears under Connections only when real refunds are switched on.

---

## 7. Resolv team flow: Ops console

![Ops console](wireframes/10-ops-console.svg)

Internal only, behind the ops password, never linked from the owner console.

| Page | Purpose | Actions |
|---|---|---|
| Health | Is everything up? | Database, worker, model provider, queue depth, error rate (from `/ready` and `/metrics`) |
| Brands | Support a brand safely | List with status, documents and volume. **Pause** is the kill switch and asks first. |
| Trace | Debug one message | Search by request id, case or brand. Timeline of gateway, supervisor, retrieval, answer and save, with timings. |
| Quality | Is it good? | Latest knowledge eval, retrieval and answer scores, the known-gap tests as a to-do list, trend over time |
| Public status page | Tell users about incidents | Up, degraded or down, with incident notes |

The figures on the Quality wireframe are the real retrieval baseline measured on 22 December 2026 (BM25 only, three brand policies, 36 questions).

**Local development loop:** one command starts the API, worker and web app. A seeded demo brand is available. `pytest` and the knowledge evals run before every pull request.

---

## 8. System-wide rules for errors and rollback

1. **No silent failure.** Every error says what happened and what to do next.
2. **Nothing typed is lost.** Drafts, messages and forms survive errors.
3. **Changes are reversible.** Policies are versioned, deletes can be undone, and Go live has an instant off switch.
4. **Destructive actions ask first.** Delete, disconnect and pause all confirm.
5. **An expired session returns the user to the same page** after logging in again.
6. **When unsure, the bot hands off.** It never guesses a policy.
7. **No fake data.** Empty states are honest, and metrics show only real numbers.

---

## 9. Gap against the current product

| Page | Exists today | Needed for v1 |
|---|---|---|
| Sign up, Log in | Yes | Forgot password; new accounts go into the setup wizard |
| Setup wizard | No | New, built from the Knowledge, Test and Install steps |
| Home | No | New summary page |
| Inbox | Yes | Filters, visible sources, take over and hand back |
| Approvals | Yes | Hidden for v1; refund requests go to the Inbox |
| Knowledge | Yes, PDF upload only | Paste text, store import, coverage check, versions, unanswered questions |
| Sandbox | Yes | Becomes **Test**, with a new-conversation reset |
| Install | Yes | **Check installation** |
| Connections | Yes | Shopify and email only for v1 |
| Settings: brand, widget, account | Partial | Brand profile, widget appearance with live preview, account |
| Ops | Partial | Health, Brands, Trace and Quality pages |
| Landing page | No | New |

---

## 10. Plan of action

**Decision needed first.** The repository has two front ends: the server-rendered console in `gateway/templates/` and the `web/` app. Team rule 9 says not to keep separate front-end copies. The proposal is to use `web/` for the landing page and the owner console, and keep the server-rendered pages only for Ops. This needs agreement from both engineers before phase 1.

| Phase | Work | Owner | Done when |
|---|---|---|---|
| 1. Design system | Tokens, fonts, buttons, chips, cards, sidebar, toasts, skeletons | Shared, agreed first | One page shows every component in every state |
| 2. Knowledge | Paste text, coverage check, versions and restore, unanswered questions | Preetam | Tests pass; pasted text produces an answer with a source |
| 3. Test and widget | Test reset, Enter to send, all widget states, widget settings with live preview | Preetam | Every widget state is reachable and tested |
| 4. Inbox and handoff | Sources in the thread, take over and hand back, email alert | Venkat | A handoff reaches the owner and the reply reaches the shopper |
| 5. Wizard and Home | The four-step setup, Go live, Home cards | Shared (touches sign up and the database) | A new owner reaches Go live in under 10 minutes |
| 6. Landing page | The sections in [section 4](#4-landing-page), with a live demo | Preetam | Start free leads to sign up |
| 7. Ops pages | Health, Trace, Quality | Shared | Any message can be traced by request id |

Every phase ships as small pull requests, one logical change each, with tests and verification evidence. Database changes go through the migration owner, and API contract changes are agreed before they are built.

---

## Updating the wireframes

The wireframes are SVG files produced by [`wireframes/generate.py`](wireframes/generate.py). Edit the script and run it from the repository root:

```
python docs/product-design/wireframes/generate.py docs/product-design/wireframes
```

## Sources

- [GeeksforGeeks: product design process](https://www.geeksforgeeks.org/product-management/product-design-definition-importance-process-tools-and-challenges/)
- [Amazon design case study (Medium)](https://medium.com/design-bootcamp/amazon-a-design-case-study-e507791558bd)
- [Invisible Technologies](https://invisibletech.ai/), for the landing page design language
- [Shopify: adding store policies](https://help.shopify.com/en/manual/checkout-settings/refund-privacy-tos)
- [Shopify: knowledge base for AI agents](https://help.shopify.com/en/manual/online-sales-channels/agentic-storefronts/knowledge-base)
- [Shopify community: the most-repeated customer question](https://community.shopify.com/t/whats-the-one-customer-question-you-answer-over-and-over-and-wish-you-didnt/639443)
- [FitSmallBusiness: share of post-purchase support tickets](https://fitsmallbusiness.com/smb-news/ecommerce-post-purchase-customer-experience/)
- Dribbble: [hellosugui](https://dribbble.com/hellosugui) and [zippix](https://dribbble.com/zippix), for AI support inbox patterns
