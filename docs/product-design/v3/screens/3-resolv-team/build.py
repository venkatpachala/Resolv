"""Builds every Resolv team (ops console) screen, workflows O1 to O7 from resolv-team-workflows.docx.

Run: python docs/product-design/v3/screens/3-resolv-team/build.py [--png [O1 O2 ...]]
Writes one HTML page per screen into <workflow>/ folders, plus one board per group (O1.html … O7.html).
Shared pieces (dialog, drawer, toast, field) come from the brand owner build; every visible part is a component.
"""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V3 = HERE.parents[1]
sys.path.insert(0, str(V3 / "components"))
sys.path.insert(0, str(V3))
from _icons import sprite, ic, MARK_USE  # noqa: E402

_spec = importlib.util.spec_from_file_location("owner", V3 / "screens" / "2-brand-owner" / "build.py")
owner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(owner)
dialog, drawer, toast, field, pw, head = owner.dialog, owner.drawer, owner.toast, owner.field, owner.pw, owner.head

CSS = owner.CSS[:-1] + ["components/public.css", "screens/owner.css", "screens/ops.css"]
B = "Juniper &amp; Co."

# ---------------------------------------------------------------- frame
NAV = [("activity", "Health"), ("store", "Brands"), ("inbox", "Requests"), ("search", "Trace"), ("check", "Quality"), ("globe", "Status")]


def side(active, req=4, menu=False):
    links = "".join(f'<a href="#" class="{"is-active" if n == active else ""}">{ic(i)}<span>{n}</span>'
                    + (f'<span class=count>{req}</span>' if n == "Requests" and req else "") + "</a>" for i, n in NAV)
    m = (f'<div class="menu pop" style="left:16px;bottom:84px;width:230px"><div class="menu-item">{ic("user")}Signed in as <b style="margin-left:4px">ops</b></div>'
         f'<div class="menu-item">{ic("logout")}Log out</div></div>') if menu else ""
    return (f'<aside class="side is-ops"><a class="brand" href="#">{MARK_USE}<b>resolv</b><span class="tag">Ops</span></a><nav class="nav">{links}</nav>'
            f'<div class="side-foot"><div class="me"><span class="avatar ops-av">R</span><div><b>Resolv team</b><span>Session ends 18:40</span></div></div></div></aside>{m}')


def ops(active, main, over="", req=4, menu=False):
    return f'<div class="console">{side(active, req, menu)}<main class="main">{main}</main></div>{over}'


# ---------------------------------------------------------------- O1 access
def ops_login(err="", locked=False, loading=False, note="", off=False):
    fe = f'<div class="form-error">{err}</div>' if err else ""
    nt = f'<div class="result is-ok">{ic("check")}<div>{note}</div></div>' if note else ""
    if off:
        body = (f'<div class="result is-no">{ic("alert")}<div><b>Ops sign-in isn\'t set up on this server.</b><br>Set OPS_USER and OPS_PASSWORD, then restart the API.</div></div>')
    else:
        btn = ('<button class="btn btn-accent btn-block" disabled>Try again in 14:32</button>' if locked else
               f'<button class="btn btn-accent btn-block{" is-loading" if loading else ""}">{"Logging in…" if loading else "Log in"}</button>')
        body = (f'{fe}<div class="form">{field("Ops username", "ops")}'
                f'{field("Ops password", ctl=pw("" if err else "xxxxxxxxxxxx"))}{btn}</div>')
    return (f'<div class="auth is-ops-bg"><div class="auth-card is-ops"><span class="brand">{MARK_USE}<b>resolv</b></span><h1>Ops log in</h1>'
            f'<p class="lede">For the Resolv team only. Separate from brand accounts.</p>{nt}{body}</div></div>')


# ---------------------------------------------------------------- O2 health
TILES = {
    "ok": [("Database", "ok", "OK", "12", " ms"), ("Worker", "ok", "OK", "3", " running"), ("Model provider", "ok", "OK", "1.9", " s p95"),
           ("Queue depth", "ok", "OK", "7", " jobs"), ("Error rate", "ok", "OK", "0.4", "% · 15 min")],
    "slow": [("Database", "ok", "OK", "12", " ms"), ("Worker", "ok", "OK", "3", " running"), ("Model provider", "warn", "Slow", "4.8", " s p95"),
             ("Queue depth", "ok", "OK", "41", " jobs"), ("Error rate", "ok", "OK", "1.1", "% · 15 min")],
    "down": [("Database", "ok", "OK", "14", " ms"), ("Worker", "down", "Down", "0", " running"), ("Model provider", "warn", "Slow", "4.8", " s p95"),
             ("Queue depth", "down", "High", "612", " jobs"), ("Error rate", "down", "High", "6.2", "% · 15 min")],
}


def tiles(kind="ok", stale=False):
    out = ""
    for name, st, label, v, unit in TILES[kind]:
        cls = {"ok": "", "warn": " is-degraded", "down": " is-down"}[st]
        out += f'<div class="htile{cls}"><div class="top">{name} <span class="state {st}">{label}</span></div><div class="v">{v}<small>{unit}</small></div></div>'
    return f'<div class="tiles{" is-stale" if stale else ""}">{out}</div>'


