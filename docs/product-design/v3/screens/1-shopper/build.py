"""Builds every shopper screen: the sample store page with the Resolv widget in each state.

Run: python docs/product-design/v3/screens/1-shopper/build.py [--png]
Writes one HTML page per screen into its flow folder, plus index.html (the flow board).
With --png it also renders each page to png/screens/1-shopper/<flow>.<nn>-<name>.png and the board.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V3 = HERE.parents[1]
sys.path.insert(0, str(V3 / "components"))
sys.path.insert(0, str(V3))
from _icons import sprite, ic, MARK_USE  # noqa: E402

BRAND = "Juniper &amp; Co."
CSS = ["foundations/tokens.css", "components/base.css", "components/actions.css",
       "components/inputs.css", "components/chat.css", "screens/store.css"]

STORE = f"""  <div class="shop-bar">Free shipping on orders over $75 · 30-day returns</div>
  <nav class="shop-nav"><span class="shop-logo">{BRAND}</span><a href="#">Shop</a><a href="#">Kitchen</a><a href="#">Bedding</a><a href="#">Journal</a><span class="icons">{ic("search")}{ic("user")}{ic("store")}</span></nav>
  <section class="shop-hero"><div><h1>Linen that gets softer every wash</h1><p>Stonewashed bedding, table linen and throws, made in small batches and shipped from Portland.</p><span class="shop-cta">Shop bedding</span></div><div class="shop-img"></div></section>
  <div class="shop-row">
    <div class="shop-card"><div class="shop-img"></div><b>Stonewashed duvet cover</b><span>$189</span></div>
    <div class="shop-card"><div class="shop-img"></div><b>Linen napkins, set of 4</b><span>$42</span></div>
    <div class="shop-card"><div class="shop-img"></div><b>Waffle throw</b><span>$128</span></div>
    <div class="shop-card"><div class="shop-img"></div><b>Ceramic pour-over</b><span>$56</span></div>
  </div>"""

# ---------- widget parts ----------
BOT_AV = f'<span class="avatar sm">{MARK_USE}</span>'
PERSON_AV = '<span class="avatar sm person">M</span>'


def head(kind="bot", status="Answers from our policies"):
    if kind == "person":
        who = f'<span class="avatar person">M</span><div class="who"><b>Maya · {BRAND}</b><span>{status}</span></div>'
        cls = "w-head is-person"
    else:
        who = f'<span class="avatar">{MARK_USE}</span><div class="who"><b>{BRAND}</b><span>{status}</span></div>'
        cls = "w-head is-person" if kind == "offline" else "w-head"
    btns = (f'<button class="btn btn-ghost btn-icon btn-sm" aria-label="Minimise">{ic("min")}</button>'
            f'<button class="btn btn-ghost btn-icon btn-sm" aria-label="Close">{ic("x")}</button>')
    return f'<div class="{cls}">{who}{btns}</div>'


POWERED = f'<a class="powered" href="#"><span>Powered by</span>{MARK_USE}<b>resolv</b></a>'


def foot(text="", placeholder="Ask a question…", focus=False, disabled=False, attach="", count="", no_attach=False):
    if disabled:
        return (f'<div class="w-foot"><div class="chatbar is-disabled"><textarea rows="1" placeholder="{placeholder}" disabled></textarea>'
                f'<button class="send" aria-label="Send" disabled>{ic("send")}</button></div>{POWERED}</div>')
    cls = "chatbar is-focus" if (focus or text or attach) else "chatbar"
    send_off = "" if (text or attach) else " disabled"
    return (f'<div class="w-foot">{attach}<div class="{cls}"><textarea rows="1" placeholder="{placeholder}">{text}</textarea>'
            f'{count and f"<span class=\"count\">{count}</span>"}'
            f'<button class="btn btn-ghost btn-icon btn-sm" aria-label="Attach photo"{" disabled" if no_attach else ""}>{ic("clip")}</button>'
            f'<button class="send" aria-label="Send"{send_off}>{ic("send")}</button></div>{POWERED}</div>')


def shopper(text):
    return f'<div class="msg from-shopper"><div class="bubble">{text}</div></div>'


def bot(*paras):
    return f'<div class="msg from-bot">{BOT_AV}<div class="bubble">{"".join(paras)}</div></div>'


def person(*paras):
    return (f'<div class="msg from-person">{PERSON_AV}<div style="display:grid;gap:6px;min-width:0">'
            f'<span class="name">Maya · {BRAND}</span><div class="bubble">{"".join(paras)}</div></div></div>')


def chips(*labels, strong=None, other=True):
    out = "".join(f'<button class="chip{" is-strong" if l == strong else ""}">{l}</button>' for l in labels)
    if other:
        out += '<button class="chip is-else">Something else</button>'
    return f'<div class="followups">{out}</div>'


def notice(icon, html, done=False):
    return f'<div class="notice{" is-done" if done else ""}">{ic(icon)}<span>{html}</span></div>'


TYPING = f'<div class="msg from-bot">{BOT_AV}<div class="typing"><i></i><i></i><i></i></div></div>'
SPACER = '<div style="flex:1"></div>'
P = lambda t: f"<p>{t}</p>"  # noqa: E731

ASK = "My mug arrived chipped. Can I return it?"
ANSWER = bot(P("Sorry about that. Yes, damaged items can be returned for free within <strong>30 days of delivery</strong>."),
             "<ul><li>Send a clear photo of the damage</li><li>We'll email a prepaid return label</li>"
             "<li>Your refund goes back to the original payment within 5–7 business days</li></ul>",
             P("You don't need to send back the undamaged items from the same order."))
ANSWER_SHORT = bot(P("Sorry about that. Yes, damaged items can be returned for free within <strong>30 days of delivery</strong>. "
                     "Send a photo of the damage and we'll email a prepaid return label."))
ENGRAVE = "Can you engrave a name on the planter?"
NOT_COVERED = bot(P(f"I couldn't find anything about engraving in {BRAND}'s policies, so I won't guess."),
                  P("A person from the team can answer this."))
GREET = (f'<div class="greet"><h3>Hi, how can we help?</h3><p>Ask anything about your order, returns or shipping. '
         f"I'm {BRAND}'s assistant: I answer from the store's policies, and a person can take over any time.</p>"
         '<p class="fine">Chats are saved so the team can help you. <a href="#">Privacy policy</a></p></div>')
TOPICS = ["Where is my order?", "Return or exchange an item", "Shipping times and costs", "Talk to a person"]
TOPIC_CHIPS = '<div class="chips stacked">' + "".join(
    f'<button class="chip">{t} {ic("arrow", "icon icon-sm")}</button>' for t in TOPICS) + "</div>"


def code_boxes(digits, cur=None, wrong=False):
    cells = []
    for i in range(6):
        d = digits[i] if i < len(digits) else ""
        cells.append(f'<span{" class=\"is-cur\"" if i == cur else ""}>{d}</span>')
    return f'<div class="code-boxes{" is-wrong" if wrong else ""}">{"".join(cells)}</div>'


ORDER_ASK = bot(P("I can check that. First, what's your order number? It's in your confirmation email."))
ORDER_FORM = ('<div class="inline-form"><div class="field"><label class="field-label">Order number</label>'
              '<input class="control" value="#1048"><span class="field-msg">We\'ll email a 6-digit code to the address on this order, to check it\'s yours.</span></div>'
              '<div class="btn-row"><button class="btn btn-primary btn-sm">Send a code</button><button class="btn btn-ghost btn-sm">Back</button></div></div>')
SENT_CODE = notice("mail", "If order <b>#1048</b> has an email on file, a 6-digit code is on its way. It works for 10 minutes.")


def code_form(digits, cur, wrong=False):
    msg = (f'<span class="code-msg">{ic("alert")}That code doesn\'t match. Check the latest email and try again.</span>' if wrong else "")
    return (f'<div class="inline-form"><label class="field-label">Enter the code</label>{code_boxes(digits, cur, wrong)}{msg}'
            '<div class="btn-row"><button class="btn btn-primary btn-sm">Check code</button><button class="btn btn-ghost btn-sm">Send a new code</button></div></div>')


ORDER_CARD = ('<div class="order-card"><div class="head">Order #1048<span>Shipped</span></div>'
              '<div class="steps4"><i class="on"></i><i class="on"></i><i class="on"></i><i></i></div>'
              '<div class="row">Ceramic pour-over, Waffle throw<b>2 items</b></div>'
              '<div class="row">Shipped<b>Fri, Dec 19</b></div><div class="row">Expected delivery<b>Fri, Dec 26</b></div></div>')

ATTACH_BAD = (f'<div class="attach-row"><div class="attach"><button class="x" aria-label="Remove photo">{ic("x")}</button></div>'
              f'<span class="attach-note code-msg">{ic("alert")}This photo can\'t be sent. Use a JPG or PNG under 5 MB.</span></div>')
ATTACH_READY = (f'<div class="attach-row"><div class="attach"><button class="x" aria-label="Remove photo">{ic("x")}</button></div>'
                '<span class="attach-note">mug-rim.jpg · 2.4 MB</span></div>')
ATTACH_LOADING = ('<div class="attach-row"><div class="attach"><span class="bar"><i></i></span></div>'
                  '<span class="attach-note">Uploading…</span></div>')

# ---------- the screens ----------
# (flow folder, file stem, title, head html or None for the closed launcher, body html, foot html)
FLOWS = {
    "1.1-ask-and-answer": "1.1 Ask and get an answer",
    "1.2-handoff": "1.2 Talk to a person",
    "1.3-errors": "1.3 When something goes wrong",
    "1.4-photo": "1.4 Send a photo",
    "1.5-verify-order": "1.5 Check an order",
    "1.6-phone": "1.6 On a phone",
}
S = [
    ("1.1-ask-and-answer", "01-store-page", "Store page with the chat launcher", None, "", ""),
    ("1.1-ask-and-answer", "02-greeting", "Widget opens with a greeting and topics", head(),
     GREET + TOPIC_CHIPS + SPACER + notice("user", "Prefer a person? <b>Talk to the team</b> any time, we reply by email within a day."), foot()),
    ("1.1-ask-and-answer", "03-writing", "Shopper asks, Resolv is writing", head(), shopper(ASK) + TYPING, foot()),
    ("1.1-ask-and-answer", "04-streaming", "The answer appears as it's written", head(),
     shopper(ASK) + bot(P("Sorry about that. Yes, damaged items can be returned for free within <strong>30 days of delivery</strong>."),
                        "<ul><li>Send a clear photo of the damage</li><li>We'll email a prepaid ret<span class=\"caret\"></span></li></ul>"), foot()),
    ("1.1-ask-and-answer", "05-answer", "Answer from the policy, with follow-ups", head(),
     shopper(ASK) + ANSWER + chips("Start a return", "Can I get a replacement?"), foot()),
    ("1.1-ask-and-answer", "06-something-else", "Something else, mid-chat", head(),
     shopper(ASK) + ANSWER_SHORT + shopper("Something else")
     + bot(P("Sure. What else can I help with? Pick a topic or type your question."))
     + chips("Where is my order?", "Shipping times and costs", "Change or cancel an order", "Talk to a person", other=False),
     foot(placeholder="Type your question…", focus=True)),
    ("1.1-ask-and-answer", "07-returning", "Coming back later: the chat is still there", head(),
     '<div class="divider"><span>Earlier today</span></div>' + shopper(ASK) + ANSWER_SHORT
     + '<div class="divider"><span>Now</span></div>'
     + bot(P("Welcome back. Want to pick up where you left off?")) + chips("Start a return", "Where is my order?"), foot()),

    ("1.2-handoff", "01-not-covered", "Not in the policy, so Resolv won't guess", head(),
     shopper(ENGRAVE) + NOT_COVERED + chips("Talk to a person", strong="Talk to a person"), foot()),
    ("1.2-handoff", "02-handoff-form", "Where the team should reply", head(),
     shopper(ENGRAVE) + NOT_COVERED + shopper("Talk to a person")
     + bot(P("Sure. Where should the team reply if you close this chat?"))
     + ('<div class="inline-form"><div class="field"><label class="field-label">Your email</label><input class="control" value="sam@example.com">'
        '<span class="field-msg">So the team can reply if you close this.</span></div><div class="field"><label class="field-label">Order number '
        '<span class="opt">Optional</span></label><input class="control" placeholder="#1048"></div><div class="btn-row">'
        '<button class="btn btn-primary btn-sm">Send to the team</button><button class="btn btn-ghost btn-sm">Back</button></div></div>'), foot()),
    ("1.2-handoff", "03-sent", "Sent to the team, waiting for a reply", head(status="Waiting for the team"),
     shopper(ENGRAVE) + NOT_COVERED + shopper("Talk to a person")
     + notice("check", "<b>Sent to the team.</b> We usually reply within a day. We'll reply here, and by email to sam@example.com if you leave.", done=True),
     foot(placeholder="Add more details for the team…")),
    ("1.2-handoff", "04-person-joined", "A person joins and replies", head("person", "Replying now"),
     shopper(ENGRAVE) + notice("check", "<b>Sent to the team.</b> We'll reply here, and by email to sam@example.com if you leave.", done=True)
     + '<div class="divider"><span><span class="avatar person">M</span>Maya joined the chat</span></div>'
     + person(P("Hi Sam! We don't engrave yet, but our hand-painted name tags fit every planter. Want me to add one to your order?")),
     foot(text="Yes please, the large one")),
    ("1.2-handoff", "05-resolved", "Resolved, with a rating", head("person", "Usually replies within a day"),
     person(P("Hi Sam! We don't engrave yet, but our hand-painted name tags fit every planter. Want me to add one to your order?"))
     + shopper("Yes please, the large one")
     + person(P("Done. The large name tag is added to order #1048 at no extra cost. Anything else?"))
     + shopper("That's all, thank you!")
     + f'<div class="divider"><span>{ic("check", "icon icon-sm")}Maya marked this as resolved</span></div>'
     + f'<div class="rate"><span>How did we do?</span><div class="btn-row"><button class="btn btn-outline btn-sm">Helpful</button>'
       f'<button class="btn btn-outline btn-sm">Not helpful</button></div></div>'
     + '<div class="btn-row" style="justify-content:center"><button class="btn btn-ghost btn-sm">Start a new chat</button></div>', foot()),
    ("1.2-handoff", "06-reply-while-closed", "The team replies after the shopper closed the chat", "LAUNCHER",
     "Maya replied: Done. The large name tag is added to order #1048.", ""),

    ("1.3-errors", "01-message-failed", "A message didn't send", head(),
     shopper(ASK) + ANSWER_SHORT
     + '<div class="msg from-shopper is-failed"><div class="bubble">Is the large planter back in stock?</div></div>'
     + '<div class="failed-row">Not sent. <button class="btn btn-link">Try again</button></div>', foot()),
    ("1.3-errors", "02-answer-timeout", "The answer took too long", head(),
     shopper("Do you ship to Canada?")
     + notice("refresh", '<b>That took too long.</b> <button class="btn btn-link">Try again</button> or <button class="btn btn-link">talk to a person</button>.'),
     foot()),
    ("1.3-errors", "03-connection-lost", "The shopper's connection drops", head(),
     shopper(ASK) + ANSWER_SHORT + '<div class="msg from-shopper is-failed"><div class="bubble">Do I need the original box?</div></div>'
     + notice("alert", "<b>You're offline.</b> Your message is saved and sends when you're back."),
     foot(placeholder="Waiting for connection…", disabled=True)),
    ("1.3-errors", "04-paused-offline", "Chat is paused or support is offline", head("offline", "Offline"),
     '<div class="greet"><h3>Support is offline right now</h3><p>Our team will get back to you by email.</p></div>'
     + f'<div class="offline-card"><h4>Reach {BRAND}</h4><div class="contact"><span>{ic("mail")}care@juniperandco.com</span>'
       f'<span>{ic("clock")}Mon–Sat, 10:00–19:00</span></div><a class="btn btn-primary btn-sm" href="#">Email us</a></div>' + SPACER,
     f'<div class="w-foot is-offline">{POWERED}</div>'),
    ("1.3-errors", "05-too-fast", "Sending messages too quickly", head(),
     shopper("hello?") + shopper("anyone there") + shopper("hello")
     + notice("clock", "<b>You're sending messages quickly.</b> Wait a few seconds, then send again."),
     foot(placeholder="Wait a moment…", disabled=True)),
    ("1.3-errors", "06-busy", "Chat is busy (the brand's daily limit)", head("offline", "Busy"),
     '<div class="greet"><h3>Chat is busy right now</h3><p>We\'ve had a lot of questions today. Email the team and they\'ll reply.</p></div>'
     + f'<div class="offline-card"><h4>Reach {BRAND}</h4><div class="contact"><span>{ic("mail")}care@juniperandco.com</span>'
       f'<span>{ic("clock")}Mon–Sat, 10:00–19:00</span></div><a class="btn btn-primary btn-sm" href="#">Email us</a></div>' + SPACER,
     f'<div class="w-foot is-offline">{POWERED}</div>'),
    ("1.3-errors", "07-chat-ended", "The chat ended after a long break", head(),
     shopper(ASK) + ANSWER_SHORT + '<div class="divider"><span>Chat ended</span></div>'
     + notice("clock", "<b>This chat has ended</b> after 12 hours. Your messages are saved for the team.")
     + '<div class="btn-row" style="justify-content:center"><button class="btn btn-primary btn-sm">Start a new chat</button></div>',
     foot(placeholder="Start a new chat to keep asking", disabled=True)),
    ("1.3-errors", "08-too-long", "A message near the length limit", head(),
     bot(P("Sure. What else can I help with? Pick a topic or type your question.")),
     foot(text="I ordered the duvet cover in two sizes last month and then changed my mind about the colour, and the second parcel…", count="7,980 / 8,000")),

    ("1.4-photo", "01-photo-asked", "Resolv asks for a photo of the damage", head(),
     shopper(ASK) + ANSWER_SHORT + shopper("Start a return")
     + bot(P("To start a free return, add a clear photo of the damage. Tap the paperclip below, or drag a photo in.")), foot(focus=True)),
    ("1.4-photo", "02-photo-attached", "Photo attached, with a note", head(),
     shopper(ASK) + ANSWER_SHORT + shopper("Start a return")
     + bot(P("To start a free return, add a clear photo of the damage. Tap the paperclip below, or drag a photo in.")),
     foot(text="Here's the chip on the rim", attach=ATTACH_READY)),
    ("1.4-photo", "03-photo-sent", "Photo sent, team notified", head(),
     shopper("Start a return")
     + '<div class="msg from-shopper"><div class="sent-stack"><div class="photo"></div><div class="bubble">Here\'s the chip on the rim</div></div></div>'
     + bot(P("Thanks, the photo is attached to your request."))
     + notice("check", "<b>Photo received.</b> It's attached to your request. The team reviews it and replies here.", done=True)
     + chips("Where is my order?"), foot()),
    ("1.4-photo", "04-photo-rejected", "Photo is the wrong type or too big", head(),
     shopper("Start a return") + bot(P("To start a free return, add a clear photo of the damage. Tap the paperclip below, or drag a photo in.")),
     foot(attach=ATTACH_BAD)),
    ("1.4-photo", "05-photo-limit", "Five photos already sent", head(),
     '<div class="msg from-shopper"><div class="sent-stack"><div class="photo"></div><div class="bubble">Here are a few more angles</div></div></div>'
     + bot(P("Thanks, all five photos are attached to your request."))
     + notice("alert", "<b>Five photos is the limit for one chat.</b> If the team needs more, they'll ask."),
     foot(no_attach=True)),

    ("1.5-verify-order", "01-order-number", "Asks for the order number", head(),
     shopper("Where is my order?") + ORDER_ASK + ORDER_FORM, foot()),
    ("1.5-verify-order", "02-enter-code", "Shopper enters the emailed code", head(),
     shopper("Where is my order?") + ORDER_ASK + SENT_CODE + code_form("482", 3), foot()),
    ("1.5-verify-order", "03-wrong-code", "The code doesn't match", head(),
     shopper("Where is my order?") + ORDER_ASK + SENT_CODE + code_form("482915", None, wrong=True), foot()),
    ("1.5-verify-order", "04-verified", "Verified, order status shown", head(),
     shopper("Where is my order?") + notice("lock", "<b>Order verified.</b> You can ask about order #1048 in this chat.", done=True)
     + bot(P("Your order shipped on Friday and should arrive by <strong>Fri, Dec 26</strong>."), ORDER_CARD)
     + chips("Return an item"), foot()),
    ("1.5-verify-order", "05-code-expired", "Code expired or too many tries", head(),
     shopper("Where is my order?") + ORDER_ASK + SENT_CODE
     + f'<div class="inline-form"><span class="code-msg">{ic("alert")}This code has expired or had too many tries.</span>'
       '<div class="btn-row"><button class="btn btn-primary btn-sm">Send a new code</button><button class="btn btn-ghost btn-sm">Talk to a person</button></div></div>', foot()),
    ("1.5-verify-order", "06-too-many-codes", "Too many codes asked for", head(),
     shopper("Where is my order?") + ORDER_ASK
     + notice("clock", "<b>That's a lot of codes in one hour.</b> Try again later, or a person can help now.")
     + chips("Talk to a person", strong="Talk to a person"), foot()),
    ("1.5-verify-order", "07-checks-unavailable", "Order checks aren't set up for this store", head(),
     shopper("Where is my order?")
     + bot(P("I can't look up orders in this chat right now, so I won't guess about yours."), P("A person from the team can check it for you."))
     + chips("Talk to a person", strong="Talk to a person"), foot()),
    ("1.6-phone", "01-greeting", "Phone: full screen greeting", "PHONE", GREET + TOPIC_CHIPS, foot()),
    ("1.6-phone", "02-answer", "Phone: answer with follow-ups", "PHONE",
     shopper(ASK) + ANSWER + chips("Start a return", "Can I get a replacement?"), foot()),
    ("1.6-phone", "03-code-keypad", "Phone: entering the code with the number pad", "PHONE",
     shopper("Where is my order?") + SENT_CODE + code_form("48", 2), "KEYPAD"),
]


KEYPAD = '<div class="keypad">' + "".join(f"<span>{k}</span>" for k in "123456789") + '<span class="is-blank"></span><span>0</span><span class="is-blank">⌫</span></div>'


def page(flow, stem, title, hd, body, ft):
    css = "\n".join(f'<link rel="stylesheet" href="../../../{c}">' for c in CSS)
    if hd == "PHONE":
        kb = KEYPAD if ft == "KEYPAD" else ""
        ft = "" if ft == "KEYPAD" else ft
        phone_head = head().replace(f'<button class="btn btn-ghost btn-icon btn-sm" aria-label="Minimise">{ic("min")}</button>', "")
        dock = (f'<div class="phone-stage"><div class="phone"><div class="screen"><div class="status"><span>9:41</span><i></i><span>●●●</span></div>'
                f'<div class="widget">{phone_head}<div class="w-body">\n{body}\n</div>{ft}</div>{kb}</div></div></div>')
        num = f"{flow.split('-')[0]}.{stem[:2]}"
        return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>Resolv · {num} {title}</title>\n{css}\n</head>\n<body>\n'
                f'{sprite()}\n{dock}\n<script>document.querySelectorAll(".w-body").forEach(b => b.scrollTop = b.scrollHeight);</script>\n</body>\n</html>\n')
    if hd is None or hd == "LAUNCHER":
        nudge = "Questions? Ask us" if hd is None else body
        dot = "" if hd is None else '<span class="dot">1</span>'
        dock = f'<div class="dock"><div class="nudge">{nudge}</div><button class="launcher" aria-label="Open chat with {BRAND}">{MARK_USE}{dot}</button></div>'
    else:
        dock = f'<div class="dock"><div class="widget">{hd}<div class="w-body">\n{body}\n</div>{ft}</div></div>'
    num = f"{flow.split('-')[0]}.{stem[:2]}"
    return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>Resolv · {num} {title}</title>\n{css}\n</head>\n<body>\n'
            f'{sprite()}\n<div class="stage-1280">\n{STORE}\n  {dock}\n</div>\n'
            '<script>/* a real chat opens scrolled to the newest message */'
            'document.querySelectorAll(".w-body").forEach(b => b.scrollTop = b.scrollHeight);</script>\n</body>\n</html>\n')


def board():
    """One page per flow row: each screen's widget, cropped from the full page, left to right."""
    rows = []
    for flow, name in FLOWS.items():
        cells = []
        for f, stem, title, hd, *_ in S:
            if f != flow:
                continue
            num = f"{flow.split('-')[0]}.{stem[:2]}"
            crop = "is-phone" if hd == "PHONE" else ""
            cells.append(f'<figure class="cell {crop}"><a class="crop" href="{flow}/{stem}.html" style="background-image:url(../../png/screens/1-shopper/{flow.split('-')[0]}.{stem}.png)"></a>'
                         f'<figcaption><span class="label-mono">{num}</span>{title}</figcaption></figure>')
        rows.append(f'<section class="flow"><h2>{name}</h2><div class="cells">{"".join(cells)}</div></section>')
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Resolv · Shopper flows</title>
<link rel="stylesheet" href="../../foundations/tokens.css">
<link rel="stylesheet" href="../../components/base.css">
<style>
body {{ background: var(--canvas); }}
.board {{ padding: 56px; display: grid; gap: 48px; }}
.board > header h1 {{ font: 400 var(--t-h1)/1.1 var(--font-serif); color: var(--ink); }}
.board > header p {{ margin-top: var(--space-3); max-width: 760px; color: var(--ink-600); line-height: 1.55; }}
.flow h2 {{ font: 400 var(--t-h2)/1.2 var(--font-serif); color: var(--ink); margin-bottom: var(--space-5); }}
.cells {{ display: flex; flex-wrap: wrap; gap: var(--space-6); align-items: flex-start; }}
.cell {{ margin: 0; display: grid; gap: var(--space-3); width: 280px; }}
.crop {{ display: block; width: 280px; height: 476px; border-radius: var(--r-md); background-color: var(--paper); background-repeat: no-repeat; background-size: 896px 560px; background-position: -599px -67px; box-shadow: var(--shadow-1); }}
.is-phone .crop {{ width: 273px; height: 560px; border-radius: 34px; background-size: 420px 616px; background-position: -74px -28px; box-shadow: none; }}
.is-phone figcaption {{ display: grid; gap: 4px; font-size: 13px; color: var(--ink-800); line-height: 1.4; }}
</style>
</head>
<body>
<main class="board">
<header><span class="eyebrow">v3 · Shopper</span><h1>What a shopper sees</h1>
<p>The shopper only meets Resolv as the chat widget on the brand's own store. Each row is one flow, left to right. Every screen is a full page in its folder; these are the widget crops. Click one to open it.</p></header>
{"".join(rows)}
</main>
</body>
</html>
"""


def main():
    for flow, stem, *rest in S:
        (HERE / flow).mkdir(exist_ok=True)
        (HERE / flow / f"{stem}.html").write_text(page(flow, stem, *rest), encoding="utf-8")
    (HERE / "index.html").write_text(board(), encoding="utf-8")
    print(f"wrote {len(S)} screens + index.html")
    if "--png" in sys.argv:
        from render import render
        out = V3 / "png" / "screens" / "1-shopper"
        for flow, stem, *_ in S:
            num = flow.split("-")[0]
            w, h = (600, 880) if flow == "1.6-phone" else (1280, 800)
            ok = render(HERE / flow / f"{stem}.html", out / f"{num}.{stem}.png", w, h)
            print(("ok  " if ok else "FAIL") + f" {num}.{stem}")
        render(HERE / "index.html", out / "shopper-flows.png", 1980, 5750)


if __name__ == "__main__":
    main()
