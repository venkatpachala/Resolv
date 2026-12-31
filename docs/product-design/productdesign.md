# Resolv product design plan

This is the end-to-end product design for Resolv v1. It covers the three users, the brand direction for the landing page and console, every page with what its buttons do and what happens when something fails, and the order to build it in.

It is a design plan, not a description of what exists today. [Section 8](#8-page-specification-structure-buttons-and-messages) is the build reference: every page's layout, exact button labels and messages. The [gap table](#10-gap-against-the-current-product) shows what is already built.

- **Scope:** one brand, policy questions (returns, refunds, shipping, cancellation, exchange), local development first.
- **Out of scope for v1:** real refund execution, order-status lookups, many-brand operations.
- **Wireframes, two sets:**
  - [`v1/`](v1/): one detailed wireframe per area, with example content. None of the numbers are real measurements except on the Quality screen. These are the pictures in sections 2 to 7.
  - [`v2/`](v2/): one bare structural frame per step, split into a folder for each user and flow, with the clicked button ringed and numbered. See [Step-by-step wireframes](#step-by-step-wireframes-v2).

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

![End-to-end flow map](v1/00-flow-map.png)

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

![Landing page wireframe](v1/02-landing.png)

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

![Shopper widget states](v1/01-shopper-widget.png)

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

![Sign up, log in and reset](v1/03-account.png)

| Page | Actions | Errors |
|---|---|---|
| Sign up | Brand name, email, password. **Create account** opens setup step 1. | Email already used: "Log in instead?". Weak password: inline rule. Server error: retry, and the form keeps what was typed. |
| Log in | **Log in** goes to Home, or back to the page the owner was on | Wrong details: one generic message that does not reveal which accounts exist. Wait period after repeated failures. |
| Forgot password | **Send reset link** | Always "If an account exists, we sent a link" |

### 6.2 Setup wizard

![Setup wizard](v1/04-setup-wizard.png)

Shown once after sign up, with a progress bar. Progress is saved, so the owner can leave and return.

| Step | Actions | Done when | Errors and rollback |
|---|---|---|---|
| 1. Brand | Name, website, support email, hours, logo, colour, **Continue** | Required fields valid | Logo too large: inline error with the size limit |
| 2. Policies | **Paste text** into labelled boxes, **Import from store**, or **Upload PDF**. The **Coverage check** lists found and missing topics. **Answer missing topic** opens short questions. | Returns or refunds covered, or **Skip for now**, which leaves a warning on Home | Import fails: the reason, and an offer to paste instead. Scanned PDF: "No text found, paste instead". Failed input is never stored as live. |
| 3. Test | Chat preview with questions generated from the owner's own policy. **Looks good**, or **Fix a policy** to return to step 2. | At least one question asked | Model error: shown inline with **Retry** |
| 4. Install | **Copy** the snippet, Shopify steps, **Check installation** | Widget detected, or **I'll do it later** | Not detected: a checklist of common causes |
| Go live | One switch | Live | Can be switched off instantly from Home or Settings |

### 6.3 Home

![Console home](v1/05-console-home.png)

Home answers one question: *what needs me today?*

- **Hero card:** the share of conversations answered by the bot today, with **Open Inbox**
- **Coverage card:** topics covered, the missing topic, the unanswered count, **Fix in Knowledge**
- **Needs you:** the newest conversations waiting for a person, each with **Open**
- **Pause bot:** the instant off switch
- **Empty state:** "No conversations yet. Share your store link to start", with **Check installation**. The setup checklist sits here until all four steps are done. No placeholder numbers.

### 6.4 Inbox

![Console inbox](v1/06-console-inbox.png)

| Area | Actions | Errors |
|---|---|---|
| Filters | Needs you, Bot handled, Resolved | — |
| Conversation list | State band, subject, shopper, time | — |
| Thread | Messages, **why it handed off**, the **sources the bot checked** | — |
| Header | **Take over**, **Hand back to bot**, **Resolve** | Another teammate has it open: "Being handled by …" |
| Composer | Suggested reply chip, free text, **Reply** | Send fails: the draft is kept, with **Retry**. The reply reaches the chat and the shopper's email. |

**Approvals:** real refunds are off in v1, so there is no separate Approvals page. Refund requests appear in the Inbox as *Needs you*. The page returns when refunds actually run.

### 6.5 Knowledge

![Console knowledge](v1/07-console-knowledge.png)

| Area | Actions | Errors and rollback |
|---|---|---|
| Policies | Status chips (Live, Ingesting, Failed), **Edit**, **Replace**, **Delete**, **+ Add policy** (paste, store import or PDF) | A failed upload never replaces the live version. The failure reason is shown on the row. |
| Versions | Every save is a version. **Restore** any earlier one. | — |
| Coverage | Topics found and missing | — |
| Unanswered questions | Questions the bot could not answer, how often they were asked, **Add answer** | — |
| Delete | Asks for confirmation, then shows **Undo** for 10 seconds | — |

### 6.6 Test and Install

![Console test and install](v1/08-console-test-install.png)

- **Test** never reaches real shoppers and is never counted on Home or in the Inbox. **New conversation** clears any earlier case state. Suggested questions come from the owner's own policy.
- **Install** gives the snippet, the Shopify steps and **Check installation**, which reports the exact URL it checked. If the widget is not found it lists the usual causes.

### 6.7 Settings

![Console settings](v1/09-console-settings.png)

| Section | Actions | Guards |
|---|---|---|
| Brand and widget | Display name, greeting, support email and hours, accent colour, position, **live preview**, **Save changes** | Leaving with unsaved changes asks first |
| Connections | **Shopify**: import policy pages. **Email**: alerts when a shopper needs a person. | Disconnect asks first. A sync error shows the reason and **Reconnect**. |
| Account | Email, **Change password**, **Log out**, **Delete brand** | Deleting requires typing the brand name |

The widget settings are deliberately limited to six fields: name, logo, accent colour, greeting, position, and support email and hours. Everything else is fixed so a widget cannot end up looking broken.

Stripe appears under Connections only when real refunds are switched on.

---

## 7. Resolv team flow: Ops console

![Ops console](v1/10-ops-console.png)

Internal only, behind the ops username and password, never linked from the owner console. v3 screens and the full workflow list: [v3/resolv-team-workflows.docx](v3/resolv-team-workflows.docx) and [v3/png/screens/3-resolv-team/](v3/png/screens/3-resolv-team/).

| Page | Purpose | Actions |
|---|---|---|
| Health | Is everything up? | Database, worker, model provider, queue depth, error rate (from `/ready` and `/metrics`); failed alert emails and webhooks with **Retry**; stale values greyed, never shown as live |
| Brands | Support a brand safely | List with status, policies and volume; filter by status and **At daily limit**. **Pause** is the kill switch, asks first and needs a reason the owner reads. Read-only brand view with an activity log. |
| Requests | Work that needs a person | Order checks requests (**Approve** or **Decline** with a reason), data deletion (**Delete data**, confirmed by typing the email), support requests (**Mark done**) |
| Trace | Debug one message | Search by request id, case or brand. Timeline of gateway, supervisor, retrieval, answer and save, with timings. |
| Quality | Is it good? | Latest knowledge eval, retrieval and answer scores, the known-gap tests as a to-do list, trend over time |
| Status | Tell users about incidents | **Post incident**, **Post update**, **Resolve**; what is posted appears on the public `/status` page at once |

The figures on the Quality wireframe are the real retrieval baseline measured on 22 December 2026 (BM25 only, three brand policies, 36 questions).

**Local development loop:** one command starts the API, worker and web app. A seeded demo brand is available. `pytest` and the knowledge evals run before every pull request.

---

## 8. Page specification: structure, buttons and messages

This section is the build reference. For every page it lists the route, the layout from top to bottom, every control with its exact label, and the messages the user sees. Labels here match the wireframes; when they differ, this section wins.

### 8.1 Conventions used on every page

**Button labels**

- Start with a verb and say what happens: **Save changes**, not *Submit*; **Delete brand**, not *OK*.
- Sentence case, one to three words where possible.
- The same action has the same label everywhere: **Take over** is never also *Claim* or *Assign to me*.
- While working, the label changes to the present participle with an ellipsis and the button is disabled: **Saving…**, **Sending…**, **Checking…**. This stops double submits.

**Button types**

| Type | Look | Use | Limit |
|---|---|---|---|
| Primary | Filled sky pill (lime on the landing page) | The one action the page exists for | One per view |
| Secondary | White pill, ink outline | Other useful actions | Any number |
| Quiet | Grey filled pill | Filters, tabs, low-emphasis choices | Any number |
| Danger | White pill, red outline and text | Delete, pause, disconnect | Always confirmed |
| Link | Sky text, no pill | Navigation inside text | — |
| Switch | Toggle | States that take effect immediately (Go live, Pause bot) | Shows its current state as text beside it |

**Confirmation dialogs** have a title that is a question, one sentence saying what will happen, a danger button that repeats the verb, and **Cancel**. Example: *"Delete Returns & refunds?"* / *"Shoppers will stop getting answers from this policy. You can undo for 10 seconds."* / **Delete policy** · **Cancel**.

**Toasts** confirm an action in three words or fewer and offer **Undo** when the action can be reversed: *"Policy deleted · Undo"*, *"Changes saved"*, *"Reply sent"*.

**Form errors** sit under the field, in red, and say how to fix the problem: *"Use at least 8 characters"*, not *"Invalid password"*. Typed input is never cleared by an error.

**Loading** shows skeletons in the shape of the content. A spinner is only used inside a button.

**Keyboard**: Enter submits single-field forms and sends chat messages; Shift+Enter adds a line; Esc closes dialogs and drawers.

### 8.2 Console frame (shared by every owner page)

| Region | Contents |
|---|---|
| Sidebar | `resolv` wordmark · **Home** · **Inbox** (amber count of conversations needing a person) · **Knowledge** · **Test** · **Install** · **Settings** · bottom: **Help & docs** link, owner name and email, which opens a menu with **Account settings** and **Log out** |
| Page header | Page title on the left; the page's primary button on the right |
| Banner slot | One banner at a time, under the header: *"Setup isn't finished · Continue setup"* (until step 4 is done), *"Bot is paused · Resume"* (when paused), *"Exchange policy is missing · Add it"* (coverage gap) |

The active sidebar item is the lime pill. The sidebar collapses to icons below 1024 px wide.

### 8.3 Public pages

#### Landing — `/`

| Region | Controls | Action |
|---|---|---|
| Navigation | **How it works**, **Product**, **FAQ** (links) | Scroll to the section |
| | **Log in** (link) | `/login` |
| | **Start free** (primary, lime) | `/signup` |
| Hero | **Start free** (primary, lime) | `/signup` |
| | **See it live** (secondary) | Opens the demo widget on the page, loaded with the sample policy |
| How it works | — | Three cards: Connect, Review, Go live |
| Building blocks | — | Four cards: Knowledge, Grounded answers, Human handoff, Inbox |
| Trust | — | One real question, answer and source chip |
| FAQ | Each question row expands and collapses (**+** / **−**) | Shows the answer |
| Final call to action | **Start free** (primary, lime) | `/signup` |
| Footer | **Privacy**, **Terms**, **Status**, **Contact** (links) | Matching pages |

Demo widget failure: *"The demo is resting. Start free to try it with your own policy."*

#### Sign up — `/signup`

| Field or control | Type | Rules |
|---|---|---|
| Brand name | Text, required | 2–60 characters. Error: *"Enter your brand name"* |
| Work email | Email, required | Error: *"Enter a valid email"*; if taken: *"This email already has an account. Log in instead?"* with **Log in** link |
| Password | Password, required, with **Show** toggle | At least 8 characters. Hint under the field before typing: *"8 or more characters"* |
| **Create account** | Primary, full width | Disabled until all fields are valid. While working: **Creating account…**. Success: setup step 1. |
| *Have an account?* **Log in** | Link | `/login` |

Server failure: *"We couldn't create your account. Try again."* The form keeps its values.

#### Log in — `/login`

| Field or control | Type | Rules |
|---|---|---|
| Email | Email, required | — |
| Password | Password, required, **Show** toggle | — |
| **Log in** | Primary, full width | While working: **Logging in…**. Success: the page the owner was trying to reach, otherwise Home (or setup if unfinished). |
| **Forgot password?** | Link | `/forgot-password` |
| *New to Resolv?* **Start free** | Link | `/signup` |

Wrong details: *"Email or password is incorrect."* After five failures: *"Too many attempts. Try again in 1 minute."* with the button disabled and a countdown.

#### Forgot password — `/forgot-password`

| Control | Rules |
|---|---|
| Email | Required |
| **Send reset link** (primary) | While working: **Sending…**. Always shows: *"If an account exists for this email, we sent a link. It expires in 1 hour."* |
| **Back to log in** (link) | `/login` |

#### Set a new password — `/reset-password?token=…`

| Control | Rules |
|---|---|
| New password, Confirm password | At least 8 characters; must match. Error: *"Passwords don't match"* |
| **Save new password** (primary) | Success: logged in, toast *"Password updated"*, Home |

Expired or used link: *"This link has expired."* with **Send a new link** (primary).

#### Error pages

| Page | Message | Buttons |
|---|---|---|
| Not found (404) | *"We couldn't find that page."* | **Go to Home** (primary) |
| Session expired | *"You've been logged out for security."* | **Log in again** (primary) — returns to the same page |
| Server error (500) | *"Something went wrong on our side. We've been notified."* | **Try again** (primary), **Go to Home** (secondary) |
| Brand unavailable | *"This store's support is offline."* | Shows the brand's support email |

### 8.4 Setup wizard — `/setup/{step}`

Shared structure: a progress bar with four labelled steps (completed steps show a tick and are clickable; future steps are not), the step content, and a footer with **Back** (secondary, hidden on step 1) on the left and the step's primary button on the right. **Save and exit** (link, top right) returns to Home with progress kept.

#### Step 1 · Brand — `/setup/brand`

| Field or control | Type | Rules |
|---|---|---|
| Brand name | Text, required | Pre-filled from sign up |
| Website | URL, required | Error: *"Enter your store address, like mybrand.com"* |
| Support email | Email, required | Used in handoff messages and alerts |
| Support hours | Text, optional | Placeholder *"Mon–Sat, 10:00–19:00"* |
| Logo | Upload, optional | PNG, JPG or SVG, up to 1 MB. Error: *"Use an image under 1 MB"*. **Remove** link once uploaded. |
| Brand colour | Swatches plus a hex field | Default ink |
| **Continue** | Primary | Disabled until required fields are valid. Saves, then step 2. |

#### Step 2 · Policies — `/setup/policies`

| Control | Type | Action and rules |
|---|---|---|
| **Paste text** · **Import from store** · **Upload PDF** | Quiet tabs | Switch the input method. One method at a time. |
| *Paste:* Returns & refunds, Shipping, Cancellation, Exchange, Contact, Other | Labelled text areas | Each optional; at least one of the first two required to continue |
| *Import:* Store address, **Import policies** | URL field, primary | Reads the store's public policy pages. While working: **Importing…**. Shows each page found with a tick, or *"Not found"*. |
| *Upload:* drop zone, **Choose PDF** | Upload, secondary | PDF up to 8 MB and 200 pages |
| Coverage check | Card, updates live | Lists Returns, Refunds, Shipping, Cancellation, Exchange, Contact with ✓ or ! |
| **Answer 1 missing topic** (count changes) | Secondary | Opens short questions for missing topics, for example *"How many days does a customer have to request an exchange?"* |
| **Skip for now** | Link | Continue without full coverage; Home shows the coverage banner |
| **Continue** | Primary | Disabled until returns or refunds are covered. While working: **Saving policies…** |

Errors: import blocked — *"We couldn't read your store's policy pages. Paste them instead."* (switches to Paste); scanned PDF — *"This PDF has no searchable text. Paste the text instead."*; file too large — *"Use a PDF under 8 MB."*

#### Step 3 · Test — `/setup/test`

| Control | Type | Action |
|---|---|---|
| Chat preview | Widget preview | Same behaviour as the live widget, in test mode |
| Suggested questions (three, from the owner's policy) | Secondary pills | Sends the question |
| **Fix a policy** | Secondary | Back to step 2 |
| **Looks good** | Primary | Disabled until one question has been asked. Then step 4. |

#### Step 4 · Install — `/setup/install`

| Control | Type | Action |
|---|---|---|
| Snippet | Code block | `<script src="…/widget.js?tenant=…"></script>` |
| **Copy** | Secondary | Copies the snippet; label changes to **Copied** for 2 seconds |
| **Shopify** · **Other website** | Quiet tabs | Step-by-step instructions for each |
| **Check installation** | Primary | While working: **Checking…**. Result chip: *"Detected on mybrand.com"* (green) or *"Not detected yet"* (amber) with the checklist |
| **I'll do it later** | Link | Finishes setup; Home keeps an *"Install the widget"* banner |
| **Go live** | Switch, shown once setup is complete | Turns the widget on. Confirmation: *"Go live on mybrand.com?"* / *"Shoppers will start getting answers from your policies."* / **Go live** · **Cancel**. Then a success screen with **Open Home** (primary). |

### 8.5 Home — `/app`

| Region | Contents and controls |
|---|---|
| Header | *"Good morning, {brand}"*; status chip **Live** / **Paused** / **Not live**; **Pause bot** (danger switch). Confirmation: *"Pause the bot?"* / *"Shoppers will see your support email instead of answers."* / **Pause bot** · **Cancel**. When paused the control reads **Resume bot** (primary). |
| Hero card | *"Answered by Resolv today"*, the percentage, *"{n} of {m} conversations · {k} need you"*, **Open Inbox** (primary) |
| Coverage card | Ring (topics covered of six), the missing topic, *"{n} unanswered questions"*, **Fix in Knowledge** (secondary) |
| Setup checklist card | Four rows with ticks; **Continue setup** (primary). Shown only until setup is complete. |
| Needs you | Up to three newest cards: band, subject, reason and time, **Open** (secondary). **See all** link to the Inbox filter. |

Empty state (no conversations yet): *"No conversations yet. Share your store link to start."* with **Check installation** (secondary). Metric cards show *"—"* until there is data.

### 8.6 Inbox — `/app/inbox` and `/app/inbox/{id}`

| Region | Controls | Rules |
|---|---|---|
| Filter tabs | **Needs you** (with count) · **Bot handled** · **Resolved** | Quiet tabs; the URL keeps the filter |
| Search | Field, placeholder *"Search by email, order or text"* | Results update as you type |
| Conversation list | Cards: band, subject, shopper email, relative time | Selected card has a sky outline. Unread is bold. |
| Thread header | Subject, shopper email, order number | — |
| | **Take over** (primary) | Stops the bot for this conversation and assigns it to you. Then reads **Hand back to bot** (secondary). |
| | **Resolve** (secondary) | Moves the conversation to Resolved; toast *"Resolved · Undo"* |
| | **Reopen** (secondary) | Shown only on resolved conversations |
| Thread | Shopper and bot messages; *"Why it handed off"* card; *"Sources the bot checked"* chips | Tapping a source chip opens that clause in a side drawer with **Open in Knowledge** |
| Composer | Suggested reply chip — **Use suggestion** inserts it for editing | Shown only when the bot has a suggestion |
| | Text area, placeholder *"Reply to {shopper}…"* | Draft saved automatically |
| | **Reply** (primary) | Disabled when empty. While working: **Sending…**. Success: message appears in the thread, toast *"Reply sent"*. |

Messages: someone else has it open — *"Priya is replying"* and the composer is read-only with **Take over anyway** (secondary, confirmed); send fails — *"Couldn't send. Your reply is saved."* with **Retry**; empty filter — *"Nothing needs you right now."*

### 8.7 Knowledge — `/app/knowledge`

| Region | Controls | Rules |
|---|---|---|
| Header | **Add policy** (primary, plus icon) | Opens the Add policy dialog |
| Tabs | **Policies** · **Coverage {n}/6** · **Unanswered {n}** | Quiet tabs |
| Policies table | Columns: Policy, Source (Pasted, Store import, PDF), Status chip (Live, Ingesting, Failed), Updated, actions | Failed rows show the reason in red under the table |
| Row actions | **Edit** (link) · menu **⋯** with **Replace**, **Version history**, **Delete** | Delete is danger and confirmed |
| Version drawer | One card per version (*"v3 · Live"*, date, who); **Restore** (secondary) on older versions | Confirmation: *"Restore v2?"* / *"v2 becomes the live version. v3 is kept in history."* / **Restore v2** · **Cancel** |
| Coverage tab | Six topics with ✓ or !, each missing topic with **Add answer** (secondary) | — |
| Unanswered tab | Question, times asked, last asked; **Add answer** (primary per row); **Dismiss** (link) | Dismiss hides questions that are out of scope |

**Add policy dialog**

| Control | Rules |
|---|---|
| **Paste text** · **Import from store** · **Upload PDF** | Quiet tabs, same rules as setup step 2 |
| Policy name | Required, for example *"Returns & refunds"* |
| **Add policy** (primary) · **Cancel** | While working: **Adding…**. Success: the row appears as *Ingesting*, then *Live*; toast *"Policy added"*. |

**Edit policy** opens the text in an editor with **Save changes** (primary) and **Cancel**. Saving creates a new version; the previous one stays in history.

**Add answer dialog**

| Control | Rules |
|---|---|
| The shopper's question (read-only) | — |
| Answer | Text area, required |
| Add to policy | Select, default *"Other"* |
| **Save answer** (primary) · **Cancel** | Success: toast *"Answer added"*; the question leaves the Unanswered list |

Delete toast: *"Policy deleted · Undo"* for 10 seconds.

### 8.8 Test — `/app/test`

| Region | Controls | Rules |
|---|---|---|
| Banner | *"Test mode — conversations here are not shown to customers or counted."* | Always visible |
| Header | **New conversation** (secondary) | Clears the test conversation and any case state |
| Chat preview | Same widget as shoppers see | Enter sends, Shift+Enter adds a line |
| Suggested questions | Secondary pills generated from the owner's policies | Sends the question |
| Answer details | Each bot answer shows its source chips; **Show retrieved text** (link) opens the chunks used | Helps the owner fix a policy |

Model failure: *"The test bot didn't respond. Try again."* with **Retry**.

### 8.9 Install — `/app/install`

| Region | Controls |
|---|---|
| Snippet | Code block, **Copy** (secondary; shows **Copied**) |
| Instructions | **Shopify** · **Other website** (quiet tabs) |
| Check | **Check installation** (primary; **Checking…**), result chip, the URL that was checked |
| Preview | The widget launcher as it will appear, using the current brand settings; **Change appearance** (link) goes to Settings |

Not detected: *"We didn't find the widget on mybrand.com."* followed by the checklist — snippet saved, theme published, browser cache cleared.

### 8.10 Settings — `/app/settings/{section}`

Shared structure: a secondary menu with **Brand & widget**, **Connections**, **Account**. Any section with unsaved changes asks before leaving: *"Leave without saving?"* / **Leave** · **Stay**.

#### Brand & widget

| Field or control | Rules |
|---|---|
| Display name, Greeting, Support email, Support hours | Greeting up to 140 characters |
| Logo | Same rules as setup |
| Accent colour | Swatches and hex; warns if contrast with white text is too low |
| Position | **Bottom right** · **Bottom left** (segmented) |
| Live preview | Updates as you type |
| **Save changes** (primary) · **Discard** (link) | Save disabled until something changes. Toast *"Changes saved"*. |

#### Connections

| Card | Controls | States |
|---|---|---|
| Shopify | **Connect** (primary) → store address → **Import policies**; once connected: **Re-import policies** (secondary), **Disconnect** (danger, confirmed) | Chips: *Connected · mybrand.com*, *Sync failed* (with reason and **Reconnect**) |
| Email alerts | Alert address, **Send test email** (secondary), **Turn off alerts** (link) | Chip: *Sending to care@brand.com* |

Stripe is not listed until real refunds are switched on.

#### Account

| Control | Rules |
|---|---|
| Email | Read-only in v1 |
| **Change password** (secondary) | Dialog: current password, new password, **Update password** (primary) |
| **Log out** (quiet) | Ends the session, goes to `/login` |
| Danger zone: **Delete brand** (danger) | Dialog: *"Delete {brand}?"* / *"This permanently removes the brand, its policies and conversations."* / type the brand name / **Delete brand** enabled only when the name matches · **Cancel** |

### 8.11 Shopper widget

| State | Contents and controls |
|---|---|
| Launcher | Round button in the brand colour; tooltip *"Questions? Ask us"* |
| Header | Logo, display name, *"Usually replies instantly"*, **Close** (×) |
| Greeting | The brand's greeting; three suggested questions as pills |
| Composer | Placeholder *"Type your question…"*; **Send** (icon button, disabled when empty); 1000-character limit with a counter after 900 |
| Answer | Text; source chip *"Source · {policy}, §{n}"* opens the clause; *"Was this helpful?"* 👍 👎 |
| Not covered | *"Our policy doesn't cover this, so I won't guess. A person from the team can answer."* with **Talk to a person** (primary) |
| Handoff form | Email (required), Order number (optional), **Send to team** (primary; **Sending…**). Success: *"Thanks — {brand} will reply here and by email, usually within {hours}."* |
| Error | *"Something went wrong on our side. Your message is saved."* with **Retry**, plus *"or email {support email}"* |
| Offline or paused | *"Support is offline right now."* with the support email and hours. No composer. |

### 8.12 Ops console (internal)

| Page | Route | Controls |
|---|---|---|
| Ops log in | `/ops/login` | Ops username, ops password, **Log in** (primary). Separate from owner accounts. Locks for 15 minutes after five wrong tries; session lasts 8 hours; **Log out** in the footer menu. |
| Health | `/ops` | Tiles for database, worker, model provider, queue depth, error rate; **Refresh** (secondary); auto-refresh every 30 seconds |
| Brands | `/ops/brands` | Search; filters All, Live, Paused, Setting up, At daily limit; table with brand, status, policies, conversations (24 h); **Pause** (danger, confirmed, reason required) or **Resume** (secondary, only for brands Resolv paused); **View** opens a read-only drawer with the activity log |
| Requests | `/ops/requests` | Tabs Go live, Deletion, Support, Done; **Approve** (disabled until the checklist is complete), **Decline** with a reason, **Delete data**, **Mark done** with Undo |
| Trace | `/ops/trace` | Field *"Request id, case id or brand"*, **Search** (primary); timeline of steps with timings; **Copy trace** (secondary) |
| Quality | `/ops/quality` | Latest eval cards (real baseline numbers only), release gate Ready or Blocked, known gaps from the xfail tests; **Run evals** is not a button in v1 — evals run from the command line and the page shows the latest saved report and its date |
| Status (ops) | `/ops/status` | **Post incident** (affected parts, Degraded or Down, title, note), **Post update**, **Resolve** |
| Status (public) | `/status` | Component list with Operational, Degraded or Down; incident notes. No controls. |

---

## 9. System-wide rules for errors and rollback

1. **No silent failure.** Every error says what happened and what to do next.
2. **Nothing typed is lost.** Drafts, messages and forms survive errors.
3. **Changes are reversible.** Policies are versioned, deletes can be undone, and Go live has an instant off switch.
4. **Destructive actions ask first.** Delete, disconnect and pause all confirm.
5. **An expired session returns the user to the same page** after logging in again.
6. **When unsure, the bot hands off.** It never guesses a policy.
7. **No fake data.** Empty states are honest, and metrics show only real numbers.

---

## 10. Gap against the current product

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

## 11. Plan of action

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

## Step-by-step wireframes (v2)

The [`v2/`](v2/) folder breaks every flow into one bare frame per step, in the style of a structural wireframe: navy outlines, crossed boxes for images, generic names for regions (Top Navigation, Input, Primary Button, Dialog, Toast) and no real copy. The exact labels are in [section 8](#8-page-specification-structure-buttons-and-messages).

How to read them:

- Each step is its own PNG, named in order (`01-…`, `02-…`).
- The element clicked to reach the next step is ringed in blue and carries the step number.
- A dimmed background with a box on top is a dialog. A dark bar at the bottom right is a toast; its right-hand word is the toast's action, such as Undo.
- Each flow folder also has `_flow.png`, which lays all its steps out in order with arrows. Those overviews are shown below.

```
v2/
  1-shopper/
    1.1-ask-and-answer/        5 steps + _flow.png
    1.2-handoff/               4 steps + _flow.png
    1.3-errors/                2 steps + _flow.png
  2-brand-owner/
    2.1-sign-up/               4 steps + _flow.png
    2.2-log-in-and-reset/      5 steps + _flow.png
    2.3-setup-wizard/          9 steps + _flow.png
    2.4-daily-inbox/           6 steps + _flow.png
    2.5-knowledge/             9 steps + _flow.png
    2.6-test/                  4 steps + _flow.png
    2.7-install/               4 steps + _flow.png
    2.8-settings/              8 steps + _flow.png
    2.9-pause-and-resume/      4 steps + _flow.png
  3-resolv-team/
    3.1-ops/                   7 steps + _flow.png
    3.2-dev-loop/              4 steps + _flow.png
```

### Shopper

#### 1.1 Ask and get an answer

Launcher → greeting → type and send → answer with source → clause opens. [5 step frames](v2/1-shopper/1.1-ask-and-answer/)

![Ask and get an answer flow](v2/1-shopper/1.1-ask-and-answer/_flow.png)

#### 1.2 Hand off to a person

Not in policy → Talk to a person → contact form → sent → team reply. [4 step frames](v2/1-shopper/1.2-handoff/)

![Hand off to a person flow](v2/1-shopper/1.2-handoff/_flow.png)

#### 1.3 Errors and offline

Retry after a failure; offline notice when the brand pauses the bot. [2 step frames](v2/1-shopper/1.3-errors/)

![Errors and offline flow](v2/1-shopper/1.3-errors/_flow.png)

### Brand owner

#### 2.1 Sign up

Landing → sign-up form → inline error → setup opens. [4 step frames](v2/2-brand-owner/2.1-sign-up/)

![Sign up flow](v2/2-brand-owner/2.1-sign-up/_flow.png)

#### 2.2 Log in and reset password

Log in → forgot password → link sent → new password → console. [5 step frames](v2/2-brand-owner/2.2-log-in-and-reset/)

![Log in and reset password flow](v2/2-brand-owner/2.2-log-in-and-reset/_flow.png)

#### 2.3 Setup wizard to go live

Brand → choose input → paste and check → fill the gap → test → install → detected → confirm go live → live. [9 step frames](v2/2-brand-owner/2.3-setup-wizard/)

![Setup wizard to go live flow](v2/2-brand-owner/2.3-setup-wizard/_flow.png)

#### 2.4 Daily work in the Inbox

Home → pick a conversation → take over → reply → resolve → undo available. [6 step frames](v2/2-brand-owner/2.4-daily-inbox/)

![Daily work in the Inbox flow](v2/2-brand-owner/2.4-daily-inbox/_flow.png)

#### 2.5 Manage knowledge

Add policy → processing → version history → restore → unanswered → add answer → delete → undo. [9 step frames](v2/2-brand-owner/2.5-knowledge/)

![Manage knowledge flow](v2/2-brand-owner/2.5-knowledge/_flow.png)

#### 2.6 Test answers

New conversation → suggested question → answer with source → retrieved text. [4 step frames](v2/2-brand-owner/2.6-test/)

![Test answers flow](v2/2-brand-owner/2.6-test/_flow.png)

#### 2.7 Install the widget

Copy snippet → check → not detected checklist → detected. [4 step frames](v2/2-brand-owner/2.7-install/)

![Install the widget flow](v2/2-brand-owner/2.7-install/_flow.png)

#### 2.8 Settings

Save widget → connect store → disconnect → delete brand. [8 step frames](v2/2-brand-owner/2.8-settings/)

![Settings flow](v2/2-brand-owner/2.8-settings/_flow.png)

#### 2.9 Pause and resume the bot

Pause → confirm → paused banner → resume. [4 step frames](v2/2-brand-owner/2.9-pause-and-resume/)

![Pause and resume the bot flow](v2/2-brand-owner/2.9-pause-and-resume/_flow.png)

### Resolv team

#### 3.1 Ops console

Ops log in → health → brands → pause → trace search → timeline → quality. [7 step frames](v2/3-resolv-team/3.1-ops/)

![Ops console flow](v2/3-resolv-team/3.1-ops/_flow.png)

#### 3.2 Development loop

Start services → tests → evals → pull request. [4 step frames](v2/3-resolv-team/3.2-dev-loop/)

![Development loop flow](v2/3-resolv-team/3.2-dev-loop/_flow.png)

---

## Updating the wireframes

Both sets are generated by a script, so change the script and run it again rather than editing the pictures.

| Set | Script | Command, from the repository root |
|---|---|---|
| v1 | [`v1/generate.py`](v1/generate.py) | `python docs/product-design/v1/generate.py docs/product-design/v1` (writes SVG) |
| v2 | [`v2/generate.py`](v2/generate.py) | `python docs/product-design/v2/generate.py docs/product-design/v2 --png` |

The v2 `--png` option renders with Microsoft Edge in headless mode, so it works on Windows. Without `--png` it writes SVG files, which open in any browser. Generate into a folder outside OneDrive and copy the result in: OneDrive syncing Edge's temporary files slows rendering down a lot.

## Sources

- [GeeksforGeeks: product design process](https://www.geeksforgeeks.org/product-management/product-design-definition-importance-process-tools-and-challenges/)
- [Amazon design case study (Medium)](https://medium.com/design-bootcamp/amazon-a-design-case-study-e507791558bd)
- [Invisible Technologies](https://invisibletech.ai/), for the landing page design language
- [Shopify: adding store policies](https://help.shopify.com/en/manual/checkout-settings/refund-privacy-tos)
- [Shopify: knowledge base for AI agents](https://help.shopify.com/en/manual/online-sales-channels/agentic-storefronts/knowledge-base)
- [Shopify community: the most-repeated customer question](https://community.shopify.com/t/whats-the-one-customer-question-you-answer-over-and-over-and-wish-you-didnt/639443)
- [FitSmallBusiness: share of post-purchase support tickets](https://fitsmallbusiness.com/smb-news/ecommerce-post-purchase-customer-experience/)
- Dribbble: [hellosugui](https://dribbble.com/hellosugui) and [zippix](https://dribbble.com/zippix), for AI support inbox patterns