FAILED = [("Email alert", "care@juniperandco.com", "SMTP timed out after 5 tries", "10:31"),
          ("Webhook", "hooks.fernleaf.studio/resolv", "HTTP 500 from the brand's server", "09:58")]


def failed_list(rows=FAILED, retried=False):
    if not rows:
        return (f'<div class="list"><div class="list-head"><b class="lh">Failed deliveries</b></div>'
                f'<div class="empty" style="padding:var(--space-6)"><span class="art">{ic("check")}</span><h3>Nothing failed</h3><p>Every alert email and webhook was delivered.</p></div></div>')
    trs = "".join(
        f'<tr><td><b class="strong">{k}</b></td><td>{to}</td><td>{why}</td><td class="num">{t}</td>'
        f'<td style="text-align:right">' + ('<span class="badge badge-working">Retrying</span>' if retried and i == 0 else '<button class="btn btn-outline btn-sm">Retry</button>') + '</td></tr>'
        for i, (k, to, why, t) in enumerate(rows))
    return (f'<div class="list"><div class="list-head"><b class="lh">Failed deliveries</b><span class="row-time">Stopped retrying · {len(rows)}</span></div>'
            f'<table class="table"><thead><tr><th>Kind</th><th>To</th><th>Last error</th><th style="text-align:right">Time</th><th></th></tr></thead><tbody>{trs}</tbody></table></div>')


def health(kind="ok", stale=False, rows=FAILED, retried=False, over="", menu=False):
    note = (f'<span class="refresh-note">{ic("alert")}Couldn\'t refresh · showing 10:42:18 <button class="btn btn-link">Try again</button></span>' if stale
            else f'<span class="refresh-note">{ic("refresh")}Refreshes every 30 seconds · updated 10:42:18</span>')
    acts = f'<button class="btn btn-outline">{ic("refresh")} Refresh</button>'
    alert = ""
    if kind != "ok":
        what = "Model provider is slow" if kind == "slow" else "Worker is down and the queue is backing up"
        alert = (f'<div class="banner is-paused">{ic("alert")}<span class="text"><b>{what}.</b> No incident is posted yet, so the public page still says Operational.</span>'
                 f'<button class="btn btn-accent btn-sm">Post incident</button></div>')
    main = (f'<div class="page-head"><div class="t"><span class="eyebrow">Right now</span><h1>Health</h1>{note}</div><div class="btn-row">{acts}</div></div>'
            f'{alert}{tiles(kind, stale)}{failed_list(rows, retried)}')
    return ops("Health", main, over, menu=menu)


# ---------------------------------------------------------------- O3 brands
BRANDS = [("Juniper &amp; Co.", "juniperandco.com", "live", "Live", "", 4, "43", "43 / 2,000"),
          ("Fernleaf Studio", "fernleaf.studio", "paused", "Paused", "by owner", 2, "0", "0 / 2,000"),
          ("Harbor Goods", "harborgoods.co", "off", "Setting up", "Step 2 of 4", 0, "0", "0 / 2,000"),
          ("Oakline Supply", "oakline.com", "live", "Live", "At daily limit", 6, "2,000", "2,000 / 2,000"),
          ("Marlow Tea", "marlowtea.com", "live", "Live", "", 3, "118", "118 / 2,000")]


def brand_rows(rows, paused_by_us=None):
    out = ""
    for name, dom, st, label, sub, docs, conv, _ in rows:
        if paused_by_us == name:
            st, label, sub = "paused", "Paused", "by Resolv"
        chip = f'<span class="status-chip is-{st}">{label}</span>'
        s = f'<small class="sub">{sub}</small>' if sub else ""
        if st == "paused" and sub == "by owner":
            act = '<button class="btn btn-ghost btn-sm">View</button>'
        elif st == "paused":
            act = '<button class="btn btn-ghost btn-sm">View</button> <button class="btn btn-outline btn-sm">Resume</button>'
        elif st == "live":
            act = '<button class="btn btn-ghost btn-sm">View</button> <button class="btn btn-danger btn-sm">Pause</button>'
        else:
            act = '<button class="btn btn-ghost btn-sm">View</button>'
        out += (f'<tr><td><b class="strong">{name}</b><small class="sub">{dom}</small></td><td><div class="cell-stack">{chip}{s}</div></td>'
                f'<td class="num">{docs}</td><td class="num">{conv}</td><td style="text-align:right;white-space:nowrap">{act}</td></tr>')
    return out


FILTERS = ["All", "Live", "Paused", "Setting up", "At daily limit"]


