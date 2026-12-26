"""Builds every brand owner screen, workflows A to G from brand-owner-workflows.docx.

Run: python docs/product-design/v3/screens/2-brand-owner/build.py [--png]
Writes one HTML page per screen into <workflow>/ folders, plus one board per group (A.html … G.html).
With --png it renders each page to png/screens/2-brand-owner/<id>.<nn>-<name>.png and each board.
Every visible part comes from components/; screens/owner.css only sizes the 1440 x 900 frame.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V3 = HERE.parents[1]
sys.path.insert(0, str(V3 / "components"))
sys.path.insert(0, str(V3))
from _icons import sprite, ic, MARK_USE  # noqa: E402

B = "Juniper &amp; Co."
SITE = "juniperandco.com"
CSS = ["foundations/tokens.css", "components/base.css", "components/actions.css", "components/inputs.css",
       "components/chat.css", "components/cards.css", "components/feedback.css", "components/layout.css",
       "components/setup.css", "components/workspace.css", "screens/owner.css"]

# ---------------------------------------------------------------- frames
NAV = [("home", "Home"), ("inbox", "Inbox"), ("book", "Knowledge"), ("flask", "Test"), ("code", "Install"), ("gear", "Settings")]


def side(active, bot="Live", count=3):
    links = "".join(
        f'<a href="#" class="{"is-active" if name == active else ""}">{ic(i)}<span>{name}</span>'
        + (f'<span class=count>{count}</span>' if name == "Inbox" and count else "") + "</a>" for i, name in NAV)
    bcls = "bot" if bot == "Live" else "bot is-paused"
    return (f'<aside class="side"><a class="brand" href="#">{MARK_USE}<b>resolv</b></a>'
            f'<div class="store"><span class="avatar">J</span><span>{B}</span><span class="{bcls}">{bot}</span></div>'
            f'<nav class="nav">{links}</nav><div class="side-foot"><a class="help" href="#">{ic("help")}<span>Help &amp; docs</span></a>'
            f'<div class="me"><span class="avatar">MR</span><div><b>Maya Reyes</b><span>maya@{SITE}</span></div></div></div></aside>')


def head(eyebrow, title, sub="", actions=""):
    p = f"<p>{sub}</p>" if sub else ""
    return (f'<div class="page-head"><div class="t"><span class="eyebrow">{eyebrow}</span><h1>{title}</h1>{p}</div>'
            f'<div class="btn-row">{actions}</div></div>')


def console(active, main, bot="Live", count=3, over=""):
    return f'<div class="console">{side(active, bot, count)}<main class="main">{main}</main></div>{over}'


def auth(card):
    return f'<div class="auth">{card}</div>'


def dialog(title, text, actions, extra="", wide=False):
    p = f"<p>{text}</p>" if text else ""
    return (f'<div class="scrim"><div class="dialog{" is-wide" if wide else ""}"><h3>{title}</h3>{p}{extra}'
            f'<div class="actions">{actions}</div></div></div>')


def drawer(title, body, foot=""):
    f = f'<div class="drawer-foot">{foot}</div>' if foot else ""
    return (f'<div class="scrim is-side"><div class="drawer"><div class="drawer-head"><h3>{title}</h3>'
            f'<button class="btn btn-ghost btn-icon btn-sm" aria-label="Close">{ic("x")}</button></div>'
            f'<div class="drawer-body">{body}</div>{f}</div></div>')


def toast(text, act="", timer=False, error=False):
    a = f'<button class="act">{act}</button>' if act else ""
    t = '<span class="timer"></span>' if timer else ""
    return f'<div class="toast-stack"><div class="toast{" is-error" if error else ""}">{ic("alert" if error else "check")}{text}{t}{a}</div></div>'


def banner(kind):
    return {
        "paused": f'<div class="banner is-paused">{ic("pause")}<span class="text"><b>The bot is paused.</b> Shoppers see your support email, and every conversation goes to your Inbox.</span><button class="btn btn-accent btn-sm">Resume</button></div>',
        "setup": f'<div class="banner is-setup">{ic("spark")}<span class="text"><b>Setup isn\'t finished.</b> Two steps left before shoppers can use the chat.</span><button class="btn btn-primary btn-sm">Continue setup</button></div>',
        "install": f'<div class="banner is-setup">{ic("code")}<span class="text"><b>Install the widget.</b> Setup is done, but the chat isn\'t on your store yet.</span><button class="btn btn-primary btn-sm">Check installation</button></div>',
        "gap": f'<div class="banner is-gap">{ic("alert")}<span class="text"><b>Exchange policy is missing.</b> Shoppers asking about exchanges are sent to you.</span><button class="btn btn-outline btn-sm">Add it</button></div>',
        "resolv-paused": f'<div class="banner is-paused">{ic("pause")}<span class="text"><b>Resolv paused the bot: wrong answers.</b> "Shipping times are quoted from an old policy. Update Shipping, then reply to our email." Shoppers see your support email.</span><a class="btn btn-accent btn-sm" href="#">Contact Resolv</a></div>',
        "limit80": f'<div class="banner is-gap">{ic("activity")}<span class="text"><b>80% of today\'s chats used.</b> You\'ve used 1,600 of 2,000. At the limit, shoppers see "Chat is busy" until midnight UTC.</span></div>',
        "limit": f'<div class="banner is-paused">{ic("alert")}<span class="text"><b>Daily chat limit reached.</b> Shoppers see "Chat is busy" until midnight UTC. New questions go to your support email.</span><a class="btn btn-accent btn-sm" href="#">Contact Resolv</a></div>',
        "test": f'<div class="banner is-test">{ic("flask")}<span class="text">Test mode. Conversations here aren\'t shown to customers or counted.</span></div>',
    }[kind]


def field(label, value="", ph="", msg="", error=False, opt=False, typ="text", ctl=None):
    o = ' <span class="opt">Optional</span>' if opt else ""
    m = f'<span class="field-msg">{msg}</span>' if msg else ""
    c = ctl or f'<input class="control" type="{typ}" value="{value}" placeholder="{ph}">'
    return f'<div class="field{" is-error" if error else ""}"><label class="field-label">{label}{o}</label>{c}{m}</div>'


def pw(value="", show=True):
    return f'<div class="pw"><input class="control" type="password" value="{value}"><button class="show">{"Show" if show else "Hide"}</button></div>'


BRAND_MARK = f'<span class="brand">{MARK_USE}<b>resolv</b></span>'

# ---------------------------------------------------------------- A · getting in
def signup(err="", email=f"maya@{SITE}", pwv="stoneware", btn="Create account", loading=False, rule_ok=True, pw_err=False, form_err=""):
    fe = f'<div class="form-error">{form_err}</div>' if form_err else ""
    rule = (f'<div class="rules-list"><span class="ok">{ic("check")}8 or more characters</span></div>' if rule_ok else "")
    pwf = field("Password", ctl=pw(pwv), msg="Use at least 8 characters" if pw_err else "", error=pw_err)
    if rule and not pw_err:
        pwf = pwf.replace("</div></div>", f"</div>{rule}</div>", 1)
    return auth(f'<div class="auth-card">{BRAND_MARK}<h1>Start free</h1><p class="lede">Set up answers from your own policies in about ten minutes.</p>{fe}'
                f'<div class="form">{field("Brand name", B)}'
                f'{field("Work email", email, msg=err, error=bool(err))}{pwf}'
                f'<button class="btn btn-primary btn-block{" is-loading" if loading else ""}">{btn}</button></div>'
                f'<p class="alt">Have an account? <a class="btn-link" href="#">Log in</a></p></div>')


def login(err="", locked=False, loading=False, note=""):
    fe = f'<div class="form-error">{err}</div>' if err else ""
    nt = f'<div class="result is-ok">{ic("check")}<div>{note}</div></div>' if note else ""
    btn = ('<button class="btn btn-primary btn-block" disabled>Log in · 0:42</button>' if locked
           else f'<button class="btn btn-primary btn-block{" is-loading" if loading else ""}">{"Logging in…" if loading else "Log in"}</button>')
    return auth(f'<div class="auth-card">{BRAND_MARK}<h1>Welcome back</h1>{nt}{fe}<div class="form">'
                f'{field("Email", "maya@" + SITE)}'
                f'<div class="field"><label class="field-label">Password <a class="btn-link" href="#" style="font-weight:400">Forgot password?</a></label>{pw("stonewar")}</div>'
                f'{btn}</div><p class="alt">New to Resolv? <a class="btn-link" href="#">Start free</a></p></div>')


def forgot():
    return auth(f'<div class="auth-card">{BRAND_MARK}<h1>Reset your password</h1><p class="lede">Enter your account email and we\'ll send a link to set a new one.</p>'
                f'<div class="form">{field("Email", "maya@" + SITE)}<button class="btn btn-primary btn-block">Send reset link</button></div>'
                f'<p class="alt"><a class="btn-link" href="#">Back to log in</a></p></div>')


def sent():
    return auth(f'<div class="auth-card"><div class="sent"><span class="art">{ic("mail")}</span><h1 style="font-size:26px">Check your email</h1>'
                f'<p class="lede" style="margin:0">If an account exists for maya@{SITE}, we sent a link. It expires in 1 hour.</p></div>'
                f'<a class="btn btn-outline btn-block" href="#">{ic("back")} Back to log in</a></div>')


def newpw(mismatch=False):
    return auth(f'<div class="auth-card">{BRAND_MARK}<h1>Set a new password</h1><div class="form">'
                f'{field("New password", ctl=pw("linen-soft-2026"))}'
                f'{field("Confirm password", ctl=pw("linen-soft-2025"), msg="Passwords don&#39;t match" if mismatch else "", error=mismatch)}'
                f'<button class="btn btn-primary btn-block">Save new password</button></div></div>')


def expired_link():
    return auth(f'<div class="auth-card"><div class="sent"><span class="art">{ic("clock")}</span><h1 style="font-size:26px">This link has expired.</h1>'
                f'<p class="lede" style="margin:0">Reset links work once, for 1 hour. Send a new one and use the latest email.</p></div>'
                f'<button class="btn btn-primary btn-block">Send a new link</button><p class="alt"><a class="btn-link" href="#">Back to log in</a></p></div>')


def err_page(code_or_icon, title, text, buttons, in_console=False):
    art = (f'<span class="err-code">{code_or_icon}</span>' if code_or_icon.isdigit() else
           f'<span class="art" style="width:56px;height:56px;border-radius:50%;background:var(--ink-100);display:grid;place-items:center;color:var(--ink)">{ic(code_or_icon)}</span>')
    page = f'<div class="err-page">{art}<h2>{title}</h2><p>{text}</p><div class="btn-row">{buttons}</div></div>'
    return console("", f'<div class="list" style="margin-top:80px">{page}</div>') if in_console else auth(f'<div class="auth-card">{page}</div>')


# ---------------------------------------------------------------- B · setup wizard
STEPS = ["Brand", "Policies", "Test", "Install"]


def stepper(cur):
    return '<div class="stepper">' + "".join(
        f'<a class="step {"is-done" if i < cur else "is-current" if i == cur else ""}"><span class="bar"></span><span class="lbl">{s}</span></a>'
        for i, s in enumerate(STEPS)) + "</div>"


def wizard(cur, title, text, body, foot, side_html="", over=""):
    cls = "body" if side_html else "body is-one"
    return (f'<div class="wiz"><div class="card"><div class="wizard-top">{BRAND_MARK}<a class="btn-link" href="#">Save and exit</a></div>'
            f'{stepper(cur)}<div class="{cls}"><div class="stack-4"><div class="intro"><span class="eyebrow">Step {cur + 1} of 4</span>'
            f'<h2>{title}</h2><p>{text}</p></div>{body}</div>{side_html}</div><div class="wizard-foot">{foot}</div></div></div>{over}')


def wfoot(primary="Continue", back=True, skip="", disabled=False, loading=False):
    bk = f'<button class="btn btn-outline">{ic("back")} Back</button>' if back else ""
    sk = f'<a class="btn-link" href="#">{skip}</a>' if skip else ""
    return f'{bk}<div class="right">{sk}<button class="btn btn-primary{" is-loading" if loading else ""}"{" disabled" if disabled else ""}>{primary}</button></div>'


def brand_fields(url_err=False, logo_err=False):
    logo = (f'<div class="logo-up"><span class="preview">{ic("upload")}</span><div class="txt"><button class="btn btn-outline btn-sm">Upload logo</button><span>PNG, JPG or SVG, up to 1 MB</span></div></div>'
            if logo_err else f'<div class="logo-up"><span class="preview has-logo">J</span><div class="txt"><span style="color:var(--ink)">juniper-logo.png · 84 KB</span><span>PNG, JPG or SVG, up to 1 MB</span><span><a class="btn-link" href="#">Replace</a> · <a class="btn-link" href="#">Remove</a></span></div></div>')
    swatches = ('<div class="swatch-row"><button class="swatch is-active" style="background:var(--ink)" aria-label="Ink"></button><button class="swatch" style="background:var(--ink-600)" aria-label="Grey"></button>'
                '<button class="swatch" style="background:var(--lime)" aria-label="Lime"></button><button class="swatch" style="background:var(--lime-900)" aria-label="Olive"></button><input class="control hex-field" value="0F0F0F"></div>')
    return ('<div class="fields two">' + field("Brand name", B)
            + field("Website", "juniper co" if url_err else SITE, msg="Enter your store address, like mybrand.com" if url_err else "", error=url_err)
            + field("Support email", f"care@{SITE}", msg="Used in handoff messages and alerts")
            + field("Support hours", "Mon–Sat, 10:00–19:00", opt=True) + "</div>"
            + field("Logo", ctl=logo, opt=True, msg="Use an image under 1 MB. This one is 3.2 MB." if logo_err else "", error=logo_err)
            + field("Brand colour", ctl=swatches, msg="Used for the launcher and your replies in the chat."))


def seg(active, opts=("Paste text", "Import from store", "Upload PDF")):
    return '<div class="seg">' + "".join(f'<button class="{"is-active" if o == active else ""}">{o}</button>' for o in opts) + "</div>"


TOPICS = ["Returns", "Refunds", "Shipping", "Cancellation", "Exchange", "Contact"]


def coverage(found, notes=None, cta=True):
    notes = notes or {}
    li = "".join(
        f'<li><span class="mk">{ic("check")}</span>{t}<span class="note">{notes.get(t, "Pasted")}</span></li>' if t in found
        else f'<li class="is-miss"><span class="mk">!</span>{t}<span class="note">Missing</span></li>' for t in TOPICS)
    miss = len(TOPICS) - len(found)
    btn = (f'<button class="btn btn-outline">Answer {miss} missing topic{"s" if miss != 1 else ""}</button>' if cta and miss else "")
    return (f'<div class="card"><div class="card-title"><span style="color:var(--ink);font-weight:600">Coverage check</span><span>{len(found)} of 6 topics</span></div>'
            f'<ul class="check-list">{li}</ul>{btn}</div>')


def paste_boxes(filled=("Returns & refunds", "Shipping")):
    texts = {"Returns & refunds": "Items can be returned within 30 days of delivery. Damaged items are returned free; send a photo of the damage…",
             "Shipping": "Orders ship within 2 business days from Portland. Delivery takes 3–5 business days in the US…"}
    out = ""
    for name in ["Returns & refunds", "Shipping"]:
        out += field(name, ctl=f'<textarea class="control" rows="2" placeholder="Paste your {name.lower()} policy">{texts.get(name, "") if name in filled else ""}</textarea>', opt=name != "Returns & refunds")
    out += f'<a class="btn btn-link" href="#" style="justify-self:start">{ic("plus")} Add Cancellation, Exchange, Contact or Other</a>'
    return f'<div class="fields">{out}</div>'


def import_card(state="done"):
    rows = {"loading": [("is-wait", "…", "Refund policy", "Reading…"), ("is-wait", "…", "Shipping policy", "Reading…")],
            "done": [("", ic("check"), "Refund policy", "/policies/refund-policy"), ("", ic("check"), "Shipping policy", "/policies/shipping-policy"),
                     ("", ic("check"), "Contact", "/pages/contact"), ("is-miss", "!", "Exchange", "Not found")]}[state]
    li = "".join(f'<li class="{c}"><span class="mk">{m}</span>{t}<span class="note">{n}</span></li>' for c, m, t, n in rows)
    btn = "Importing…" if state == "loading" else "Import policies"
    return (f'<div class="card"><div class="field"><label class="field-label">Store address</label><div style="display:flex;gap:var(--space-2)">'
            f'<input class="control" value="{SITE}"><button class="btn btn-primary{" is-loading" if state == "loading" else ""}" style="flex:none">{btn}</button></div>'
            f'<span class="field-msg">We read your store\'s public policy pages. Nothing is changed on your store.</span></div><ul class="check-list">{li}</ul></div>')


def drop(error=""):
    if error:
        return (f'<div class="drop is-error"><span class="drop-ic">{ic("alert")}</span><b>care-guide.pdf</b><span>{error}</span>'
                f'<button class="btn btn-outline btn-sm">Paste the text instead</button></div>')
    return (f'<div class="drop"><span class="drop-ic">{ic("upload")}</span><b>Drop a PDF here</b><span>PDF up to 8 MB and 200 pages</span>'
            f'<button class="btn btn-outline btn-sm">Choose PDF</button></div>')


def test_widget(msgs="", chips="", foot_ph="Ask like a shopper would…", title=f"{B} · Test", height=560):
    return (f'<div class="widget" style="height:{height}px"><div class="w-head"><span class="avatar">{MARK_USE}</span><div class="who"><b>{title}</b><span>Not shown to customers</span></div>'
            f'<button class="btn btn-outline btn-sm">New conversation</button></div><div class="w-body">{msgs}{chips}</div>'
            f'<div class="w-foot"><div class="chatbar"><textarea rows="1" placeholder="{foot_ph}"></textarea><button class="send" disabled aria-label="Send">{ic("send")}</button></div></div></div>')


SUGGEST = '<div class="chips stacked"><button class="chip">Can I return a chipped mug?</button><button class="chip">How long does shipping take?</button><button class="chip">Can I cancel my order?</button></div>'
Q_MUG = '<div class="msg from-shopper"><div class="bubble">Can I return a chipped mug?</div></div>'
A_MUG = (f'<div class="msg from-bot"><span class="avatar sm">{MARK_USE}</span><div class="bubble"><p>Yes, damaged items can be returned for free within <strong>30 days of delivery</strong>. '
         f'Send a photo and we\'ll email a prepaid label.</p><a class="btn-link" href="#" style="justify-self:start;font-size:13px">Show retrieved text</a></div></div>')
FOLLOW = '<div class="followups"><button class="chip">Do you ship to Canada?</button><button class="chip">How do refunds work?</button></div>'
RETRIEVED = (f'<div class="retrieved"><div class="head"><span class="label-mono">Retrieved text · 3 passages</span><button class="btn btn-ghost btn-icon btn-sm" aria-label="Close">{ic("x")}</button></div>'
             '<div class="chunk is-used"><span class="meta"><b>Used in the answer</b><span>Returns and refunds · §4</span></span>Items that arrive damaged or defective may be returned free of charge within 30 days of delivery. Please include a photo of the damage with your request.</div>'
             '<div class="chunk is-used"><span class="meta"><b>Used in the answer</b><span>Returns and refunds · §5</span></span>Once approved, we email a prepaid return label to the address on your order.</div>'
             '<div class="chunk"><span class="meta"><span>Checked, not used</span><span>Shipping · §2</span></span>Orders ship within 2 business days. Delivery takes 3–5 business days within the country.</div>'
             '<div class="btn-row"><a class="btn btn-outline btn-sm" href="#">Fix this policy</a><span class="field-msg">Wrong passage? Edit the policy and ask again.</span></div></div>')
MODEL_ERR = f'<div class="notice">{ic("refresh")}<span><b>The test bot didn\'t respond.</b> <button class="btn btn-link">Retry</button></span></div>'

SNIPPET = (f'<div class="code"><pre><span class="tag">&lt;script</span> <span class="attr">src=</span><span class="str">"https://cdn.resolv.app/widget.js?tenant=juniper-co"</span> '
           f'<span class="attr">defer</span><span class="tag">&gt;&lt;/script&gt;</span></pre><button class="copy{{done}}">{{copy}}</button></div>')


def snippet(copied=False):
    return SNIPPET.replace("{done}", " is-done" if copied else "").replace("{copy}", f'{ic("check")} Copied' if copied else f'{ic("copy")} Copy')


SHOPIFY_STEPS = (seg("Shopify", (f'{ic("store")} Shopify', f'{ic("globe")} Other website')).replace('class=""', 'class=""').replace(f'class="">{ic("store")}', f'class="is-active">{ic("store")}')
                 + '<ol class="steps-list"><li><span>In Shopify, open <b>Online Store → Themes → Edit code</b>.</span></li>'
                 '<li><span>Open <b>theme.liquid</b> and paste the snippet just before <b>&lt;/body&gt;</b>.</span></li>'
                 '<li><span>Click <b>Save</b>, then come back and check the installation.</span></li></ol>')


def result(ok, checking=False):
    if checking:
        return '<button class="btn btn-primary is-loading" style="justify-self:start">Checking…</button>'
    if ok:
        return f'<div class="result is-ok">{ic("check")}<div>Detected on {SITE}<small>Checked just now · https://{SITE}/</small></div></div>'
    return (f'<div class="result is-no">{ic("alert")}<div>We didn\'t find the widget on {SITE}.<small>Check: snippet saved · theme published · browser cache cleared</small></div>'
            f'<button class="btn btn-outline btn-sm" style="margin-left:auto">Check again</button></div>')


GO_LIVE = (f'<div class="card" style="gap:var(--space-3)"><label class="toggle"><input type="checkbox"><span><b style="font-weight:600">Go live</b> on {SITE}</span></label>'
           '<span class="field-msg">Turns on answers from your policies. You can pause it any time. Order checks come later, from Settings › Connections.</span></div>')


def todo(done=2):
    items = ["Add your brand", "Add your policies", "Test a few questions", "Install the widget"]
    li = ""
    for i, t in enumerate(items):
        if i < done:
            li += f'<li class="is-done"><span class="mk">{ic("check")}</span>{t}</li>'
        elif i == done:
            li += f'<li class="is-next"><span class="mk"></span>{t}<a class="btn btn-primary btn-sm go" href="#">Continue setup</a></li>'
        else:
            li += f'<li><span class="mk"></span>{t}</li>'
    return f'<div class="card"><div class="card-title"><span style="color:var(--ink);font-weight:600">Finish setting up</span><span>{done} of 4</span></div><ul class="todo">{li}</ul></div>'


# ---------------------------------------------------------------- C · home and inbox
def status_head(state="Live"):
    chip = {"Live": "is-live", "Paused": "is-paused", "Paused by Resolv": "is-paused", "Not live": "is-off"}[state]
    if state == "Paused by Resolv":
        return f'<span class="status-chip {chip}">Paused by Resolv</span>'
    if state == "Live":
        ctl = '<label class="toggle"><input type="checkbox" checked><span>Bot on</span></label>'
    elif state == "Paused":
        ctl = '<button class="btn btn-accent">Resume bot</button>'
    else:
        ctl = '<button class="btn btn-primary">Continue setup</button>'
    return f'<span class="status-chip {chip}">{state}</span>{ctl}'


HERO = (f'<div class="hero-card"><div style="display:grid;gap:var(--space-2)"><span class="label-mono">Answered by Resolv today</span><span class="big">86%</span>'
        f'<p>37 of 43 conversations · 3 need you</p></div><a class="btn btn-accent" href="#">Open Inbox</a></div>')
NEEDS = ('<div class="stack-4" style="gap:var(--space-2)"><div class="list-head" style="padding:0"><b style="font-weight:600;color:var(--ink)">Needs you</b><a class="btn btn-link" href="#">See all</a></div>'
         '<div class="need-card"><div class="t"><b>Can you engrave a name on the planter?</b><span>Sam Lee · not in your policies · 2m</span></div><a class="btn btn-outline btn-sm" href="#">Open</a></div>'
         '<div class="need-card"><div class="t"><b>Order #1051 hasn\'t moved in 5 days</b><span>Ravi P. · asked for a person · 26m</span></div><a class="btn btn-outline btn-sm" href="#">Open</a></div>'
         '<div class="need-card"><div class="t"><b>Wrong size delivered, need an exchange</b><span>Dana W. · exchange policy missing · 1h</span></div><a class="btn btn-outline btn-sm" href="#">Open</a></div></div>')
COVER = (f'<div class="card"><div class="card-title">Policy coverage <a class="btn btn-link" href="#">Fix in Knowledge</a></div><div class="coverage"><div class="ring" style="--p:83"><b>5/6</b></div>'
         f'<ul><li>{ic("check")}Returns and refunds</li><li>{ic("check")}Shipping</li><li>{ic("check")}Cancellation</li><li class="miss">{ic("x")}Exchange</li></ul></div>'
         '<span class="field-msg">3 unanswered questions this week</span></div>')
EMPTY_HOME = (f'<div class="list"><div class="empty"><span class="art">{ic("chat")}</span><h3>No conversations yet</h3><p>Share your store link to start. Answers show up here as shoppers ask.</p>'
              '<button class="btn btn-outline btn-sm">Check installation</button></div></div>')


def home(state="Live", bnr="", empty=False, over="", setup_done=4):
    hd = head("Home", "Good morning, Maya", "Here's what needs you today.", status_head(state))
    if state == "Not live":
        body = f'<div class="grid-2" style="grid-template-columns:minmax(0,1.3fr) minmax(0,1fr)">{EMPTY_HOME}{todo(setup_done)}</div>'
    elif empty:
        hero = HERO.replace("86%", "—").replace("37 of 43 conversations · 3 need you", "No conversations yet")
        body = f'{hero}<div class="grid-2">{EMPTY_HOME}{COVER}</div>'
    else:
        body = f'{HERO}<div class="grid-2" style="grid-template-columns:minmax(0,1.4fr) minmax(0,1fr)">{NEEDS}{COVER}</div>'
    return console("Home", hd + bnr + body, bot={"Live": "Live", "Paused": "Paused", "Paused by Resolv": "Paused", "Not live": "Not live"}[state],
                   count=0 if (empty or state == "Not live") else 3, over=over)


ROWS = [("S", "Sam Lee", "Can you engrave a name on the planter?", "2m", "needs", "Needs you"),
        ("R", "Ravi P.", "Order #1051 hasn't moved in 5 days", "26m", "needs", "Needs you"),
        ("D", "Dana W.", "Wrong size delivered, need an exchange", "1h", "needs", "Needs you")]
BOT_ROWS = [("P", "Priya N.", "Where is my order #1042?", "14m", "bot", "Bot handled"),
            ("J", "Jordan K.", "My mug arrived chipped, can I return it?", "1h", "bot", "Bot handled"),
            ("A", "Alex M.", "Do you ship to Canada?", "3h", "bot", "Bot handled")]
RES_ROWS = [("T", "Tom B.", "Can I change the colour after ordering?", "Yesterday", "resolved", "Resolved"),
            ("S", "Sam Lee", "Can you engrave a name on the planter?", "Yesterday", "resolved", "Resolved")]


def inbox_list(tab="Needs you", rows=ROWS, sel=0, count=3, search=""):
    tabs = "".join(f'<button class="tab{" is-active" if t == tab else ""}">{t}' + (f' <span class="count">{count}</span>' if t == "Needs you" and count else "") + "</button>"
                   for t in ["Needs you", "Bot handled", "Resolved"])
    r = "".join(f'<div class="row{" is-unread" if b == "needs" and i else ""}{" is-selected" if i == sel else ""}"><span class="avatar" style="background:var(--ink-100);color:var(--ink)">{a}</span>'
                f'<div class="row-main"><span class="row-title">{n}</span><span class="row-sub">{s}</span></div><div class="row-meta"><span class="row-time">{t}</span>'
                f'<span class="badge badge-{b}">{bl}</span></div></div>' for i, (a, n, s, t, b, bl) in enumerate(rows))
    if not rows:
        r = f'<div class="empty"><span class="art">{ic("inbox")}</span><h3>Nothing needs you right now.</h3><p>When the bot needs your help with a question, it shows up here.</p></div>'
    return (f'<div class="list"><div class="list-head"><div class="tabs">{tabs}</div></div><div class="list-search"><div class="search">{ic("search")}'
            f'<input class="control" placeholder="Search by email, order or text" value="{search}"></div></div>{r}</div>')


T_ENGRAVE = [("shopper", "10:41", "Can you engrave a name on the planter?"),
             ("bot", "10:41", f"I couldn't find anything about engraving in {B}'s policies, so I won't guess. A person from the team can answer this."),
             ("shopper", "10:42", "Talk to a person")]
WHY = (f'<div class="why"><span class="label-mono">{ic("alert")} Why it handed off</span><span><b>Not in your policies.</b> Nothing you\'ve added mentions engraving or personalisation. '
       f'Add an answer and the bot handles it next time.</span><div class="chk-sources"><span class="label-mono" style="align-self:center">Checked</span>'
       f'<button>{ic("file")}Product care</button><button>{ic("file")}Returns and refunds</button></div></div>')
REPLY_1 = "Hi Sam! We don't engrave yet, but our hand-painted name tags fit every planter. Want me to add one to your order?"


def tmsgs(items):
    out = ""
    for who, t, text in items:
        if who == "shopper":
            out += f'<div class="tmsg"><span class="who">Sam Lee <time>{t}</time></span><div class="b">{text}</div></div>'
        elif who == "bot":
            out += f'<div class="tmsg is-bot"><span class="who"><time>{t}</time> Bot</span><div class="b">{text}</div></div>'
        elif who == "team":
            out += f'<div class="tmsg is-team"><span class="who"><time>{t}</time> You · sent</span><div class="b">{text}</div></div>'
        elif who == "failed":
            out += (f'<div class="tmsg is-team is-failed"><span class="who"><time>{t}</time> You</span><div class="b">{text}</div>'
                    f'<span class="fail">{ic("alert")} Couldn\'t send. Your reply is saved. <button class="btn btn-link">Retry</button></span></div>')
        elif who == "note":
            out += text
    return out


def composer(text="", suggest=True, locked=False, sending=False):
    if locked:
        return ('<div class="composer is-locked"><div class="lockline"><span class="avatar">P</span><b style="font-weight:600">Priya is replying</b>'
                '<span class="typing"><i></i><i></i><i></i></span><button class="btn btn-outline btn-sm" style="margin-left:auto">Take over anyway</button></div>'
                '<textarea class="control" disabled placeholder="Priya has this conversation"></textarea></div>')
    sg = (f'<div class="suggest">{ic("spark")}<span>Suggested: "We don\'t engrave yet, but our hand-painted name tags fit every planter…"</span>'
          f'<button class="btn btn-outline btn-sm">Use suggestion</button></div>' if suggest else "")
    btn = (f'<button class="btn btn-primary is-loading">Sending…</button>' if sending else f'<button class="btn btn-primary"{"" if text else " disabled"}>Reply</button>')
    return (f'<div class="composer">{sg}<textarea class="control" placeholder="Reply to Sam…">{text}</textarea>'
            f'<div class="bar"><span class="hint">Draft saved · Enter to send, Shift+Enter for a new line</span>{btn}</div></div>')


def thread(title, msgs, actions, comp="", meta=("sam@example.com", "Order #1048", "Waiting 2 min")):
    m = "".join(f'<span>{ic(i)}{t}</span>' for i, t in zip(("mail", "store", "clock"), meta))
    return (f'<div class="thread"><div class="thread-head"><div class="t"><h3>{title}</h3><div class="meta">{m}</div></div>{actions}</div>'
            f'<div class="thread-body">{msgs}</div>{comp}</div>')


TAKE = f'<button class="btn btn-outline btn-sm">Resolve</button><button class="btn btn-primary btn-sm">{ic("hand")} Take over</button>'
TAKEN = '<button class="btn btn-outline btn-sm">Resolve</button><button class="btn btn-outline btn-sm">Hand back to bot</button>'


def inbox(lst, thr, over="", count=3):
    return console("Inbox", head("Daily work", "Inbox") + f'<div class="inbox">{lst}{thr}</div>', count=count, over=over)


# ---------------------------------------------------------------- D · knowledge
POLICY_ROWS = [("Returns and refunds", "Pasted", "live", "Live", "12 Nov"), ("Shipping", "Store import", "live", "Live", "2 Oct"),
               ("Cancellation", "Store import", "live", "Live", "2 Oct"), ("Contact", "Store import", "live", "Live", "2 Oct"),
               ("Product care", "PDF", "live", "Live", "14 Sep")]


def ktabs(active, cov="5/6", un=3):
    return "".join(f'<button class="tab{" is-active" if t.startswith(active) else ""}">{t}</button>'
                   for t in ["Policies", f"Coverage {cov}", f'Unanswered <span class="count">{un}</span>' if un else "Unanswered"])


def ptable(rows=POLICY_ROWS, failed=""):
    tr = ""
    for name, src, b, bl, upd in rows:
        edit = '<a class="btn-link" href="#">Replace</a> ' if b == "failed" else ('<a class="btn-link" href="#">Edit</a> ' if b == "live" else "")
        tr += (f'<tr><td><b style="color:var(--ink);font-weight:500">{name}</b></td><td>{src}</td><td><span class="badge badge-{b}">{bl}</span></td><td>{upd}</td>'
               f'<td style="text-align:right;white-space:nowrap">{edit}<button class="btn btn-ghost btn-icon btn-sm" aria-label="More">{ic("dots")}</button></td></tr>')
    fe = f'<div class="form-error" style="margin:var(--space-3) var(--space-4) var(--space-4)">{failed}</div>' if failed else ""
    return (f'<table class="table"><thead><tr><th>Policy</th><th>Source</th><th>Status</th><th>Updated</th><th></th></tr></thead><tbody>{tr}</tbody></table>{fe}')


def knowledge(tab, inner, over="", bnr=""):
    hd = head("What the bot knows", "Knowledge", "Everything the bot answers from. Every save is a version you can restore.",
              f'<button class="btn btn-primary">{ic("plus")} Add policy</button>')
    return console("Knowledge", hd + bnr + f'<div class="list"><div class="list-head"><div class="tabs">{ktabs(tab)}</div></div>{inner}</div>', over=over)


def add_policy_dialog(tab="Paste text", body=None):
    b = body or (field("Policy name", "Exchanges") + field("Policy text", ctl='<textarea class="control" rows="5">Unworn items can be exchanged for a different size or colour within 30 days of delivery. Start an exchange from your order page…</textarea>'))
    return dialog("Add a policy", "", '<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary">Add policy</button>', seg(tab) + b, wide=True)


EDITOR = ('<div class="editor"><div class="tools"><button>B</button><button><i>I</i></button><button>H</button><button>•</button><button>1.</button></div>'
          '<div class="text"><h4>Damaged items</h4><p>Items that arrive damaged or defective may be returned free of charge within <b>30 days</b> of delivery. Please include a photo of the damage with your request.</p>'
          '<h4>Refunds</h4><p>Refunds go back to the original payment method within 5–7 business days of us receiving the item.</p>'
          '<h4>Final sale</h4><p>Sale items marked final sale can\'t be returned unless they arrive damaged.</p></div>'
          '<div class="foot"><span>Saving creates v4. v3 stays in history.</span><div class="btn-row"><button class="btn btn-ghost btn-sm">Cancel</button><button class="btn btn-primary btn-sm">Save changes</button></div></div></div>')
VERSIONS = (f'<div class="version is-live"><div class="top">v3 <span class="badge badge-live">Live</span></div><small>12 Nov · Maya Reyes · edited the damaged items section</small></div>'
            '<div class="version"><div class="top">v2<button class="btn btn-outline btn-sm">Restore</button></div><small>2 Oct · Maya Reyes · store import</small></div>'
            '<div class="version"><div class="top">v1<button class="btn btn-outline btn-sm">Restore</button></div><small>14 Sep · Maya Reyes · pasted</small></div>')
ROW_MENU = (f'<div class="menu pop" style="right:60px;top:300px;width:220px"><div class="menu-item">{ic("upload")}Replace</div>'
            f'<div class="menu-item">{ic("history")}Version history</div><hr><div class="menu-item">{ic("trash")}Delete</div></div>')


def cov_table():
    rows = [("Returns", True), ("Refunds", True), ("Shipping", True), ("Cancellation", True), ("Exchange", False), ("Contact", True)]
    tr = "".join(f'<tr><td><b style="color:var(--ink);font-weight:500">{t}</b></td><td>' + (f'<span class="badge badge-live">Covered</span>' if ok else '<span class="badge badge-needs">Missing</span>')
                 + '</td><td>' + ("Returns and refunds" if t in ("Returns", "Refunds") else "Store import" if ok else "Shoppers asking this are sent to you")
                 + '</td><td style="text-align:right">' + ("" if ok else '<button class="btn btn-outline btn-sm">Add answer</button>') + "</td></tr>" for t, ok in rows)
    return f'<table class="table"><thead><tr><th>Topic</th><th>Status</th><th>From</th><th></th></tr></thead><tbody>{tr}</tbody></table>'


UNANSWERED = [("Do you offer gift wrapping?", 12, "today"), ("Can I change the colour after ordering?", 7, "yesterday"), ("Is the stoneware dishwasher safe?", 4, "Mon")]


def un_table(rows=UNANSWERED):
    tr = "".join(f'<tr><td>{q}</td><td class="num">{n}</td><td>{last}</td><td style="text-align:right;white-space:nowrap"><a class="btn-link" href="#">Dismiss</a> '
                 f'<button class="btn btn-primary btn-sm">Add answer</button></td></tr>' for q, n, last in rows)
    return (f'<table class="table"><thead><tr><th>Question shoppers asked</th><th style="text-align:right">Times</th><th>Last asked</th><th></th></tr></thead><tbody>{tr}</tbody></table>')


def answer_dialog(q, times, text="", policy="Other"):
    return dialog("Add an answer", "", f'<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary"{"" if text else " disabled"}>Save answer</button>',
                  f'<div class="field"><label class="field-label">Shoppers asked</label><div class="quote" style="font-size:13.5px">{q}</div><span class="field-msg">{times}</span></div>'
                  + field("Answer", ctl=f'<textarea class="control" rows="4" placeholder="What should the bot say?">{text}</textarea>')
                  + field("Add to policy", ctl=f'<div class="select-wrap"><select class="control"><option>{policy}</option></select>{ic("down")}</div>'))


# ---------------------------------------------------------------- E · test and install
def test_page(widget, right="", over=""):
    hd = head("Try it", "Test the bot", "Ask like a shopper. Answers come from your live policies.", '<button class="btn btn-outline">New conversation</button>')
    return console("Test", hd + banner("test") + f'<div class="test-wrap">{widget}{right}</div>', over=over)


def install_page(res, extra=""):
    hd = head("Your store", "Install the widget", f"Add one line to your store. It works with Shopify and any website.")
    left = f'<div class="card" style="gap:var(--space-4)">{snippet()}{SHOPIFY_STEPS}</div>'
    right = (f'<div class="stack-4">{res}{extra}<div class="card"><div class="card-title"><span style="color:var(--ink);font-weight:600">Preview</span>'
             f'<a class="btn btn-link" href="#">Change appearance</a></div><div class="btn-row" style="justify-content:flex-end"><span class="nudge">Questions? Ask us</span>'
             f'<button class="launcher" aria-label="Chat">{MARK_USE}</button></div></div></div>')
    return console("Install", hd + f'<div class="split" style="grid-template-columns:minmax(0,1.3fr) minmax(0,1fr)">{left}{right}</div>')


# ---------------------------------------------------------------- F · settings
def settings(section, inner, over="", savebar=False):
    sub = "".join(f'<a class="{"is-active" if s == section else ""}" href="#">{s}</a>' for s in ["Brand &amp; widget", "Connections", "Account"])
    sb = ('<div class="savebar">You have unsaved changes <a class="btn-link" href="#">Discard</a><button class="btn btn-accent">Save changes</button></div>' if savebar else "")
    return console("Settings", head("Your brand", "Settings") + f'<div class="settings"><nav class="subnav">{sub}</nav><div style="display:grid;gap:var(--space-4)">{inner}{sb}</div></div>', over=over)


def srow(label, hint, ctl):
    return f'<div class="srow"><div class="lab"><b>{label}</b><span>{hint}</span></div><div class="ctl">{ctl}</div></div>'


def brand_settings(greet="Hi! Questions about your order?", colour_err=False):
    sw = ('<div class="swatch-row"><button class="swatch" style="background:var(--ink)"></button><button class="swatch" style="background:var(--ink-600)"></button>'
          '<button class="swatch is-active" style="background:var(--lime-200)"></button><input class="control hex-field" value="EAF9BF"></div>' if colour_err else
          '<div class="swatch-row"><button class="swatch is-active" style="background:var(--ink)"></button><button class="swatch" style="background:var(--ink-600)"></button>'
          '<button class="swatch" style="background:var(--lime-900)"></button><input class="control hex-field" value="0F0F0F"></div>')
    colour = field("", ctl=sw, msg="White text is hard to read on this colour. Pick a darker one." if colour_err else "", error=colour_err).replace('<label class="field-label"></label>', "")
    preview = (f'<div class="preview-pane"><div class="widget"><div class="w-head"><span class="avatar">{MARK_USE}</span><div class="who"><b>{B}</b><span>Answers from our policies</span></div>'
               f'<button class="btn btn-ghost btn-icon btn-sm" aria-label="Close">{ic("x")}</button></div><div class="w-body"><div class="greet"><h3 style="font-size:22px">{greet}</h3></div>'
               f'<div class="chips"><button class="chip">Where is my order?</button><button class="chip">Start a return</button></div></div></div><button class="launcher" aria-label="Chat">{MARK_USE}</button></div>')
    return ('<div class="section">' + srow("Display name", "Shown at the top of the chat.", f'<input class="control" value="{B}">')
            + srow("Greeting", "The first thing shoppers read. Up to 140 characters.", f'<div class="field"><input class="control" value="{greet}"><span class="field-msg">{len(greet)} / 140</span></div>')
            + srow("Accent colour", "Launcher and your replies.", colour)
            + srow("Position", "Where the chat button sits.", '<div class="seg"><button class="is-active">Bottom right</button><button>Bottom left</button></div>')
            + srow("Live preview", "Updates as you type.", preview) + "</div>")


def conn(state="none"):
    shop = {
        "none": f'<div class="conn"><span class="logo">{ic("store")}</span><div class="t"><b>Shopify</b><span>Import your policy pages, and let shoppers check orders in chat.</span></div><div class="acts"><button class="btn btn-primary btn-sm">Connect</button></div></div>',
        "ok": f'<div class="conn"><span class="logo">{ic("store")}</span><div class="t"><b>Shopify</b><span><span class="badge badge-live">Connected · {SITE}</span></span></div><div class="acts"><button class="btn btn-outline btn-sm">Re-import policies</button><button class="btn btn-danger btn-sm">Disconnect</button></div></div>',
        "failed": f'<div class="conn"><span class="logo">{ic("store")}</span><div class="t"><b>Shopify</b><span><span class="badge badge-failed">Sync failed</span> The store password changed.</span></div><div class="acts"><button class="btn btn-primary btn-sm">Reconnect</button></div></div>',
    }[state]
    return shop


OC_NEEDS = [("Widget detected", True, SITE), ("Shopify connected", True, SITE + ".myshopify.com"), ("Email sending set up", True, "care@" + SITE)]


def order_checks(state="ready"):
    needs = OC_NEEDS if state != "missing" else OC_NEEDS[:2] + [("Email sending set up", False, "Add a sending address under Email alerts")]
    rows = "".join(f'<li class="{"is-ok" if ok else "is-miss"}"><span class="mk">{ic("check") if ok else "!"}</span><span><b>{n}</b><small>{d}</small></span></li>' for n, ok, d in needs)
    badge = {"ready": "", "missing": "", "waiting": '<span class="badge badge-working">Waiting for Resolv</span>',
             "on": '<span class="badge badge-live">On</span>', "declined": '<span class="badge badge-failed">Declined</span>'}[state]
    acts = {"ready": '<button class="btn btn-primary btn-sm">Request order checks</button>',
            "missing": '<button class="btn btn-primary btn-sm" disabled>Request order checks</button>',
            "waiting": '<button class="btn btn-ghost btn-sm">Cancel request</button>',
            "on": '<button class="btn btn-danger btn-sm">Turn off</button>',
            "declined": '<button class="btn btn-primary btn-sm">Request again</button>'}[state]
    note = {"waiting": "Resolv checks the setup, usually within one business day. We'll email you.",
            "on": "Shoppers can verify an order with an emailed code and see its status in chat.",
            "declined": 'Resolv said: "Email codes bounced from care@juniperandco.com. Check the address, then ask again."'}.get(state, "Lets shoppers verify an order with an emailed code and see its status in chat. Resolv turns it on after a quick check.")
    lst = "" if state in ("waiting", "on") else f'<ul class="checklist">{rows}</ul>'
    return (f'<div class="conn"><span class="logo">{ic("lock")}</span><div class="t"><b>Order checks {badge}</b><span>{note}</span></div>'
            f'<div class="acts">{acts}</div>{f"<div style=\'grid-column:1/-1\'>{lst}</div>" if lst else ""}</div>')


def alerts(on=True):
    if on:
        return f'<div class="conn"><span class="logo">{ic("mail")}</span><div class="t"><b>Email alerts</b><span><span class="badge badge-bot">Sending to care@{SITE}</span></span></div><div class="acts"><button class="btn btn-outline btn-sm">Send test email</button><a class="btn-link" href="#">Turn off alerts</a></div></div>'
    return f'<div class="conn"><span class="logo">{ic("mail")}</span><div class="t"><b>Email alerts</b><span>Off. You\'ll only see new handoffs in the Inbox.</span></div><div class="acts"><button class="btn btn-outline btn-sm">Turn on alerts</button></div></div>'


def account(over=""):
    inner = ('<div class="section">' + srow("Email", "Read-only in this version.", f'<input class="control" value="maya@{SITE}" disabled>')
             + srow("Password", "Last changed 3 months ago.", '<button class="btn btn-outline">Change password</button>')
             + srow("Session", "Signed in on this browser.", f'<button class="btn btn-ghost">{ic("logout")} Log out</button>') + "</div>"
             + f'<div class="danger"><div><b>Delete brand</b><span>Permanently removes {B}, its policies and conversations.</span></div><button class="btn btn-danger">Delete brand</button></div>')
    return settings("Account", inner, over=over)


def delete_dialog(typed="Juniper"):
    match = typed == "Juniper & Co."
    return dialog(f"Delete {B}?", "This permanently removes the brand, its policies and conversations. It can't be undone. Remove the snippet from your store first.",
                  f'<button class="btn btn-ghost">Cancel</button><button class="btn btn-danger"{"" if match else " disabled"}>Delete brand</button>',
                  f'<div class="field confirm-type"><label class="field-label">Type <code>{B}</code> to confirm</label><input class="control" value="{typed.replace("&", "&amp;")}"></div>')


ACCOUNT_MENU = (f'<div class="menu pop" style="left:16px;bottom:84px;width:232px"><div class="menu-head"><b>Maya Reyes</b>maya@{SITE}</div><hr>'
                f'<div class="menu-item">{ic("user")}Account settings</div><div class="menu-item">{ic("help")}Help &amp; docs</div><hr>'
                f'<div class="menu-item">{ic("logout")}Log out</div></div>')

# ---------------------------------------------------------------- the screens
# (group, workflow folder, stem, title, html)  — html "REF:<png>|<page>" points at an existing screen
GROUPS = {"A": "A · Getting in", "B": "B · Setup to go live", "C": "C · Daily work", "D": "D · Knowledge",
          "E": "E · Test and install", "F": "F · Settings", "G": "G · Control and errors"}

ENGRAVE_THREAD = thread("Engraving on the planter", tmsgs(T_ENGRAVE) + WHY, TAKE, composer())
S = [
    # A1 sign up
    ("A", "A1-sign-up", "01-landing", "Landing page: Start free", "REF:../../png/screens/landing/landing-hero.png|../landing/index.html"),
    ("A", "A1-sign-up", "02-sign-up", "Sign up, every field valid", signup()),
    ("A", "A1-sign-up", "03-email-taken", "Email already has an account", signup(err='This email already has an account. <a class="btn-link" href="#">Log in instead?</a>')),
    ("A", "A1-sign-up", "04-short-password", "Password too short", signup(pwv="linen", rule_ok=False, pw_err=True)),
    ("A", "A1-sign-up", "05-creating", "Creating the account", signup(btn="Creating account…", loading=True)),
    ("A", "A1-sign-up", "06-server-error", "Couldn't create the account, values kept", signup(form_err="We couldn't create your account. Try again.")),
    # A2 log in
    ("A", "A2-log-in", "01-log-in", "Log in", login()),
    ("A", "A2-log-in", "02-wrong-details", "Wrong email or password", login(err="Email or password is incorrect.")),
    ("A", "A2-log-in", "03-too-many", "Too many attempts, wait a minute", login(err="Too many attempts. Try again in 1 minute.", locked=True)),
    # A3 reset
    ("A", "A3-reset-password", "01-forgot", "Forgot password", forgot()),
    ("A", "A3-reset-password", "02-link-sent", "Link sent (same message for any email)", sent()),
    ("A", "A3-reset-password", "03-new-password", "Set a new password", newpw()),
    ("A", "A3-reset-password", "04-mismatch", "Passwords don't match", newpw(True)),
    ("A", "A3-reset-password", "05-link-expired", "Link expired or already used", expired_link()),
    ("A", "A3-reset-password", "06-home", "Logged in on Home: Password updated", home(over=toast("Password updated"))),
    # A4 session expired
    ("A", "A4-session-expired", "01-logged-out", "Logged out for security", err_page("lock", "You've been logged out for security.", "Log in again and you'll come back to this page. Your draft is kept.", '<a class="btn btn-primary" href="#">Log in again</a>')),
    ("A", "A4-session-expired", "02-back-with-draft", "Back on the same thread, draft kept",
     inbox(inbox_list(), thread("Engraving on the planter", tmsgs(T_ENGRAVE) + WHY, TAKEN, composer(REPLY_1, suggest=False)), over=toast("Welcome back. Your draft is kept"))),
    # A5 log out
    ("A", "A5-log-out", "01-account-menu", "Owner menu open", home(over=ACCOUNT_MENU)),
    ("A", "A5-log-out", "02-logged-out", "Back on Log in", login(note="You're logged out.")),

    # B1 brand
    ("B", "B1-brand", "01-brand", "Step 1 · Brand details", wizard(0, "Tell us about your brand", "Shoppers see this in the chat, and handoff emails use your support address.", brand_fields(), wfoot(back=False))),
    ("B", "B1-brand", "02-errors", "Website and logo errors", wizard(0, "Tell us about your brand", "Shoppers see this in the chat, and handoff emails use your support address.", brand_fields(True, True), wfoot(back=False, disabled=True))),
    # B2 policies
    ("B", "B2-policies", "01-paste", "Paste text, coverage updates live",
     wizard(1, "Add your policies", "Paste them, import them from your store, or upload a PDF. Shoppers only get answers from what you add here.", seg("Paste text") + paste_boxes(), wfoot(skip="Skip for now"), coverage(["Returns", "Refunds", "Shipping"]))),
    ("B", "B2-policies", "02-importing", "Import from store: reading pages",
     wizard(1, "Add your policies", "Paste them, import them from your store, or upload a PDF.", seg("Import from store") + import_card("loading"), wfoot(skip="Skip for now", disabled=True), coverage([]))),
    ("B", "B2-policies", "03-imported", "Import done, one page not found",
     wizard(1, "Add your policies", "Paste them, import them from your store, or upload a PDF.", seg("Import from store") + import_card("done"), wfoot(skip="Skip for now"),
            coverage(["Returns", "Refunds", "Shipping", "Cancellation", "Contact"], {t: "Store import" for t in TOPICS}))),
    ("B", "B2-policies", "04-import-blocked", "Import blocked, switched to paste",
     wizard(1, "Add your policies", "Paste them, import them from your store, or upload a PDF.",
            f'<div class="form-error">We couldn\'t read your store\'s policy pages. Paste them instead.</div>' + seg("Paste text") + paste_boxes(()), wfoot(skip="Skip for now", disabled=True), coverage([]))),
    ("B", "B2-policies", "05-upload", "Upload a PDF",
     wizard(1, "Add your policies", "Paste them, import them from your store, or upload a PDF.", seg("Upload PDF") + drop(), wfoot(skip="Skip for now", disabled=True), coverage([]))),
    ("B", "B2-policies", "06-scanned-pdf", "Scanned PDF has no text",
     wizard(1, "Add your policies", "Paste them, import them from your store, or upload a PDF.", seg("Upload PDF") + drop("This PDF has no searchable text. Paste the text instead."), wfoot(skip="Skip for now", disabled=True), coverage([]))),
    ("B", "B2-policies", "07-missing-topic", "Answer a missing topic",
     wizard(1, "Add your policies", "Paste them, import them from your store, or upload a PDF.", seg("Import from store") + import_card("done"), wfoot(skip="Skip for now"),
            coverage(["Returns", "Refunds", "Shipping", "Cancellation", "Contact"], {t: "Store import" for t in TOPICS}),
            over=dialog("Answer 1 missing topic", "A short answer is enough. You can edit it later in Knowledge.", '<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary">Save answer</button>',
                        field("How many days does a customer have to request an exchange?", "30 days from delivery")
                        + field("Can they exchange sale items?", ctl='<div class="seg"><button>Yes</button><button class="is-active">No</button></div>')))),
    ("B", "B2-policies", "08-saving", "All six topics covered, saving",
     wizard(1, "Add your policies", "Paste them, import them from your store, or upload a PDF.", seg("Import from store") + import_card("done"), wfoot("Saving policies…", loading=True), coverage(TOPICS, {t: "Store import" for t in TOPICS}))),
    # B3 test
    ("B", "B3-test", "01-suggested", "Test with questions from your policies",
     wizard(2, "Try it like a shopper", "These questions come from your own policies. Nothing here reaches real shoppers.", test_widget(chips=SUGGEST, height=420), wfoot("Looks good", disabled=True).replace(f'{ic("back")} Back', f'{ic("back")} Fix a policy'))),
    ("B", "B3-test", "02-answered", "Answered: Looks good is ready",
     wizard(2, "Try it like a shopper", "These questions come from your own policies. Nothing here reaches real shoppers.", test_widget(Q_MUG + A_MUG, FOLLOW, height=420), wfoot("Looks good").replace(f'{ic("back")} Back', f'{ic("back")} Fix a policy'))),
    ("B", "B3-test", "03-model-error", "The test bot didn't respond",
     wizard(2, "Try it like a shopper", "These questions come from your own policies. Nothing here reaches real shoppers.", test_widget(Q_MUG + MODEL_ERR, height=420), wfoot("Looks good", disabled=True).replace(f'{ic("back")} Back', f'{ic("back")} Fix a policy'))),
    # B4 install and go live
    ("B", "B4-install-go-live", "01-snippet", "Copy the snippet",
     wizard(3, "Add the chat to your store", "One line of code. Paste it once and the chat appears on every page.", snippet() + SHOPIFY_STEPS, wfoot("Check installation", skip="I'll do it later"))),
    ("B", "B4-install-go-live", "02-checking", "Copied, checking the store",
     wizard(3, "Add the chat to your store", "One line of code. Paste it once and the chat appears on every page.", snippet(True) + SHOPIFY_STEPS, wfoot("Checking…", skip="I'll do it later", loading=True))),
    ("B", "B4-install-go-live", "03-not-detected", "Not detected, with the checklist",
     wizard(3, "Add the chat to your store", "One line of code. Paste it once and the chat appears on every page.", snippet(True) + result(False), wfoot("Check again", skip="I'll do it later"))),
    ("B", "B4-install-go-live", "04-detected", "Detected, ready to go live",
     wizard(3, "Add the chat to your store", "One line of code. Paste it once and the chat appears on every page.", result(True) + GO_LIVE, wfoot("Finish setup"))),
    ("B", "B4-install-go-live", "05-confirm", "Go live? confirmation",
     wizard(3, "Add the chat to your store", "One line of code. Paste it once and the chat appears on every page.", result(True) + GO_LIVE, wfoot("Finish setup"),
            over=dialog(f"Go live on {SITE}?", "Shoppers will start getting answers from your policies. You can pause any time.", '<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary">Go live</button>'))),
    ("B", "B4-install-go-live", "06-live", "You're live",
     f'<div class="wiz"><div class="success" style="width:720px;margin-top:80px"><span class="burst">{MARK_USE}</span><h2>You\'re live</h2><p>Shoppers on {SITE} now get answers from your policies. Anything the bot can\'t answer comes to your Inbox.</p>'
     f'<div class="btn-row"><a class="btn btn-primary" href="#">Open Home</a><a class="btn btn-outline" href="#">Visit your store</a></div></div></div>'),
    # B5 leave and resume
    ("B", "B5-resume-setup", "01-home-unfinished", "Saved and exited: Home with the checklist", home("Not live", banner("setup"), setup_done=2)),
    ("B", "B5-resume-setup", "02-back-on-step", "Back on the step, earlier steps ticked",
     wizard(2, "Try it like a shopper", "These questions come from your own policies. Nothing here reaches real shoppers.", test_widget(chips=SUGGEST, height=420), wfoot("Looks good", disabled=True).replace(f'{ic("back")} Back', f'{ic("back")} Fix a policy'))),
    ("B", "B5-resume-setup", "03-install-later", "Finished with I'll do it later: install banner", home("Live", banner("install"), empty=True)),

    # C1 home
    ("C", "C1-home", "01-live", "Home, live with conversations", home()),
    ("C", "C1-home", "02-empty", "Home, live but no conversations yet", home(empty=True)),
    ("C", "C1-home", "03-coverage-gap", "Home with a coverage gap", home(bnr=banner("gap"))),
    ("C", "C1-home", "04-paused", "Home while paused", home("Paused", banner("paused"))),
    ("C", "C1-home", "05-limit-80", "80% of today's chats used", home(bnr=banner("limit80"))),
    ("C", "C1-home", "06-limit-reached", "Daily chat limit reached", home(bnr=banner("limit"))),
    # C2 answer a handoff
    ("C", "C2-answer-handoff", "01-open", "Needs you: open the conversation", inbox(inbox_list(), ENGRAVE_THREAD)),
    ("C", "C2-answer-handoff", "02-taken-over", "Taken over, suggestion in the reply", inbox(inbox_list(), thread("Engraving on the planter", tmsgs(T_ENGRAVE) + WHY, TAKEN, composer(REPLY_1, suggest=False)))),
    ("C", "C2-answer-handoff", "03-sent", "Reply sent", inbox(inbox_list(), thread("Engraving on the planter", tmsgs(T_ENGRAVE + [("team", "10:46", REPLY_1)]), TAKEN, composer(suggest=False)), over=toast("Reply sent"))),
    ("C", "C2-answer-handoff", "04-send-failed", "Send failed, reply kept", inbox(inbox_list(), thread("Engraving on the planter", tmsgs(T_ENGRAVE + [("failed", "10:46", REPLY_1)]), TAKEN, composer(suggest=False)))),
    ("C", "C2-answer-handoff", "05-resolved", "Resolved, with Undo",
     inbox(inbox_list(rows=ROWS[1:], count=2), thread("Order #1051 hasn't moved in 5 days", tmsgs([("shopper", "10:15", "My order #1051 hasn't moved in 5 days. Can someone check?"),
           ("bot", "10:15", "I can't see tracking for that order, so I've passed this to the team.")]), TAKE, composer(suggest=False), meta=("ravi@example.com", "Order #1051", "Waiting 26 min")), over=toast("Resolved", "Undo"), count=2)),
    ("C", "C2-answer-handoff", "06-source", "Source opened in a drawer", inbox(inbox_list(), ENGRAVE_THREAD,
     over=drawer("Product care", '<span class="label-mono">Section 2 · Personalisation</span><blockquote class="quote">We don\'t currently offer engraving or custom printing on any product.</blockquote>'
                 f'<span class="field-msg">{ic("file")}care-guide.pdf · v1 · updated 14 Sep</span>', '<a class="btn btn-outline btn-sm" href="#">Open in Knowledge</a>'))),
    ("C", "C2-answer-handoff", "07-search", "Search by email, order or text", inbox(inbox_list(rows=[ROWS[1]], search="1051"), thread("Order #1051 hasn't moved in 5 days",
     tmsgs([("shopper", "10:15", "My order #1051 hasn't moved in 5 days. Can someone check?")]), TAKE, composer(suggest=False), meta=("ravi@example.com", "Order #1051", "Waiting 26 min")))),
    ("C", "C2-answer-handoff", "08-all-caught-up", "Nothing needs you", inbox(inbox_list(rows=[], count=0), f'<div class="thread"><div class="empty" style="margin:auto"><span class="art">{ic("check")}</span><h3>You\'re all caught up</h3><p>Pick a conversation from Bot handled or Resolved to read it.</p></div></div>', count=0)),
    # C3 two people
    ("C", "C3-someone-else-replying", "01-locked", "Priya is replying", inbox(inbox_list(), thread("Engraving on the planter", tmsgs(T_ENGRAVE) + WHY, TAKEN, composer(locked=True)))),
    ("C", "C3-someone-else-replying", "02-take-over-anyway", "Take over anyway? confirmation", inbox(inbox_list(), thread("Engraving on the planter", tmsgs(T_ENGRAVE) + WHY, TAKEN, composer(locked=True)),
     over=dialog("Take over from Priya?", "Priya's unsent draft is kept for her. You'll be the one replying to Sam.", '<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary">Take over</button>'))),
    # C4 review bot handled
    ("C", "C4-review-bot-answers", "01-bot-handled", "Read a bot-handled conversation", inbox(inbox_list("Bot handled", BOT_ROWS, sel=1), thread("Chipped mug return",
     tmsgs([("shopper", "09:02", "My mug arrived chipped, can I return it?"), ("bot", "09:02", "Sorry about that. Damaged items can be returned for free within 30 days of delivery. Send a photo and we'll email a prepaid label.")])
     + f'<div class="chk-sources"><span class="label-mono" style="align-self:center">Answered from</span><button>{ic("file")}Returns and refunds · §4</button></div>',
     '<button class="btn btn-outline btn-sm">Take over</button>', meta=("jordan@example.com", "Order #1039", "Resolved by the bot")))),
    # C5 reopen
    ("C", "C5-reopen", "01-resolved", "A resolved conversation with Reopen", inbox(inbox_list("Resolved", RES_ROWS, sel=0), thread("Colour change after ordering",
     tmsgs([("shopper", "Yesterday", "Can I change the colour after ordering?"), ("team", "Yesterday", "Yes, I've changed it to sage for you.")]), '<button class="btn btn-outline btn-sm">Reopen</button>', meta=("tom@example.com", "Order #1044", "Resolved yesterday")))),
    ("C", "C5-reopen", "02-reopened", "Reopened, back in Needs you", inbox(inbox_list(rows=[RES_ROWS[0][:4] + ("needs", "Needs you")] + ROWS, count=4), thread("Colour change after ordering",
     tmsgs([("shopper", "Yesterday", "Can I change the colour after ordering?"), ("team", "Yesterday", "Yes, I've changed it to sage for you.")]), TAKEN, composer(suggest=False), meta=("tom@example.com", "Order #1044", "Reopened just now")), over=toast("Reopened"), count=4)),

    # D1 add
    ("D", "D1-add-policy", "01-policies", "Policies", knowledge("Policies", ptable())),
    ("D", "D1-add-policy", "02-add-dialog", "Add a policy: paste", knowledge("Policies", ptable(), over=add_policy_dialog())),
    ("D", "D1-add-policy", "03-ingesting", "Added, reading it", knowledge("Policies", ptable([("Exchanges", "Pasted", "working", "Ingesting", "Just now")] + POLICY_ROWS), over=toast("Policy added"))),
    ("D", "D1-add-policy", "04-failed", "Couldn't read it: live version untouched",
     knowledge("Policies", ptable([("Size guide", "PDF", "failed", "Failed", "Just now")] + POLICY_ROWS, failed="Size guide: this PDF has no searchable text. Paste the text instead. Nothing live was changed."))),
    # D2 edit / replace
    ("D", "D2-edit-policy", "01-editor", "Edit a policy", console("Knowledge", head("Knowledge · Returns and refunds", "Returns and refunds", "v3 · live · updated 12 Nov") + EDITOR)),
    ("D", "D2-edit-policy", "02-leave-unsaved", "Leave without saving?", console("Knowledge", head("Knowledge · Returns and refunds", "Returns and refunds", "v3 · live · updated 12 Nov") + EDITOR,
     over=dialog("Leave without saving?", "Your changes to Returns and refunds will be lost.", '<button class="btn btn-ghost">Stay</button><button class="btn btn-primary">Leave</button>'))),
    ("D", "D2-edit-policy", "03-saved", "Saved as v4", knowledge("Policies", ptable([("Returns and refunds", "Pasted", "live", "Live · v4", "Just now")] + POLICY_ROWS[1:]), over=toast("Saved as v4"))),
    ("D", "D2-edit-policy", "04-replace", "Replace with a new PDF", knowledge("Policies", ptable(), over=dialog("Replace Product care", "The new file becomes v2 once it's read. v1 stays live until then.",
     '<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary">Replace</button>', seg("Upload PDF") + drop(), wide=True))),
    # D3 versions
    ("D", "D3-restore-version", "01-history", "Version history", knowledge("Policies", ptable(), over=drawer("Version history · Returns and refunds", VERSIONS))),
    ("D", "D3-restore-version", "02-confirm", "Restore v2? confirmation", knowledge("Policies", ptable(), over=dialog("Restore v2?", "v2 becomes the live version. v3 is kept in history.", '<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary">Restore v2</button>'))),
    ("D", "D3-restore-version", "03-restored", "Restored", knowledge("Policies", ptable([("Returns and refunds", "Store import", "live", "Live · v2", "Just now")] + POLICY_ROWS[1:]), over=toast("v2 restored", "Undo"))),
    # D4 delete
    ("D", "D4-delete-policy", "01-row-menu", "Row menu", knowledge("Policies", ptable(), over=ROW_MENU)),
    ("D", "D4-delete-policy", "02-confirm", "Delete? confirmation", knowledge("Policies", ptable(), over=dialog("Delete Product care?", "Shoppers will stop getting answers from this policy. You can undo for 10 seconds.",
     '<button class="btn btn-ghost">Cancel</button><button class="btn btn-danger">Delete policy</button>'))),
    ("D", "D4-delete-policy", "03-undo", "Deleted, Undo for 10 seconds", knowledge("Policies", ptable(POLICY_ROWS[:4]), over=toast("Policy deleted", "Undo", timer=True))),
    # D5 coverage
    ("D", "D5-coverage-gap", "01-coverage", "Coverage: one topic missing", knowledge("Coverage", cov_table(), bnr=banner("gap"))),
    ("D", "D5-coverage-gap", "02-add-answer", "Add an answer for Exchange", knowledge("Coverage", cov_table(), over=answer_dialog("Exchange: what's your exchange policy?", "Shoppers asked about exchanges 9 times this month",
     "Unworn items can be exchanged for a different size or colour within 30 days of delivery.", "Returns and refunds"))),
    ("D", "D5-coverage-gap", "03-covered", "All six covered", knowledge("Coverage", cov_table().replace('<span class="badge badge-needs">Missing</span>', '<span class="badge badge-live">Covered</span>')
     .replace("Shoppers asking this are sent to you", "Returns and refunds").replace('<button class="btn btn-outline btn-sm">Add answer</button>', ""), over=toast("Answer added"))),
    # D6 unanswered
    ("D", "D6-unanswered", "01-list", "Unanswered questions", knowledge("Unanswered", un_table())),
    ("D", "D6-unanswered", "02-add-answer", "Add an answer", knowledge("Unanswered", un_table(), over=answer_dialog("Do you offer gift wrapping?", "Asked 12 times · last asked today",
     "Yes. Add gift wrapping at checkout for $6; we include a handwritten card."))),
    ("D", "D6-unanswered", "03-added", "Answer added, question gone", knowledge("Unanswered", un_table(UNANSWERED[1:]), over=toast("Answer added"))),
    ("D", "D6-unanswered", "04-dismissed", "Dismissed as out of scope", knowledge("Unanswered", un_table(UNANSWERED[1:2]), over=toast("Dismissed", "Undo"))),

    # E1 test
    ("E", "E1-test-and-fix", "01-start", "Test page with suggested questions", test_page(test_widget(chips=SUGGEST))),
    ("E", "E1-test-and-fix", "02-answer-retrieved", "Answer and the text it used", test_page(test_widget(Q_MUG + A_MUG, FOLLOW), RETRIEVED)),
    ("E", "E1-test-and-fix", "03-model-error", "Test bot didn't respond", test_page(test_widget(Q_MUG + MODEL_ERR))),
    ("E", "E1-test-and-fix", "04-new-conversation", "New conversation: cleared", test_page(test_widget(chips=SUGGEST), over=toast("New conversation started"))),
    # E2 install later
    ("E", "E2-install-check", "01-install", "Install page", install_page('<button class="btn btn-primary" style="justify-self:start">Check installation</button>')),
    ("E", "E2-install-check", "02-not-detected", "Not detected", install_page(result(False))),
    ("E", "E2-install-check", "03-detected", "Detected, offer to go live", install_page(result(True), GO_LIVE)),
    # E3 order checks, approved by Resolv in the ops console (O4.1)
    ("E", "E3-order-checks", "01-ready", "Order checks: ready to request", settings("Connections", conn("ok") + alerts() + order_checks("ready"))),
    ("E", "E3-order-checks", "02-missing", "Something missing: request disabled", settings("Connections", conn("ok") + alerts(False) + order_checks("missing"))),
    ("E", "E3-order-checks", "03-waiting", "Requested: waiting for Resolv", settings("Connections", conn("ok") + alerts() + order_checks("waiting"), over=toast("Request sent to Resolv"))),
    ("E", "E3-order-checks", "04-on", "Approved: order checks on", settings("Connections", conn("ok") + alerts() + order_checks("on"))),
    ("E", "E3-order-checks", "05-declined", "Declined, with Resolv's reason", settings("Connections", conn("ok") + alerts() + order_checks("declined"))),
    ("E", "E3-order-checks", "06-turn-off", "Turn off order checks? confirmation", settings("Connections", conn("ok") + alerts() + order_checks("on"),
     over=dialog("Turn off order checks?", "Shoppers stop being offered a code. Answers from your policies keep working.", '<button class="btn btn-ghost">Cancel</button><button class="btn btn-danger">Turn off</button>'))),

    # F1 brand and widget
    ("F", "F1-brand-widget", "01-settings", "Brand & widget with live preview", settings("Brand &amp; widget", brand_settings())),
    ("F", "F1-brand-widget", "02-unsaved", "Unsaved changes", settings("Brand &amp; widget", brand_settings("Hi! Ask us anything about your order."), savebar=True)),
    ("F", "F1-brand-widget", "03-low-contrast", "Colour too light", settings("Brand &amp; widget", brand_settings(colour_err=True), savebar=True)),
    ("F", "F1-brand-widget", "04-leave", "Leave without saving?", settings("Brand &amp; widget", brand_settings("Hi! Ask us anything about your order."), savebar=True,
     over=dialog("Leave without saving?", "Your changes to Brand &amp; widget will be lost.", '<button class="btn btn-ghost">Stay</button><button class="btn btn-primary">Leave</button>'))),
    ("F", "F1-brand-widget", "05-saved", "Changes saved", settings("Brand &amp; widget", brand_settings("Hi! Ask us anything about your order."), over=toast("Changes saved"))),
    # F2 shopify
    ("F", "F2-shopify", "01-not-connected", "Shopify not connected", settings("Connections", conn("none") + alerts())),
    ("F", "F2-shopify", "02-connect", "Connect: store address", settings("Connections", conn("none") + alerts(), over=dialog("Connect Shopify", "We'll import your policy pages and let shoppers check orders in chat.",
     '<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary">Import policies</button>', field("Store address", SITE + ".myshopify.com")))),
    ("F", "F2-shopify", "03-connected", "Connected", settings("Connections", conn("ok") + alerts(), over=toast("4 policies imported"))),
    ("F", "F2-shopify", "04-sync-failed", "Sync failed: Reconnect", settings("Connections", conn("failed") + alerts())),
    ("F", "F2-shopify", "05-disconnect", "Disconnect? confirmation", settings("Connections", conn("ok") + alerts(), over=dialog("Disconnect Shopify?", "Imported policies stay in Knowledge. Shoppers can no longer check orders in chat.",
     '<button class="btn btn-ghost">Cancel</button><button class="btn btn-danger">Disconnect</button>'))),
    # F3 alerts
    ("F", "F3-email-alerts", "01-test-sent", "Test email sent", settings("Connections", conn("ok") + alerts(), over=toast(f"Test sent to care@{SITE}"))),
    ("F", "F3-email-alerts", "02-off", "Alerts turned off", settings("Connections", conn("ok") + alerts(False), over=toast("Alerts off", "Undo"))),
    # F4 password
    ("F", "F4-change-password", "01-account", "Account", account()),
    ("F", "F4-change-password", "02-wrong-current", "Change password: current is wrong", account(over=dialog("Change password", "", '<button class="btn btn-ghost">Cancel</button><button class="btn btn-primary">Update password</button>',
     field("Current password", ctl=pw("stonewar"), msg="That's not your current password.", error=True) + field("New password", ctl=pw("linen-soft-2026"))))),
    ("F", "F4-change-password", "03-updated", "Password updated", account(over=toast("Password updated"))),
    # F5 delete brand
    ("F", "F5-delete-brand", "01-typing", "Delete brand: name not matched yet", account(over=delete_dialog())),
    ("F", "F5-delete-brand", "02-matched", "Name matched, Delete enabled", account(over=delete_dialog("Juniper & Co."))),
    ("F", "F5-delete-brand", "03-deleted", "Deleted, back on Log in", login(note=f"{B} was deleted.")),

    # G1 pause
    ("G", "G1-pause-resume", "01-live", "Live, with the bot switch", home()),
    ("G", "G1-pause-resume", "02-confirm", "Pause the bot? confirmation", home(over=dialog("Pause the bot?", "Shoppers will see your support email instead of answers. You can resume any time.",
     '<button class="btn btn-ghost">Cancel</button><button class="btn btn-danger">Pause bot</button>'))),
    ("G", "G1-pause-resume", "03-paused", "Paused on every page", knowledge("Policies", ptable(), bnr=banner("paused")).replace('<span class="bot">Live</span>', '<span class="bot is-paused">Paused</span>')),
    ("G", "G1-pause-resume", "04-resumed", "Resumed", home(over=toast("The bot is answering again"))),
    ("G", "G1-pause-resume", "05-paused-by-resolv", "Paused by Resolv: reason, no Resume", home("Paused by Resolv", banner("resolv-paused"))),
    # G2 errors
    ("G", "G2-error-pages", "01-not-found", "Page not found", err_page("404", "We couldn't find that page.", "The link may be old, or the page was moved.", '<a class="btn btn-primary" href="#">Go to Home</a>', True)),
    ("G", "G2-error-pages", "02-server-error", "Something went wrong", err_page("500", "Something went wrong on our side.", "We've been notified. Your work is saved.", '<button class="btn btn-primary">Try again</button><a class="btn btn-outline" href="#">Go to Home</a>', True)),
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
        png = html[4:].split("|")[0] if html.startswith("REF:") else f"../../png/screens/2-brand-owner/{sid(folder, stem)}.png"
        link = html[4:].split("|")[1] if html.startswith("REF:") else f"{folder}/{stem}.html"
        cells.append(f'<figure class="cell"><a class="crop" href="{link}" style="background-image:url({png})"></a>'
                     f'<figcaption><span class="label-mono">{sid(folder, stem)}</span>{title}</figcaption></figure>')
    rows.append((cur, cells))
    secs = "".join(f'<section class="flow"><h2>{f.split("-", 1)[0]} · {f.split("-", 1)[1].replace("-", " ").capitalize()}</h2><div class="cells">{"".join(c)}</div></section>' for f, c in rows)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Resolv · Brand owner · {GROUPS[group]}</title>
<link rel="stylesheet" href="../../foundations/tokens.css"><link rel="stylesheet" href="../../components/base.css">
<style>
body {{ background: var(--canvas); }}
.board {{ padding: 56px; display: grid; gap: 40px; }}
.board > header h1 {{ font: 400 var(--t-h1)/1.1 var(--font-serif); color: var(--ink); }}
.board > header p {{ margin-top: var(--space-3); max-width: 760px; color: var(--ink-600); line-height: 1.55; }}
.flow h2 {{ font: 400 var(--t-h2)/1.2 var(--font-serif); color: var(--ink); margin-bottom: var(--space-4); }}
.cells {{ display: flex; flex-wrap: wrap; gap: var(--space-6); }}
.cell {{ margin: 0; display: grid; gap: var(--space-2); width: 432px; align-content: start; }}
.crop {{ display: block; width: 432px; height: 270px; border-radius: var(--r-sm); background-color: var(--paper); background-size: cover; background-position: top left; box-shadow: var(--shadow-1); }}
figcaption {{ display: flex; flex-direction: column; gap: 2px; font-size: 13px; color: var(--ink-800); line-height: 1.4; }}
</style></head><body><main class="board"><header><span class="eyebrow">v3 · Brand owner</span><h1>{GROUPS[group]}</h1>
<p>Each row is one workflow from brand-owner-workflows.docx, left to right. Click a screen to open the full page.</p></header>{secs}</main></body></html>
"""