def brands(rows=BRANDS, search="", flt="All", over="", paused_by_us=None, empty=False):
    chips = "".join(f'<button class="chip{" is-strong" if f == flt else ""}">{f}</button>' for f in FILTERS)
    srch = f'<div class="search" style="width:320px">{ic("search")}<input class="control" placeholder="Search by brand or domain" value="{search}"></div>'
    if empty:
        body = (f'<div class="empty" style="padding:var(--space-8)"><span class="art">{ic("search")}</span><h3>No brands match "{search}".</h3>'
                f'<p>Check the spelling, or search by the store domain.</p><button class="btn btn-outline">Clear search</button></div>')
    else:
        body = (f'<table class="table"><thead><tr><th>Brand</th><th>Status</th><th style="text-align:right">Policies</th><th style="text-align:right">Conversations · 24 h</th><th></th></tr></thead>'
                f'<tbody>{brand_rows(rows, paused_by_us)}</tbody></table>'
                f'<div class="pager"><span class="row-time">1–{len(rows)} of {len(rows) if flt != "All" or search else 128}</span><div class="btn-row"><button class="btn btn-outline btn-sm" disabled>Previous</button>'
                f'<button class="btn btn-outline btn-sm"{" disabled" if flt != "All" or search else ""}>Next</button></div></div>')
    main = (f'{head("Support", "Brands", "Read-only views. Pausing asks for a reason the owner will read.")}'
            f'<div class="list"><div class="list-head">{srch}<div class="chips">{chips}</div></div>{body}</div>')
    return ops("Brands", main, over)


def kv(rows):
    return '<dl class="kv">' + "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in rows) + "</dl>"


ACTIVITY = [("23 Dec 10:12", "Owner", "Edited Returns and refunds (v3)"), ("22 Dec 16:40", "Owner", "Widget detected on juniperandco.com"),
            ("22 Dec 15:02", "Resolv · ops", "Approved order checks"), ("21 Dec 11:20", "Owner", "Created the brand")]


def brand_drawer(paused=False):
    st = ('<span class="status-chip is-paused">Paused</span> <small class="sub">by Resolv · Wrong answers</small>' if paused else '<span class="status-chip is-live">Live</span>')
    acts = "".join(f'<li><time>{t}</time><span><b>{who}</b> · {what}</span></li>' for t, who, what in ACTIVITY)
    if paused:
        acts = '<li><time>23 Dec 10:44</time><span><b>Resolv · ops</b> · Paused: Wrong answers. "Shipping times quoted from an old policy."</span></li>' + acts
    body = (f'<div class="stack-4">{st}'
            + kv([("Owner", "maya@juniperandco.com"), ("Setup", "4 of 4 steps"), ("Policies", "4 live · coverage 5 of 6"), ("Widget", "Detected · 22 Dec"),
                  ("Shopify", "Connected"), ("Email sending", "Set up"), ("Order checks", "On · approved 22 Dec"), ("Today", "43 of 2,000 conversations")])
            + f'<span class="label-mono">Activity</span><ol class="activity">{acts}</ol></div>')
    foot = (f'<a class="btn btn-outline" href="#">{ic("search")} Trace latest</a>'
            + ('<button class="btn btn-outline">Resume</button>' if paused else '<button class="btn btn-danger">Pause</button>'))
    return drawer(B, body, foot)


REASONS = ["Wrong answers", "Abuse or spam", "Owner asked", "Other"]


def pause_dialog(reason="", note=""):
    radios = "".join(f'<label class="radio-row"><input type="radio" name="r"{" checked" if r == reason else ""}><span>{r}</span></label>' for r in REASONS)
    extra = (f'<div class="field"><label class="field-label">Reason</label><div class="radios">{radios}</div></div>'
             + field("Note for the owner", ctl=f'<textarea class="control" rows="2" placeholder="What you saw and what they should fix">{note}</textarea>'))
    dis = "" if reason else " disabled"
    return dialog(f"Pause {B}?", "Shoppers will see the brand's support email instead of answers. The owner is emailed with your reason.",
                  f'<button class="btn btn-ghost">Cancel</button><button class="btn btn-danger"{dis}>Pause brand</button>', extra)


# ---------------------------------------------------------------- O4 requests
GOLIVE = [("Juniper &amp; Co.", "Order checks", "2h", True), ("Marlow Tea", "Order checks", "Yesterday", False)]
DELETES = [("s***@example.com", "Juniper &amp; Co.", "Please delete my chat history and photos.", "Today")]
SUPPORT = [("t***@oakline.com", "Oakline Supply", "Chat says busy since 2pm, shoppers can't get answers.", "1h")]


def rtabs(active, counts=(2, 1, 1)):
    t = "".join(f'<button class="tab{" is-active" if n == active else ""}">{n}' + (f' <span class="count">{c}</span>' if c and n != "Done" else "") + '</button>' for n, c in zip(["Go live", "Deletion", "Support", "Done"], list(counts) + [12]))
    return f'<div class="tabs" style="width:fit-content">{t}</div>'


CHECK_OK = [("Test passed", True, "22 Dec"), ("Widget detected", True, "juniperandco.com"), ("Shopify connected", True, "juniperandco.myshopify.com"), ("Email sending set up", True, "care@juniperandco.com")]
CHECK_MISS = [("Test passed", True, "21 Dec"), ("Widget detected", True, "marlowtea.com"), ("Shopify connected", True, "marlowtea.myshopify.com"),
              ("Email sending set up", False, "Not set up. The owner adds a sending address in Settings › Connections.")]


def checklist(items):
    return '<ul class="checklist">' + "".join(
        f'<li class="{"is-ok" if ok else "is-miss"}"><span class="mk">{ic("check") if ok else "!"}</span><span><b>{n}</b><small>{d}</small></span></li>' for n, ok, d in items) + "</ul>"


def golive_detail(sel=0):
    name = GOLIVE[sel][0]
    items = CHECK_OK if sel == 0 else CHECK_MISS
    ok = all(i[1] for i in items)
    return (f'<div class="card req-detail"><div class="card-title">{name} · order checks<span class="row-time">Requested {GOLIVE[sel][2] + " ago" if GOLIVE[sel][2][-1] == "h" else GOLIVE[sel][2].lower()} by the owner</span></div>'
            f'<p class="muted">Lets shoppers verify an order with an emailed code and see its status in chat.</p>{checklist(items)}'
            f'<div class="btn-row" style="justify-content:flex-end"><button class="btn btn-outline">Decline</button>'
            f'<button class="btn btn-primary"{"" if ok else " disabled"}>Approve</button></div></div>')


def req_list(rows, kind, sel=0):
    out = ""
    for i, r in enumerate(rows):
        if kind == "golive":
            title, sub, t = r[0], r[1], r[2]
        else:
            title, sub, t = r[1], r[0], r[3]
        out += (f'<div class="row{" is-selected" if i == sel else ""}"><div class="row-main"><b>{title}</b><span class="row-sub">{sub}</span></div>'
                f'<span class="row-time">{t}</span></div>')
    return f'<div class="list req-list">{out}</div>'


def requests(tab, detail, lst, over="", req=4, counts=(2, 1, 1)):
    main = f'{head("Needs a person", "Requests", "Work the backend saved for the team: going live, data deletion and support.")}{rtabs(tab, counts)}<div class="req-wrap">{lst}{detail}</div>'
    return ops("Requests", main, over, req)


def delete_detail(done=False):
    r = DELETES[0]
    state = (f'<div class="result is-ok">{ic("check")}<div><b>Data deleted</b> · 23 Dec 11:02 by ops. 3 conversations, 1 photo and 1 order check removed.</div></div>' if done else
             f'<div class="btn-row" style="justify-content:flex-end"><button class="btn btn-danger">Delete data</button></div>')
    return (f'<div class="card req-detail"><div class="card-title">Deletion request<span class="row-time">Received {r[3]} from /privacy</span></div>'
            + kv([("Email", r[0]), ("Brand", r[1]), ("Note", f'"{r[2]}"')]) + state + '</div>')


def support_detail():
    r = SUPPORT[0]
    return (f'<div class="card req-detail"><div class="card-title">Support request<span class="row-time">Received {r[3]} ago from /support</span></div>'
            + kv([("Email", r[0]), ("Brand", f'{r[1]} <span class="status-chip is-live" style="margin-left:6px">At daily limit</span>'), ("Note", f'"{r[2]}"')])
            + '<p class="muted">Reply by email, then mark it done. This doesn\'t change the brand.</p>'
            + f'<div class="btn-row" style="justify-content:flex-end"><a class="btn btn-outline" href="#">{ic("store")} View brand</a><button class="btn btn-primary">Mark done</button></div></div>')


def type_confirm(typed=""):
    ok = typed == "s***@example.com"
    return dialog("Delete data for s***@example.com?", "Conversations, photos and order checks for this email are removed for good. This can't be undone.",
                  f'<button class="btn btn-ghost">Cancel</button><button class="btn btn-danger"{"" if ok else " disabled"}>Delete data</button>',
                  field("Type the email to confirm", typed, ph="s***@example.com"))


def decline_dialog():
    return dialog("Decline order checks for Marlow Tea?", "The owner is emailed with your reason and can ask again once it's fixed.",
                  '<button class="btn btn-ghost">Cancel</button><button class="btn btn-danger">Decline request</button>',
                  field("Reason the owner will read", ctl='<textarea class="control" rows="2">Set up a sending address in Settings › Connections so shoppers can get their code.</textarea>'))


# ---------------------------------------------------------------- O5 trace
STEPS_OK = [("+0 ms", "ok", "Message received", "Juniper &amp; Co. · case c_2219 · s***@example.com", "", "4 ms"),
            ("+4 ms", "ok", "Searched policies", "8 passages checked · 0 matched engraving", 18, "212 ms"),
            ("+216 ms", "ok", "Model answer", "Decided: not covered, hand off", 72, "1,940 ms"),
            ("+2,156 ms", "fail", "Email alert", "SMTP timed out · retried at +5,000 ms", "", "5,000 ms"),
            ("+7,160 ms", "ok", "Handed to Inbox", "Waiting for the team", "", "12 ms")]


def timeline(steps=STEPS_OK):
    out = ""
    for t, st, what, sub, bar, ms in steps:
        b = f'<span class="bar"><i style="width:{bar}%"></i></span>' if bar else ""
        out += f'<li class="is-{st}"><time>{t}</time><span class="dot"></span><span class="what">{what}<small>{sub}</small>{b}</span><span class="ms">{ms}</span></li>'
    return f'<ol class="timeline">{out}</ol>'