def main():
    for g, folder, stem, title, html in S:
        if html.startswith("REF:"):
            continue
        (HERE / folder).mkdir(exist_ok=True)
        (HERE / folder / f"{stem}.html").write_text(page(f"{sid(folder, stem)} {title}", html), encoding="utf-8")
    for g in GROUPS:
        (HERE / f"{g}.html").write_text(board(g), encoding="utf-8")
    print(f"wrote {sum(1 for s in S if not s[4].startswith('REF:'))} screens + {len(GROUPS)} boards")
    if "--png" in sys.argv:
        from render import render
        out = V3 / "png" / "screens" / "2-brand-owner"
        only = [a for a in sys.argv[2:] if not a.startswith("--")]
        for g, folder, stem, title, html in S:
            if html.startswith("REF:") or (only and g not in only):
                continue
            ok = render(HERE / folder / f"{stem}.html", out / f"{sid(folder, stem)}.png", 1440, 900)
            if not ok:
                print("FAIL", sid(folder, stem))
        for g in GROUPS:
            if only and g not in only:
                continue
            n = len({s[1] for s in S if s[0] == g})
            cells = sum(1 for s in S if s[0] == g)
            h = 260 + n * 90 + sum(-(-sum(1 for s in S if s[1] == f) // 4) for f in {s[1] for s in S if s[0] == g}) * 340
            render(HERE / f"{g}.html", out / f"board-{g}.png", 1960, max(h, 900))
            print("board", g, cells, "screens")


if __name__ == "__main__":
    main()