def trace(value="", body="", over=""):
    bar = (f'<div class="trace-bar"><div class="search" style="flex:1">{ic("search")}<input class="control" placeholder="Request id, case id or brand" value="{value}"></div>'
           f'<button class="btn btn-primary">Search</button></div>')
    main = f'{head("Debug", "Trace", "Follow one message through every step, with timings.")}{bar}{body}'
    return ops("Trace", main, over)


def trace_result():
    return (f'<div class="card" style="gap:var(--space-5)"><div class="card-title">req_7f3a91c2 · 23 Dec 10:41:07<span class="btn-row">'
            f'<span class="badge badge-needs">Handed off</span><button class="btn btn-outline btn-sm">{ic("copy")} Copy trace</button></span></div>'
            f'<div class="quote"><span class="label-mono">Shopper asked</span>"Can you engrave a name on the planter?"</div>{timeline()}</div>')


TRACE_EMPTY = (f'<div class="list"><div class="empty" style="padding:var(--space-8)"><span class="art">{ic("search")}</span><h3>Paste an id to start</h3>'
               f'<p>Request ids are in the API logs and on every bot reply in the brand\'s Inbox. Traces are kept for 30 days.</p></div></div>')
TRACE_NONE = (f'<div class="list"><div class="empty" style="padding:var(--space-8)"><span class="art">{ic("alert")}</span><h3>No request matches "req_7f3a".</h3>'
              f'<p>Check the id is complete. Traces older than 30 days are deleted.</p></div></div>')
CASES = [("c_2219", "Can you engrave a name on the planter?", "Handed off", "10:41"), ("c_2216", "Where is my order #1042?", "Bot handled", "10:12"),
         ("c_2214", "Can I return a chipped mug?", "Bot handled", "09:55")]
TRACE_PICK = ('<div class="list"><div class="list-head"><b class="lh">Latest cases for Juniper &amp; Co.</b><span class="row-time">20 shown</span></div>'
              '<table class="table"><thead><tr><th>Case</th><th>First message</th><th>Outcome</th><th style="text-align:right">Time</th><th></th></tr></thead><tbody>'
              + "".join(f'<tr><td class="mono">{c}</td><td>{m}</td><td><span class="badge {"badge-needs" if o == "Handed off" else "badge-bot"}">{o}</span></td><td class="num">{t}</td>'
                        f'<td style="text-align:right"><button class="btn btn-ghost btn-sm">Open trace</button></td></tr>' for c, m, o, t in CASES) + '</tbody></table></div>')


# ---------------------------------------------------------------- O6 quality
EVALS = [("Direct questions · top 4", "94%", 94, "Policy found for questions asked as written"),
         ("Paraphrases · top 4", "27%", 27, "Policy found when the shopper words it differently"),
         ("False evidence", "38%", 38, "Unanswerable questions that still pulled a passage"),
         ("Known gaps", "13", 0, "Tests marked xfail in tests/rag, to fix")]
GAPS = [("Paraphrases miss: no stemming or synonyms (hit@4 = 0.27)", "tests/rag/test_live_retrieval.py::test_paraphrased_questions_find_the_right_clause"),
        ("Stray chunks returned when the policy is silent (38%)", "tests/rag/test_live_retrieval.py::test_unanswerable_questions_do_not_return_evidence"),
        ("A short rule such as \"2. No returns.\" is dropped", "tests/rag/test_chunking.py::test_short_policy_rule_is_not_dropped"),
        ("A list item loses the section it belongs to", "tests/rag/test_chunking.py::test_list_item_keeps_its_section_heading")]


def quality(gate="blocked", none=False):
    if none:
        main = (f'{head("Evals", "Quality")}<div class="list"><div class="empty" style="padding:var(--space-8)"><span class="art">{ic("flask")}</span>'
                f'<h3>No eval report yet</h3><p>Run the knowledge evals from the command line. The latest saved report shows here.</p>'
                f'<div class="code" style="text-align:left"><pre>python -m evaluation.run_evals</pre></div></div></div>')
        return ops("Quality", main)
    cards = "".join(f'<div class="eval"><span class="label-mono">{n}</span><span class="v">{v}</span>'
                    + (f'<span class="meter"><i style="width:{w}%"></i></span>' if w else '<span class="meter is-empty"></span>') + f'<small>{d}</small></div>' for n, v, w, d in EVALS)
    gate_html = (f'<div class="banner is-paused">{ic("alert")}<span class="text"><b>Release gate: Blocked.</b> tests/api failed in the last run. Unauthorized refund creates: 0. Run python -m evaluation.release_gate after the fix.</span></div>'
                 if gate == "blocked" else f'<div class="banner is-gap">{ic("check")}<span class="text"><b>Release gate: Ready.</b> pytest suites passed and unauthorized refund creates are 0.</span></div>')
    gaps = "".join(f'<tr><td>{g}</td><td class="mono">{t}</td></tr>' for g, t in GAPS)
    main = (f'<div class="page-head"><div class="t"><span class="eyebrow">Evals</span><h1>Quality</h1><span class="refresh-note">{ic("clock")}Saved 22 Dec, 18:04 · BM25 only · 3 brand policies · 36 questions · run from the command line</span></div></div>'
            f'{gate_html}<div class="evals is-4">{cards}</div>'
            f'<div class="list"><div class="list-head"><b class="lh">Known gaps</b><span class="row-time">4 of 13 · xfail in tests/rag</span></div><table class="table"><thead><tr><th>Gap</th><th>Test</th></tr></thead><tbody>{gaps}</tbody></table></div>')
    return ops("Quality", main)


# ---------------------------------------------------------------- O7 status
PARTS = [("Shopper chat", "ok", "Operational"), ("Answers", "ok", "Operational"), ("Brand console", "ok", "Operational"), ("Email alerts", "ok", "Operational")]
PARTS_INC = [("Shopper chat", "ok", "Operational"), ("Answers", "warn", "Degraded"), ("Brand console", "ok", "Operational"), ("Email alerts", "ok", "Operational")]
INC1 = ("23 Dec · 10:50", "Answers are slower than usual.", "Our model provider is responding slowly. Answers still arrive, in up to 10 seconds. Next update by 11:30.")
INC2 = ("23 Dec · 11:25", "Update", "Speeds are recovering. Most answers arrive in under 3 seconds.")
INC3 = ("23 Dec · 11:58", "Resolved", "Answers are back to normal speed. Nothing was lost.")


def parts(rows):
    return '<div class="status-list">' + "".join(f'<div>{n}<span class="state {s}">{l}</span></div>' for n, s, l in rows) + "</div>"


def incidents(items):
    return "".join(f'<div class="incident"><time>{t}</time><b>{b}</b>{x}</div>' for t, b, x in items)


def status_page(rows=PARTS, items=(), live=False, over=""):
    act = ('<button class="btn btn-outline">Post update</button><button class="btn btn-primary">Resolve</button>' if live
           else '<button class="btn btn-primary">Post incident</button>')
    inc = (f'<span class="label-mono">Open incident</span>{incidents(items)}' if items and live else
           (f'<span class="label-mono">Past 7 days</span>{incidents(items)}' if items else
            f'<div class="list"><div class="empty" style="padding:var(--space-6)"><span class="art">{ic("check")}</span><h3>No incidents</h3><p>The public page says everything is operational.</p></div></div>'))
    main = (f'{head("Public page", "Status", "What you post here appears on /status at once.", act)}'
            f'<div class="status-grid"><div class="stack-4">{parts(rows)}</div><div class="stack-4">{inc}</div></div>')
    return ops("Status", main, over)


def post_dialog(filled=True):
    opts = "".join(f'<label class="radio-row"><input type="checkbox"{" checked" if n == "Answers" and filled else ""}><span>{n}</span></label>' for n, _, _ in PARTS)
    extra = (f'<div class="field"><label class="field-label">Affected</label><div class="radios two">{opts}</div></div>'
             f'<div class="field"><label class="field-label">State</label>{owner.seg("Degraded", ("Degraded", "Down"))}</div>'
             + field("Title", INC1[1] if filled else "", ph="Short and plain, e.g. Answers are slower than usual.")
             + field("What people should know", ctl=f'<textarea class="control" rows="3">{INC1[2] if filled else ""}</textarea>'))
    return dialog("Post incident", "", f'<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary"{"" if filled else " disabled"}>Post</button>', extra, wide=True)


def public_status(rows=PARTS, items=()):
    inc = incidents(items) if items else '<p class="muted">No incidents in the past 7 days.</p>'
    overall = "Some answers are slower than usual" if any(s != "ok" for _, s, _ in rows) else "All systems operational"
    return (f'<div class="public-status"><header class="lnav"><a class="brand" href="#">{MARK_USE}<b>resolv</b></a><span class="row-time">status</span></header>'
            f'<div class="ps-body"><span class="eyebrow">Status</span><h1>{overall}</h1>{parts(rows)}<span class="label-mono">Incidents</span>{inc}</div></div>')


# ---------------------------------------------------------------- screens
GROUPS = {"O1": "O1 · Get in and out", "O2": "O2 · Watch health", "O3": "O3 · Support a brand", "O4": "O4 · Requests",
          "O5": "O5 · Trace one message", "O6": "O6 · Judge quality", "O7": "O7 · Incidents and status"}
OK_ROWS = BRANDS
S = [
    ("O1", "O1.1-log-in", "01-log-in", "Ops log in: username and password", ops_login()),
    ("O1", "O1.1-log-in", "02-logging-in", "Logging in…", ops_login(loading=True)),
    ("O1", "O1.1-log-in", "03-wrong", "Wrong username or password", ops_login(err="That username and password don't match.")),
    ("O1", "O1.1-log-in", "04-locked", "Locked after five tries", ops_login(err="Too many tries. Ops sign-in is locked for 15 minutes.", locked=True)),
    ("O1", "O1.1-log-in", "05-not-configured", "Ops sign-in not set up on the server", ops_login(off=True)),
    ("O1", "O1.1-log-in", "06-health", "Lands on Health", health()),
    ("O1", "O1.2-session-expired", "01-expired", "Session ended, log in again", ops_login(note="Your session ended after 8 hours. Log in to go back to Trace.")),
    ("O1", "O1.2-session-expired", "02-back", "Back on the page that was open", trace("req_7f3a91c2", trace_result())),
    ("O1", "O1.3-log-out", "01-menu", "Resolv team menu", health(menu=True)),
    ("O1", "O1.3-log-out", "02-logged-out", "Logged out", ops_login(note="You're logged out.")),

    ("O2", "O2.1-check-health", "01-all-ok", "All OK, two failed deliveries", health()),
    ("O2", "O2.1-check-health", "02-retrying", "Retry a failed delivery", health(retried=True, over=toast("Retrying"))),
    ("O2", "O2.1-check-health", "03-nothing-failed", "Nothing failed", health(rows=[])),
    ("O2", "O2.1-check-health", "04-slow", "Model provider slow: post an incident", health("slow")),
    ("O2", "O2.1-check-health", "05-down", "Worker down, queue backing up", health("down")),
    ("O2", "O2.1-check-health", "06-stale", "Couldn't refresh, last values greyed", health(stale=True)),

    ("O3", "O3.1-find-and-view", "01-brands", "All brands", brands()),
    ("O3", "O3.1-find-and-view", "02-filter-limit", "Filter: at daily limit", brands([BRANDS[3]], flt="At daily limit")),
    ("O3", "O3.1-find-and-view", "03-no-match", "Search with no match", brands(search="harb0r", empty=True)),
    ("O3", "O3.1-find-and-view", "04-view", "Read-only brand view with activity", brands(over=brand_drawer())),
    ("O3", "O3.2-pause", "01-confirm", "Pause? reason not chosen yet", brands(over=pause_dialog())),
    ("O3", "O3.2-pause", "02-reason", "Reason and note filled", brands(over=pause_dialog("Wrong answers", "Shipping times are quoted from an old policy. Update Shipping, then ask us to resume."))),
    ("O3", "O3.2-pause", "03-paused", "Paused by Resolv", brands(paused_by_us=B, over=toast("Juniper &amp; Co. paused · owner emailed"))),
    ("O3", "O3.2-pause", "04-view-paused", "Paused brand, reason in activity", brands(paused_by_us=B, over=brand_drawer(True))),
    ("O3", "O3.3-resume", "01-confirm", "Resume? confirmation", brands(paused_by_us=B, over=dialog(f"Resume {B}?", "The bot starts answering shoppers again. The owner is emailed.",
     '<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary">Resume brand</button>'))),
    ("O3", "O3.3-resume", "02-resumed", "Answering again", brands(over=toast("Juniper &amp; Co. is answering again"))),

    ("O4", "O4.1-go-live", "01-ready", "Go-live request, checklist complete", requests("Go live", golive_detail(0), req_list(GOLIVE, "golive", 0))),
    ("O4", "O4.1-go-live", "02-approve", "Turn on order checks? confirmation", requests("Go live", golive_detail(0), req_list(GOLIVE, "golive", 0),
     over=dialog(f"Turn on order checks for {B}?", "Shoppers can verify an order by email code and see its status. The owner is emailed.",
                 '<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary">Approve</button>'))),
    ("O4", "O4.1-go-live", "03-approved", "Approved, moved to Done", requests("Go live", golive_detail(1), req_list(GOLIVE[1:], "golive", 0),
     over=toast("Order checks on for Juniper &amp; Co."), req=3, counts=(1, 1, 1))),
    ("O4", "O4.1-go-live", "04-missing", "Missing item: Approve disabled", requests("Go live", golive_detail(1), req_list(GOLIVE, "golive", 1))),
    ("O4", "O4.1-go-live", "05-decline", "Decline with a reason", requests("Go live", golive_detail(1), req_list(GOLIVE, "golive", 1), over=decline_dialog())),
    ("O4", "O4.2-deletion", "01-request", "Deletion request", requests("Deletion", delete_detail(), req_list(DELETES, "del"))),
    ("O4", "O4.2-deletion", "02-type", "Type the email to confirm", requests("Deletion", delete_detail(), req_list(DELETES, "del"), over=type_confirm("s***@exam"))),
    ("O4", "O4.2-deletion", "03-matched", "Matched, Delete data enabled", requests("Deletion", delete_detail(), req_list(DELETES, "del"), over=type_confirm("s***@example.com"))),
    ("O4", "O4.2-deletion", "04-deleted", "Deleted, with a record", requests("Deletion", delete_detail(True), req_list(DELETES, "del"), over=toast("Data deleted"), req=3, counts=(2, 0, 1))),
    ("O4", "O4.3-support", "01-request", "Support request", requests("Support", support_detail(), req_list(SUPPORT, "sup"))),
    ("O4", "O4.3-support", "02-done", "Marked done, with Undo", requests("Support", support_detail(), req_list(SUPPORT, "sup"), over=toast("Marked done", "Undo"), req=3, counts=(2, 1, 0))),

    ("O5", "O5.1-trace", "01-empty", "Trace: paste an id", trace("", TRACE_EMPTY)),
    ("O5", "O5.1-trace", "02-timeline", "Timeline with a failed step", trace("req_7f3a91c2", trace_result())),
    ("O5", "O5.1-trace", "03-copied", "Trace copied", trace("req_7f3a91c2", trace_result(), over=toast("Trace copied"))),
    ("O5", "O5.1-trace", "04-by-brand", "Search by brand: pick a case", trace("Juniper &amp; Co.", TRACE_PICK)),
    ("O5", "O5.1-trace", "05-not-found", "No request matches", trace("req_7f3a", TRACE_NONE)),

    ("O6", "O6.1-quality", "01-blocked", "Latest report, gate blocked", quality()),
    ("O6", "O6.1-quality", "02-ready", "Gate ready", quality("ready")),
    ("O6", "O6.1-quality", "03-no-report", "No report saved yet", quality(none=True)),

    ("O7", "O7.1-incident", "01-status", "Status: all operational", status_page()),
    ("O7", "O7.1-incident", "02-post-empty", "Post incident: empty", status_page(over=post_dialog(False))),
    ("O7", "O7.1-incident", "03-post-filled", "Post incident: filled", status_page(over=post_dialog())),
    ("O7", "O7.1-incident", "04-live", "Incident open", status_page(PARTS_INC, [INC1], True, over=toast("Incident posted"))),
    ("O7", "O7.1-incident", "05-public", "Public /status page during it", public_status(PARTS_INC, [INC1])),
    ("O7", "O7.1-incident", "06-update", "Update posted", status_page(PARTS_INC, [INC2, INC1], True, over=toast("Update posted"))),
    ("O7", "O7.1-incident", "07-resolved", "Resolved, back to operational", status_page(PARTS, [INC3, INC2, INC1], over=toast("Incident resolved"))),
]


def page(title, html):
    css = "\n".join(f'<link rel="stylesheet" href="../../../{c}">' for c in CSS)
    return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>Resolv · {title}</title>\n{css}\n</head>\n<body>\n'
            f'{sprite()}\n<div class="stage-1440">\n{html}\n</div>\n</body>\n</html>\n')


def sid(folder, stem):
    return f"{folder.split('-')[0]}.{stem}"


def board(group):
    rows, cur, cells = [], None, []
    for g, folder, stem, title, html in S:
        if g != group:
            continue
        if folder != cur:
            if cells:
                rows.append((cur, cells))
            cur, cells = folder, []
        cells.append(f'<figure class="cell"><a class="crop" href="{folder}/{stem}.html" style="background-image:url(../../png/screens/3-resolv-team/{sid(folder, stem)}.png)"></a>'
                     f'<figcaption><span class="label-mono">{sid(folder, stem)}</span>{title}</figcaption></figure>')
    rows.append((cur, cells))
    secs = "".join(f'<section class="flow"><h2>{f.split("-", 1)[0]} · {f.split("-", 1)[1].replace("-", " ").capitalize()}</h2><div class="cells">{"".join(c)}</div></section>' for f, c in rows)
    style = owner.board("A").split("<style>", 1)[1].split("</style>", 1)[0]
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>Resolv · Resolv team · {GROUPS[group]}</title>'
            f'<link rel="stylesheet" href="../../foundations/tokens.css"><link rel="stylesheet" href="../../components/base.css"><style>{style}</style></head><body>'
            f'<main class="board"><header><span class="eyebrow">v3 · Resolv team</span><h1>{GROUPS[group]}</h1>'
            f'<p>Each row is one workflow from resolv-team-workflows.docx, left to right. Click a screen to open the full page.</p></header>{secs}</main></body></html>\n')


def main():
    for g, folder, stem, title, html in S:
        (HERE / folder).mkdir(exist_ok=True)
        (HERE / folder / f"{stem}.html").write_text(page(f"{sid(folder, stem)} {title}", html), encoding="utf-8")
    for g in GROUPS:
        (HERE / f"{g}.html").write_text(board(g), encoding="utf-8")
    print(f"wrote {len(S)} screens + {len(GROUPS)} boards")
    if "--png" in sys.argv:
        from render import render
        out = V3 / "png" / "screens" / "3-resolv-team"
        only = [a for a in sys.argv[2:] if not a.startswith("--")]
        for g, folder, stem, title, html in S:
            if only and g not in only:
                continue
            if not render(HERE / folder / f"{stem}.html", out / f"{sid(folder, stem)}.png", 1440, 900):
                print("FAIL", sid(folder, stem))
        for g in GROUPS:
            if only and g not in only:
                continue
            fl = {s[1] for s in S if s[0] == g}
            h = 260 + len(fl) * 90 + sum(-(-sum(1 for s in S if s[1] == f) // 4) for f in fl) * 340
            render(HERE / f"{g}.html", out / f"board-{g}.png", 1960, max(h, 900))
            print("board", g, sum(1 for s in S if s[0] == g), "screens")


if __name__ == "__main__":
    main()
