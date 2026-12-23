"""Low-fidelity wireframes for the Resolv product design plan, written as SVG files."""
import sys
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

INK, GREY, LINE, SOFT, CANVAS = "#0F0F0F", "#6B7280", "#C9CDD3", "#E5E7EB", "#F4F5F7"
LIME, SKY, AMBER, RED, GREEN, BLUE = "#DCF58F", "#2BB6E6", "#F5A524", "#E5484D", "#30A46C", "#3E8EDE"
FONT = "Inter, Segoe UI, Helvetica, Arial, sans-serif"


class S:
    def __init__(self, w, h, title, subtitle=""):
        self.w, self.h, self.e = w, h, []
        self.rect(0, 0, w, h, fill="#FFFFFF", stroke="none", r=0)
        self.text(32, 42, title, 22, 700)
        if subtitle:
            self.text(32, 66, subtitle, 13, 400, GREY)

    # primitives -------------------------------------------------------------------------
    def rect(self, x, y, w, h, fill="#FFFFFF", stroke=LINE, r=8, dash=False, sw=1):
        d = ' stroke-dasharray="5 4"' if dash else ""
        self.e.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def text(self, x, y, t, size=13, weight=400, fill=INK, anchor="start"):
        self.e.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(t)}</text>')

    @staticmethod
    def split(t, width, size):
        per = max(8, int(width / (size * 0.56)))
        out, line = [], ""
        for w in t.split():
            if len(line) + len(w) + 1 > per and line:
                out.append(line); line = w
            else:
                line = (line + " " + w).strip()
        if line:
            out.append(line)
        return out

    def wrap(self, x, y, t, width, size=12, fill=INK, weight=400, lh=None):
        lh = lh or int(size * 1.45)
        rows = self.split(t, width, size)
        for n, row in enumerate(rows):
            self.text(x, y + n * lh, row, size, weight, fill)
        return y + len(rows) * lh

    def bars(self, x, y, w, n=3, gap=14, last=0.6):
        for i in range(n):
            ww = w * (last if i == n - 1 else 1)
            self.rect(x, y + i * gap, ww, 7, fill=SOFT, stroke="none", r=3)

    def circle(self, cx, cy, r, fill=SOFT, stroke="none", sw=1):
        self.e.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def line(self, x1, y1, x2, y2, stroke=LINE, sw=1, dash=False):
        d = ' stroke-dasharray="5 4"' if dash else ""
        self.e.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    # components -------------------------------------------------------------------------
    def btn(self, x, y, label, kind="primary", w=None, h=30):
        w = w or int(len(label) * 7.2 + 34)
        fill, stroke, color = {"primary": (SKY, SKY, "#FFFFFF"), "ink": (INK, INK, "#FFFFFF"),
                               "lime": (LIME, LIME, INK), "ghost": ("#FFFFFF", INK, INK),
                               "danger": ("#FFFFFF", RED, RED), "soft": (SOFT, SOFT, INK)}[kind]
        self.rect(x, y, w, h, fill, stroke, r=h / 2)
        self.text(x + w / 2, y + h / 2 + 4.5, label, 12, 600, color, "middle")
        return x + w

    def chip(self, x, y, label, tone=GREY):
        w = int(len(label) * 6.6 + 26)
        self.rect(x, y, w, 20, fill="#FFFFFF", stroke=SOFT, r=10)
        self.circle(x + 10, y + 10, 3.5, fill=tone)
        self.text(x + 18, y + 14, label, 11, 500, INK)
        return x + w

    def field(self, x, y, w, label, value="", h=32, error=None):
        self.text(x, y, label, 11, 600, GREY)
        self.rect(x, y + 6, w, h, stroke=RED if error else LINE, r=6)
        if value:
            self.text(x + 10, y + 6 + h / 2 + 4, value, 12, 400, GREY)
        if error:
            self.text(x, y + h + 20, error, 11, 500, RED)
        return y + h + (34 if error else 22)

    def band(self, x, y, w, label, tone):
        self.rect(x, y, w, 22, fill=tone + "22", stroke="none", r=6)
        self.text(x + 10, y + 15, label, 11, 600, tone)

    def card(self, x, y, w, h, fill="#FFFFFF"):
        self.rect(x, y, w, h, fill=fill, stroke=SOFT, r=14)

    def note(self, x, y, w, t, tone=AMBER, head="Error / rollback"):
        h = 30 + len(self.split(t, w - 20, 11)) * 16
        self.rect(x, y, w, h, fill=tone + "18", stroke=tone, r=8, dash=True)
        self.text(x + 10, y + 18, head, 10, 700, tone)
        self.wrap(x + 10, y + 34, t, w - 20, 11, INK)
        return y + h

    def arrow(self, x1, y1, x2, y2, label="", color=GREY, dash=False, lx=None, ly=None):
        self.line(x1, y1, x2, y2, color, 1.6, dash)
        import math
        a = math.atan2(y2 - y1, x2 - x1)
        p1 = (x2 - 9 * math.cos(a - 0.45), y2 - 9 * math.sin(a - 0.45))
        p2 = (x2 - 9 * math.cos(a + 0.45), y2 - 9 * math.sin(a + 0.45))
        self.e.append(f'<polygon points="{x2},{y2} {p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}" fill="{color}"/>')
        if label:
            self.text(lx if lx is not None else (x1 + x2) / 2, ly if ly is not None else (y1 + y2) / 2 - 6,
                      label, 11, 600, color, "middle")

    def caption(self, x, y, n, t):
        self.circle(x + 11, y - 4, 11, fill=INK)
        self.text(x + 11, y + 0.5, str(n), 11, 700, "#FFFFFF", "middle")
        self.text(x + 30, y + 1, t, 14, 700)

    def browser(self, x, y, w, h, url="app.resolv.ai"):
        self.rect(x, y, w, h, fill=CANVAS, stroke=LINE, r=12)
        self.rect(x, y, w, 30, fill="#FFFFFF", stroke=LINE, r=12)
        self.rect(x + 1, y + 18, w - 2, 12, fill="#FFFFFF", stroke="none", r=0)
        for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
            self.circle(x + 16 + i * 14, y + 15, 4.5, fill=c)
        self.rect(x + 70, y + 7, min(320, w - 90), 16, fill=CANVAS, stroke="none", r=8)
        self.text(x + 80, y + 19, url, 10, 400, GREY)

    def phone(self, x, y, w=280, h=520, brand="Mamaearth Support"):
        self.rect(x, y, w, h, fill="#FFFFFF", stroke=LINE, r=18, sw=1.4)
        self.rect(x, y, w, 52, fill=INK, stroke="none", r=18)
        self.rect(x, y + 34, w, 18, fill=INK, stroke="none", r=0)
        self.circle(x + 26, y + 26, 12, fill=LIME)
        self.text(x + 46, y + 23, brand, 12, 700, "#FFFFFF")
        self.text(x + 46, y + 38, "Usually replies instantly", 10, 400, "#BFC3C9")
        self.text(x + w - 22, y + 30, "×", 16, 400, "#FFFFFF", "middle")
        self.rect(x + 12, y + h - 50, w - 70, 36, stroke=LINE, r=18)
        self.text(x + 26, y + h - 27, "Type your question…", 11, 400, GREY)
        self.circle(x + w - 34, y + h - 32, 17, fill=SKY)
        self.text(x + w - 34, y + h - 27, "➤", 12, 700, "#FFFFFF", "middle")

    def bubble(self, x, y, w, t, mine=False, h=None):
        h = h or 14 + len(self.split(t, w - 18, 11)) * 15
        self.rect(x, y, w, h, fill=INK if mine else CANVAS, stroke="none", r=12)
        self.wrap(x + 10, y + 18, t, w - 18, 11, "#FFFFFF" if mine else INK)
        return y + h

    def sidebar(self, x, y, h, active="Home"):
        self.rect(x, y, 190, h, fill="#FFFFFF", stroke=SOFT, r=14)
        self.text(x + 18, y + 34, "resolv", 18, 800)
        self.circle(x + 86, y + 30, 3.5, fill=SKY)
        items = ["Home", "Inbox", "Knowledge", "Test", "Install", "Settings"]
        for i, it in enumerate(items):
            iy = y + 62 + i * 38
            if it == active:
                self.rect(x + 10, iy, 170, 30, fill=LIME, stroke="none", r=15)
            self.rect(x + 22, iy + 9, 12, 12, fill="none", stroke=INK if it == active else GREY, r=3)
            self.text(x + 44, iy + 20, it, 12, 600 if it == active else 500, INK if it == active else GREY)
            if it == "Inbox":
                self.rect(x + 146, iy + 7, 24, 16, fill=AMBER, stroke="none", r=8)
                self.text(x + 158, iy + 19, "3", 10, 700, "#FFFFFF", "middle")
        self.text(x + 18, y + h - 70, "Help & docs", 11, 500, GREY)
        self.circle(x + 30, y + h - 30, 13, fill=SOFT)
        self.text(x + 50, y + h - 34, "Brand owner", 11, 600)
        self.text(x + 50, y + h - 20, "owner@brand.com", 10, 400, GREY)

    def save(self, name):
        body = "\n".join(self.e)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
               f'viewBox="0 0 {self.w} {self.h}">\n{body}\n</svg>\n')
        (OUT / name).write_text(svg, encoding="utf-8")


# 00 flow map ---------------------------------------------------------------------------
s = S(1500, 860, "Resolv — end-to-end flow map", "Three users, one loop: the bot answers from policy, people handle what it cannot, the team keeps it healthy.")
lanes = [("Shopper (brand's customer)", 100), ("Brand owner (Shopify merchant)", 360), ("Resolv team (dev + ops)", 640)]
for name, y in lanes:
    s.rect(24, y, 1452, 220 if y != 640 else 190, fill=CANVAS, stroke="none", r=16)
    s.text(44, y + 28, name, 14, 700, GREY)

def node(x, y, t, sub="", tone=INK, w=150):
    s.card(x, y, w, 62)
    s.rect(x, y, 5, 62, fill=tone, stroke="none", r=2)
    s.text(x + 16, y + 26, t, 12, 700)
    if sub:
        s.wrap(x + 16, y + 44, sub, w - 22, 10, GREY)

# shopper lane
node(50, 150, "Brand website", "launcher bubble")
node(240, 150, "Greeting", "3 suggested questions")
node(430, 150, "Ask", "type or tap")
node(620, 150, "Answer + Source", "clause chip", GREEN)
node(810, 150, "Follow-up / done", "same thread")
node(620, 250, "Not in policy", "honest line", AMBER, 150)
node(810, 250, "Talk to a person", "email + order no.", AMBER)
node(1000, 250, "Reply arrives", "chat + email", GREEN)
for a, b in ((200, 240), (390, 430), (580, 620), (770, 810)):
    s.arrow(a, 181, b, 181)
s.arrow(580, 196, 620, 270, "unsure", AMBER, lx=572, ly=250)
s.arrow(770, 281, 810, 281)
# owner lane
node(50, 410, "Landing", "Start free")
node(240, 410, "Sign up", "email, password, brand")
node(430, 410, "Setup 1–4", "brand · policies · test · install")
node(620, 410, "Go live", "one switch", GREEN)
node(810, 410, "Home", "what needs me today")
node(1000, 410, "Inbox", "take over · reply · resolve", AMBER)
node(1000, 510, "Knowledge", "fix gaps · versions")
node(810, 510, "Settings", "brand, widget, connections")
for a, b in ((200, 240), (390, 430), (580, 620), (770, 810), (960, 1000)):
    s.arrow(a, 441, b, 441)
s.arrow(885, 472, 885, 510)
s.arrow(1075, 472, 1075, 510, "gap found", GREY, lx=1120, ly=495)
# cross-lane
s.arrow(960, 312, 1040, 410, "handoff → Inbox", AMBER, dash=True, lx=948, ly=372)
s.arrow(1110, 410, 1080, 312, "owner reply", GREEN, dash=True, lx=1170, ly=360)
s.line(1150, 541, 1240, 541, BLUE, 1.6, True)
s.line(1240, 541, 1240, 230, BLUE, 1.6, True)
s.line(1240, 230, 695, 230, BLUE, 1.6, True)
s.arrow(695, 230, 695, 213, "", BLUE)
s.text(1250, 400, "policies power", 11, 600, BLUE)
s.text(1250, 416, "every answer", 11, 600, BLUE)
# team lane
node(50, 690, "Local dev", "pytest + evals")
node(240, 690, "PR → local-dev", "tests + evidence")
node(430, 690, "Ops · Health", "db, worker, model")
node(620, 690, "Ops · Brands", "pause a brand")
node(810, 690, "Ops · Trace", "one request, end to end")
node(1000, 690, "Ops · Quality", "eval scores, gaps")
for a, b in ((200, 240), (390, 430), (580, 620), (770, 810), (960, 1000)):
    s.arrow(a, 721, b, 721)
s.arrow(885, 572, 885, 690, "", GREY, dash=True)
s.text(895, 640, "any message can be traced", 11, 600, GREY)
s.note(1200, 140, 250, "Every path ends in an answer with a source or a person. Nothing dead-ends.", GREEN, "Rule")
s.save("00-flow-map.svg")

# 01 shopper widget ---------------------------------------------------------------------
s = S(1500, 760, "Shopper — chat widget states", "On the brand's own website. Brand colour, logo and greeting come from Settings → Brand & widget.")
xs = [40, 400, 760, 1120]
caps = ["Greeting", "Answer with source", "Not covered → handoff", "Error / paused"]
for i, x in enumerate(xs):
    s.caption(x, 104, i + 1, caps[i])
    s.phone(x, 120)
# 1 greeting
y = s.bubble(52, 190, 220, "Hi! I can help with returns, refunds, shipping and cancellations.")
for j, q in enumerate(["How long do I have to report damage?", "Can I return an opened product?", "How are COD refunds paid?"]):
    s.rect(52, y + 14 + j * 38, 236, 30, fill="#FFFFFF", stroke=SKY, r=15)
    s.text(64, y + 33 + j * 38, q, 11, 500, SKY)
s.text(52, 570, "Tap a question or type your own", 10, 400, GREY)
# 2 answer
y = s.bubble(520, 190, 150, "My parcel arrived damaged. How long do I have?", True)
y = s.bubble(412, y + 12, 236, "You need to report damage within 2 days of delivery, with clear photos of the product and packaging.")
s.chip(412, y + 8, "Source · Refund policy, §2", GREEN)
s.card(412, y + 40, 236, 96, fill=CANVAS)
s.text(424, y + 60, "Refund policy · §2 Damaged items", 10, 700)
s.wrap(424, y + 78, "“Damage must be reported within 2 days of delivery with photographs…”", 214, 10, GREY)
s.text(412, y + 156, "Was this helpful?  👍  👎", 11, 500, GREY)
# 3 handoff
y = s.bubble(880, 190, 150, "Can I return a gift card?", True)
y = s.bubble(772, y + 12, 236, "Our policy doesn't cover gift cards, so I won't guess. A person from the team can answer this.")
s.btn(772, y + 10, "Talk to a person", "primary", w=150)
s.card(772, y + 52, 236, 168)
y2 = s.field(784, y + 74, 212, "Email", "you@example.com")
y2 = s.field(784, y2 + 8, 212, "Order number (optional)", "#1001")
s.btn(784, y2 + 6, "Send to team", "ink", w=212)
s.note(772, 650, 260, "Invalid email: inline error, message kept. Reply arrives in this chat and by email.")
# 4 error / paused
y = s.bubble(1132, 190, 236, "Something went wrong on our side. Your message is saved.")
s.btn(1132, y + 10, "Retry", "primary", w=90)
s.text(1232, y + 30, "or email support@brand.com", 10, 500, GREY)
s.line(1132, y + 70, 1388, y + 70, SOFT)
s.text(1132, y + 98, "When the brand pauses the bot:", 11, 700)
s.card(1132, y + 110, 256, 110, fill=CANVAS)
s.text(1146, y + 136, "Support is offline right now", 12, 700)
s.wrap(1146, y + 156, "Email support@brand.com — we reply within 24 hours (Mon–Sat, 10–7).", 230, 10, GREY)
s.note(1120, 650, 300, "Never a blank or broken chat. Enter sends, Shift+Enter = new line, max 1000 chars.")
s.save("01-shopper-widget.svg")

# 02 landing ----------------------------------------------------------------------------
s = S(1200, 1520, "Landing page — resolv.ai", "Calm, white, oversized type, one lime highlight, pill buttons. Inspired by invisibletech.ai's design language, not its content.")
s.browser(40, 90, 1120, 1400, "resolv.ai")
X = 80
s.text(X, 160, "resolv", 20, 800); s.circle(X + 70, 155, 4, fill=SKY)
for i, t in enumerate(["How it works", "Product", "FAQ"]):
    s.text(560 + i * 120, 160, t, 12, 500, GREY)
s.text(920, 160, "Log in", 12, 600)
s.btn(990, 140, "Start free", "lime", w=120)
s.text(X, 260, "Policy answers your", 52, 600)
s.text(X, 320, "shoppers can trust.", 52, 600)
s.wrap(X, 360, "Resolv reads your store's return, refund and shipping policies and answers shoppers 24/7 — with the source shown, and a person when it isn't sure.", 520, 16, GREY)
s.btn(X, 430, "Start free", "lime", w=130, h=40)
s.btn(X + 145, 430, "See it live", "ghost", w=130, h=40)
s.card(720, 210, 400, 300, fill=CANVAS)
s.text(740, 240, "Live demo widget", 11, 700, GREY)
s.bubble(880, 256, 220, "Can I return an opened serum?", True)
s.bubble(740, 300, 300, "Opened or used products can't be returned unless they arrived damaged.")
s.chip(740, 350, "Source · Returns policy §4", GREEN)
s.text(X, 580, "How it works", 30, 600)
for i, (h, t) in enumerate([("1  Connect", "Paste or import your Shopify policies."), ("2  Review", "See what's covered and fill the gaps."), ("3  Go live", "One snippet. One switch.")]):
    x = X + i * 350
    s.card(x, 610, 320, 130)
    s.text(x + 22, 650, h, 18, 700)
    s.wrap(x + 22, 680, t, 270, 13, GREY)
s.text(X, 810, "Building blocks, not a black box", 30, 600)
for i, (h, t) in enumerate([("Knowledge", "Versioned policies with coverage check"), ("Grounded answers", "Every answer cites its clause"), ("Human handoff", "Unsure? It routes to you"), ("Inbox", "Take over, reply, resolve")]):
    x = X + i * 262
    s.rect(x, 840, 244, 170, fill="#FFFFFF", stroke=SOFT, r=0)
    s.rect(x + 20, 860, 34, 34, fill=LIME, stroke="none", r=17)
    s.text(x + 20, 924, h, 16, 700)
    s.wrap(x + 20, 950, t, 200, 12, GREY)
s.rect(X, 1050, 1040, 150, fill="#E6F1FF", stroke="none", r=0)
s.text(X + 30, 1100, "It never invents a policy.", 26, 600)
s.wrap(X + 30, 1130, "If your documents don't say it, Resolv says so and hands the shopper to you — with the conversation and order number attached.", 600, 14, GREY)
s.text(X, 1250, "FAQ", 30, 600)
for i, q in enumerate(["Do I need a PDF?  No — paste text or import from your store.", "What if my policy is incomplete?", "Can I turn it off instantly?"]):
    s.line(X, 1270 + i * 44, X + 1040, 1270 + i * 44, SOFT)
    s.text(X, 1298 + i * 44, q, 14, 500)
    s.text(X + 1030, 1298 + i * 44, "+", 18, 400, GREY, "end")
s.rect(X, 1410, 1040, 60, fill=INK, stroke="none", r=0)
s.text(X + 30, 1447, "Your shoppers deserve straight answers.", 18, 600, "#FFFFFF")
s.btn(X + 880, 1425, "Start free", "lime", w=130)
s.save("02-landing.svg")

# 03 auth --------------------------------------------------------------------------------
s = S(1500, 640, "Account — sign up, log in, reset", "Ask only what setup needs. Errors are inline and never wipe what was typed.")
for i, (cap, x) in enumerate([("Sign up", 40), ("Log in", 540), ("Forgot password", 1040)]):
    s.caption(x, 104, i + 1, cap)
    s.browser(x, 120, 420, 480, "app.resolv.ai/" + cap.lower().replace(" ", "-"))
    s.card(x + 60, 170, 300, 380)
s.text(120, 210, "Create your account", 18, 700)
y = s.field(120, 240, 260, "Brand name", "Mamaearth")
y = s.field(120, y + 6, 260, "Work email", "owner@brand.com", error="Email already used — Log in instead?")
y = s.field(120, y + 6, 260, "Password", "••••••••")
s.btn(120, y + 6, "Create account", "ink", w=260)
s.text(120, y + 62, "Have an account? Log in", 11, 500, SKY)
s.text(620, 210, "Welcome back", 18, 700)
y = s.field(620, 240, 260, "Email", "owner@brand.com")
y = s.field(620, y + 6, 260, "Password", "••••••••", error="Email or password is incorrect")
s.btn(620, y + 6, "Log in", "ink", w=260)
s.text(620, y + 62, "Forgot password?", 11, 500, SKY)
s.note(600, 450, 300, "After 5 failed tries: wait 1 minute. After login you return to the page you were on.")
s.text(1120, 210, "Reset password", 18, 700)
y = s.field(1120, 240, 260, "Email", "owner@brand.com")
s.btn(1120, y + 6, "Send reset link", "ink", w=260)
s.card(1120, y + 56, 260, 70, fill=GREEN + "14")
s.wrap(1132, y + 80, "If an account exists for this email, we sent a link. Check your inbox.", 236, 11, INK)
s.save("03-account.svg")

# 04 setup wizard -------------------------------------------------------------------------
s = S(1500, 1180, "Setup wizard — 4 steps to go live", "Shown once after sign-up. Progress is saved; the owner can leave and come back.")
steps = ["Brand", "Policies", "Test", "Install"]
pos = [(40, 110), (770, 110), (40, 640), (770, 640)]
for i, (x, y) in enumerate(pos):
    s.caption(x, y - 6, i + 1, steps[i])
    s.browser(x, y + 10, 690, 490, "app.resolv.ai/setup/" + steps[i].lower())
    for j, st in enumerate(steps):
        cx = x + 200 + j * 100
        done = j < i
        s.circle(cx, y + 62, 11, fill=INK if j <= i else SOFT)
        s.text(cx, y + 66, "✓" if done else str(j + 1), 10, 700, "#FFFFFF" if j <= i else GREY, "middle")
        s.text(cx, y + 90, st, 10, 600 if j == i else 400, INK if j == i else GREY, "middle")
        if j < 3:
            s.line(cx + 13, y + 62, cx + 87, y + 62, INK if j < i else SOFT, 2)
# step 1
x, y = 80, 230
yy = s.field(x, y, 290, "Brand name", "Mamaearth")
yy = s.field(x, yy + 4, 290, "Website", "mamaearth.in")
yy = s.field(x, yy + 4, 290, "Support email", "care@brand.com")
s.field(x + 320, y, 270, "Support hours", "Mon–Sat, 10:00–19:00")
s.text(x + 320, y + 64, "Logo", 11, 600, GREY)
s.rect(x + 320, y + 70, 90, 70, fill=CANVAS, stroke=LINE, r=8, dash=True)
s.text(x + 365, y + 110, "Upload", 10, 500, GREY, "middle")
s.text(x + 430, y + 64, "Brand colour", 11, 600, GREY)
for k, c in enumerate([INK, "#2E7D32", SKY, "#C2185B"]):
    s.circle(x + 444 + k * 30, y + 92, 11, fill=c, stroke=LIME if k == 1 else "none", sw=3)
s.btn(x + 470, 560, "Continue", "ink", w=120)
# step 2
x, y = 810, 210
for k, t in enumerate(["Paste text", "Import from store", "Upload PDF"]):
    s.btn(x + k * 130, y, t, "ink" if k == 0 else "soft", w=122, h=28)
for k, t in enumerate(["Returns & refunds", "Shipping", "Cancellation"]):
    s.text(x, y + 60 + k * 76, t, 11, 600, GREY)
    s.rect(x, y + 66 + k * 76, 340, 54, stroke=LINE, r=6)
    s.bars(x + 10, y + 80 + k * 76, 300, 2)
s.card(x + 362, y + 46, 248, 236, fill="#FFFFFF")
s.text(x + 378, y + 72, "Coverage check", 13, 700)
for k, (t, ok) in enumerate([("Returns", 1), ("Refunds", 1), ("Shipping", 1), ("Cancellation", 1), ("Exchange", 0), ("Contact", 1)]):
    s.text(x + 378, y + 102 + k * 24, ("✓  " if ok else "!  ") + t, 12, 500, GREEN if ok else AMBER)
s.btn(x + 378, y + 248, "Answer 1 missing topic", "ghost", w=200, h=26)
s.note(x, y + 300, 340, "Scanned PDF: 'No text found — paste instead'. Import fails: shows why and offers paste. Failed input is never stored as live.")
s.btn(x + 470, 560, "Continue", "ink", w=120)
s.text(x + 362, 580, "Skip for now", 11, 500, GREY)
# step 3
x, y = 80, 750
s.card(x, y, 330, 320, fill="#FFFFFF")
yy = s.bubble(x + 140, y + 16, 176, "Can I return an opened product?", True)
yy = s.bubble(x + 14, yy + 10, 270, "Opened or used products can't be returned unless they arrived damaged.")
s.chip(x + 14, yy + 8, "Source · Returns §4", GREEN)
s.rect(x + 14, y + 270, 300, 34, stroke=LINE, r=17)
s.text(x + 28, y + 292, "Ask a test question…", 11, 400, GREY)
s.text(x + 360, y + 10, "Try these (from your policy)", 12, 700)
for k, q in enumerate(["Damaged on arrival?", "COD refund?", "Cancel after shipping?"]):
    s.rect(x + 360, y + 24 + k * 38, 230, 30, stroke=SKY, r=15)
    s.text(x + 374, y + 43 + k * 38, q, 11, 500, SKY)
s.btn(x + 360, y + 200, "Fix a policy", "ghost", w=120)
s.btn(x + 490, 1090, "Looks good", "ink", w=100)
# step 4
x, y = 810, 762
s.text(x, y, "Add this to your store's theme (before </body>)", 12, 700)
s.rect(x, y + 12, 610, 64, fill=INK, stroke="none", r=8)
s.text(x + 14, y + 40, '<script src="https://app.resolv.ai/widget.js?tenant=mamaearth"></script>', 11, 500, LIME)
s.btn(x + 520, y + 86, "Copy", "ghost", w=90, h=26)
s.text(x, y + 140, "Shopify: Online Store → Themes → Edit code → theme.liquid", 11, 500, GREY)
s.btn(x, y + 160, "Check installation", "primary", w=170)
s.chip(x + 186, y + 165, "Not detected yet", AMBER)
s.note(x, y + 206, 380, "Not detected: checklist — snippet saved? theme published? cache cleared? 'I'll do it later' keeps setup open on Home.")
s.rect(x + 420, y + 220, 190, 100, fill=LIME, stroke="none", r=14)
s.text(x + 440, y + 252, "Go live", 16, 700)
s.rect(x + 440, y + 268, 52, 28, fill=INK, stroke="none", r=14)
s.circle(x + 478, y + 282, 10, fill="#FFFFFF")
s.text(x + 504, y + 288, "Off → On", 11, 500)
s.save("04-setup-wizard.svg")

# 05 home --------------------------------------------------------------------------------
s = S(1300, 820, "Console — Home", "Answers one question: what needs me today? Real numbers only; empty state when there is no data.")
s.browser(40, 90, 1220, 700, "app.resolv.ai/home")
s.sidebar(56, 132, 640, "Home")
X = 270
s.text(X, 170, "Good morning, Mamaearth", 22, 700)
s.chip(X, 184, "Live", GREEN)
s.btn(1110, 150, "Pause bot", "ghost", w=120)
s.card(X, 220, 560, 230)
s.e.append(f'<defs><linearGradient id="g" x1="0" x2="1"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#DFF4FB"/></linearGradient></defs>')
s.rect(X + 1, 221, 558, 228, fill="url(#g)", stroke="none", r=14)
s.text(X + 24, 252, "Answered by Resolv today", 12, 600, GREY)
s.text(X + 24, 330, "86%", 64, 700)
s.text(X + 24, 368, "43 of 50 conversations · 7 need you", 13, 500, GREY)
s.btn(X + 24, 395, "Open Inbox", "primary", w=130)
s.card(X + 580, 220, 400, 230)
s.text(X + 600, 252, "Policy coverage", 12, 600, GREY)
s.e.append(f'<circle cx="{X+680}" cy="345" r="54" fill="none" stroke="{SOFT}" stroke-width="14"/>')
s.e.append(f'<circle cx="{X+680}" cy="345" r="54" fill="none" stroke="{LIME}" stroke-width="14" stroke-dasharray="282 340" transform="rotate(-90 {X+680} 345)"/>')
s.text(X + 680, 352, "5/6", 20, 700, INK, "middle")
s.text(X + 760, 320, "Missing: Exchange", 12, 600, AMBER)
s.text(X + 760, 342, "12 unanswered questions", 12, 500, GREY)
s.btn(X + 760, 362, "Fix in Knowledge", "ghost", w=150, h=28)
s.text(X, 488, "Needs you", 16, 700)
for k, (t, m) in enumerate([("Gift card return?", "Not in policy · 4 min ago"), ("Refund for order #1042", "Refund request · 12 min ago"), ("Asked for a person", "Handoff · 25 min ago")]):
    x = X + k * 330
    s.card(x, 504, 310, 120)
    s.band(x + 10, 514, 290, "Needs you", AMBER)
    s.text(x + 16, 560, t, 14, 700)
    s.text(x + 16, 582, m, 11, 500, GREY)
    s.btn(x + 196, 590, "Open", "ink", w=100, h=26)
s.note(X, 650, 500, "No conversations yet → 'Share your store link to start' + Check installation. Setup checklist card shows here until all 4 steps are done.", BLUE, "Empty state")
s.save("05-console-home.svg")

# 06 inbox -------------------------------------------------------------------------------
s = S(1300, 860, "Console — Inbox", "Where people handle what the bot could not. The bot's sources are visible so the owner can trust or correct it.")
s.browser(40, 90, 1220, 740, "app.resolv.ai/inbox")
s.sidebar(56, 132, 680, "Inbox")
X = 262
s.card(X, 132, 330, 680)
for k, t in enumerate(["Needs you 3", "Bot handled", "Resolved"]):
    s.btn(X + 12 + k * 104, 146, t, "ink" if k == 0 else "soft", w=98, h=26)
for k, (t, tone, band) in enumerate([("Gift card return?", AMBER, "Needs you"), ("Refund #1042", AMBER, "Needs you"), ("Asked for a person", AMBER, "Needs you"), ("Damaged serum", BLUE, "Bot handled"), ("COD refund timing", GREEN, "Resolved")]):
    y = 188 + k * 104
    s.rect(X + 12, y, 306, 92, fill="#FFFFFF" if k else CANVAS, stroke=SOFT if k else SKY, r=12)
    s.band(X + 22, y + 10, 286, band, tone)
    s.text(X + 24, y + 54, t, 13, 700)
    s.text(X + 24, y + 74, "shopper@example.com · 4m", 10, 500, GREY)
X2 = 606
s.card(X2, 132, 640, 680)
s.text(X2 + 20, 166, "Gift card return?", 16, 700)
s.text(X2 + 20, 186, "shopper@example.com · order #1001", 11, 500, GREY)
bx = s.btn(X2 + 300, 150, "Take over", "primary", w=100)
bx = s.btn(bx + 8, 150, "Hand back to bot", "ghost", w=130)
s.btn(bx + 8, 150, "Resolve", "ink", w=84)
y = s.bubble(X2 + 380, 220, 240, "Can I return a gift card?", True)
y = s.bubble(X2 + 20, y + 12, 330, "Our policy doesn't cover gift cards, so I won't guess. A person from the team can answer this.")
s.card(X2 + 20, y + 12, 330, 78, fill=AMBER + "14")
s.text(X2 + 32, y + 34, "Why it handed off", 11, 700, AMBER)
s.wrap(X2 + 32, y + 52, "No policy clause matched 'gift card'. Closest: Returns §4 (low match).", 300, 11, INK)
s.text(X2 + 20, y + 124, "Sources the bot checked", 11, 700, GREY)
s.chip(X2 + 20, y + 134, "Returns §4 · low match", AMBER)
s.chip(X2 + 200, y + 134, "Refunds §1 · low match", AMBER)
s.rect(X2 + 20, 690, 600, 104, stroke=LINE, r=12)
s.chip(X2 + 32, 702, "Suggested: “Gift cards are non-refundable, but…”", SKY)
s.bars(X2 + 32, 736, 420, 2)
s.btn(X2 + 520, 754, "Reply", "primary", w=88)
s.note(X2 + 330, 470, 290, "Send fails: draft kept + Retry. Another teammate open: 'Being handled by Priya'. Reply goes to chat and email.")
s.save("06-console-inbox.svg")

# 07 knowledge ---------------------------------------------------------------------------
s = S(1300, 880, "Console — Knowledge", "Keep answers correct. Every change is a version you can restore. Unanswered questions become new answers in one click.")
s.browser(40, 90, 1220, 760, "app.resolv.ai/knowledge")
s.sidebar(56, 132, 700, "Knowledge")
X = 270
s.text(X, 170, "Knowledge", 22, 700)
s.btn(1100, 150, "+ Add policy", "primary", w=130)
for k, t in enumerate(["Policies", "Coverage 5/6", "Unanswered 12"]):
    s.btn(X + k * 130, 196, t, "ink" if k == 0 else "soft", w=122, h=28)
s.card(X, 240, 600, 300)
for k, h in enumerate(["Policy", "Source", "Status", "Updated", ""]):
    s.text(X + 20 + [0, 190, 300, 410, 500][k], 268, h, 11, 700, GREY)
for k, (n, src, st, tone) in enumerate([("Returns & refunds", "Pasted", "Live", GREEN), ("Shipping", "Store import", "Live", GREEN), ("Cancellation", "PDF", "Ingesting", BLUE), ("Warranty", "PDF", "Failed", RED)]):
    y = 290 + k * 58
    s.line(X + 16, y - 10, X + 584, y - 10, SOFT)
    s.text(X + 20, y + 14, n, 13, 600)
    s.text(X + 210, y + 14, src, 12, 500, GREY)
    s.chip(X + 300, y, st, tone)
    s.text(X + 410, y + 14, "2 Dec", 12, 500, GREY)
    s.text(X + 500, y + 14, "Edit · ⋯", 12, 600, SKY)
s.text(X + 20, 532, "Warranty: “No searchable text found — paste the text instead.”", 11, 500, RED)
s.card(X + 620, 240, 340, 300)
s.text(X + 640, 270, "Returns & refunds · versions", 13, 700)
for k, (v, t) in enumerate([("v3 · Live", "Today, edited by you"), ("v2", "28 Nov"), ("v1", "20 Nov · first upload")]):
    y = 296 + k * 64
    s.rect(X + 636, y, 308, 54, fill=CANVAS if k == 0 else "#FFFFFF", stroke=SOFT, r=10)
    s.text(X + 650, y + 22, v, 12, 700)
    s.text(X + 650, y + 40, t, 11, 500, GREY)
    if k:
        s.btn(X + 858, y + 14, "Restore", "ghost", w=76, h=26)
s.text(X, 580, "Questions the bot couldn't answer", 16, 700)
for k, (q, c) in enumerate([("Can I return a gift card?", "asked 5×"), ("Do you ship to Nepal?", "asked 3×"), ("Exchange for a different size?", "asked 2×")]):
    y = 598 + k * 54
    s.card(X, y, 600, 46)
    s.text(X + 18, y + 28, q, 13, 600)
    s.text(X + 360, y + 28, c, 11, 500, GREY)
    s.btn(X + 470, y + 9, "Add answer", "ink", w=114, h=28)
s.rect(X + 640, 770, 300, 40, fill=INK, stroke="none", r=10)
s.text(X + 656, 795, "Policy deleted", 12, 600, "#FFFFFF")
s.text(X + 880, 795, "Undo", 12, 700, LIME)
s.note(X + 640, 590, 300, "A failed upload never replaces the live version. Delete asks first, then 10 s Undo.")
s.save("07-console-knowledge.svg")

# 08 test + install ----------------------------------------------------------------------
s = S(1500, 760, "Console — Test and Install", "Test never touches real customers or Inbox numbers. Install confirms the widget is really on the site.")
s.caption(40, 104, 1, "Test")
s.browser(40, 120, 690, 600, "app.resolv.ai/test")
s.rect(56, 162, 658, 30, fill=BLUE + "18", stroke="none", r=8)
s.text(70, 182, "Test mode — conversations here are not shown to customers or counted.", 11, 600, BLUE)
s.btn(570, 204, "New conversation", "ghost", w=140, h=28)
s.card(56, 244, 420, 460)
y = s.bubble(250, 262, 210, "How much is shipping on Rs 300?", True)
y = s.bubble(70, y + 12, 330, "Orders below Rs 499 have a Rs 30 shipping fee. Orders of Rs 499 and above ship free.")
s.chip(70, y + 8, "Source · Shipping §2", GREEN)
s.rect(70, 650, 392, 36, stroke=LINE, r=18)
s.text(86, 673, "Type a test question…  (Enter to send)", 11, 400, GREY)
s.text(496, 262, "Suggested from your policy", 12, 700)
for k, q in enumerate(["Damaged on arrival?", "Opened product return?", "COD refund?", "Cancel after dispatch?"]):
    s.rect(496, 276 + k * 38, 210, 30, stroke=SKY, r=15)
    s.text(510, 295 + k * 38, q, 11, 500, SKY)
s.note(496, 450, 210, "Model error: shown inline with Retry. Reset clears old case state.")
s.caption(770, 104, 2, "Install")
s.browser(770, 120, 690, 600, "app.resolv.ai/install")
s.text(800, 180, "Add Resolv to your store", 18, 700)
s.rect(800, 200, 630, 64, fill=INK, stroke="none", r=8)
s.text(814, 238, '<script src="https://app.resolv.ai/widget.js?tenant=mamaearth"></script>', 11, 500, LIME)
s.btn(1340, 274, "Copy", "ghost", w=90, h=26)
s.text(800, 330, "Shopify steps", 13, 700)
for k, t in enumerate(["Online Store → Themes → ⋯ → Edit code", "Open theme.liquid, paste before </body>", "Save, then Check installation"]):
    s.text(800, 356 + k * 24, f"{k+1}.  {t}", 12, 500, GREY)
s.btn(800, 440, "Check installation", "primary", w=170)
s.chip(990, 445, "Detected on mamaearth.in", GREEN)
s.card(800, 500, 300, 190, fill=CANVAS)
s.text(816, 526, "Widget preview", 11, 700, GREY)
s.circle(1060, 650, 22, fill=INK)
s.text(1060, 655, "?", 14, 700, LIME, "middle")
s.note(1120, 500, 310, "Not detected: snippet saved? theme published? cache cleared? Show the exact URL we checked.")
s.save("08-console-test-install.svg")

# 09 settings ----------------------------------------------------------------------------
s = S(1500, 800, "Console — Settings", "Brand & widget (with live preview), Connections (only what works in v1), Account.")
s.caption(40, 104, 1, "Brand & widget")
s.browser(40, 120, 700, 640, "app.resolv.ai/settings/widget")
y = s.field(70, 180, 300, "Display name", "Mamaearth Support")
y = s.field(70, y + 4, 300, "Greeting", "Hi! Ask me about returns, refunds…")
y = s.field(70, y + 4, 300, "Support email & hours", "care@brand.com · Mon–Sat 10–7")
s.text(70, y + 10, "Accent colour", 11, 600, GREY)
for k, c in enumerate([INK, "#2E7D32", SKY, "#C2185B"]):
    s.circle(84 + k * 30, y + 34, 11, fill=c, stroke=LIME if k == 1 else "none", sw=3)
s.text(70, y + 72, "Position", 11, 600, GREY)
s.btn(70, y + 80, "Bottom right", "ink", w=120, h=26)
s.btn(198, y + 80, "Bottom left", "soft", w=110, h=26)
s.btn(70, 700, "Save changes", "primary", w=140)
s.phone(420, 170, 290, 520)
s.text(420, 162, "Live preview", 11, 700, GREY)
s.bubble(432, 240, 240, "Hi! Ask me about returns, refunds, shipping and cancellations.")
s.note(70, 610, 300, "Unsaved changes: 'Leave without saving?'", BLUE, "Guard")
s.caption(780, 104, 2, "Connections")
s.browser(780, 120, 680, 300, "app.resolv.ai/settings/connections")
for k, (n, d, st, tone, b) in enumerate([("Shopify", "Import your store's policy pages", "Connected · mamaearth.in", GREEN, "Re-import policies"), ("Email", "Alert me when a shopper needs a person", "Sending to care@brand.com", GREEN, "Send test email")]):
    y = 170 + k * 116
    s.card(800, y, 640, 100)
    s.rect(820, y + 22, 40, 40, fill=CANVAS, stroke="none", r=10)
    s.text(876, y + 38, n, 14, 700)
    s.text(876, y + 58, d, 11, 500, GREY)
    s.chip(876, y + 68, st, tone)
    s.btn(1290, y + 34, b, "ghost", w=136, h=28)
s.text(800, 404, "Refunds via Stripe appear here only when real refunds are switched on.", 11, 500, GREY)
s.caption(780, 454, 3, "Account")
s.browser(780, 470, 680, 290, "app.resolv.ai/settings/account")
y = s.field(800, 520, 300, "Email", "owner@brand.com")
s.btn(800, y + 4, "Change password", "ghost", w=150, h=28)
s.btn(960, y + 4, "Log out", "soft", w=90, h=28)
s.rect(1140, 512, 300, 220, fill=RED + "0F", stroke=RED, r=12, dash=True)
s.text(1156, 540, "Danger zone", 12, 700, RED)
s.wrap(1156, 562, "Delete the brand, its policies and conversations. Type the brand name to confirm.", 270, 11, INK)
s.rect(1156, 616, 268, 30, stroke=LINE, r=6)
s.text(1166, 636, "Mamaearth", 11, 400, GREY)
s.btn(1156, 662, "Delete brand", "danger", w=130, h=28)
s.save("09-console-settings.svg")

# 10 ops ---------------------------------------------------------------------------------
s = S(1500, 900, "Resolv team — Ops console (internal only)", "Behind the ops password, never linked from the owner console. Health, brands, one-request trace, quality.")
s.caption(40, 104, 1, "Health")
s.browser(40, 120, 700, 330, "ops.resolv.ai/health")
for k, (n, v, tone) in enumerate([("Database", "ok", GREEN), ("Worker", "ok", GREEN), ("Model provider", "ok · 1.6 s p50", GREEN), ("Queue depth", "0", GREEN), ("Error rate (1h)", "0.4%", AMBER)]):
    x, y = 60 + (k % 3) * 224, 170 + (k // 3) * 130
    s.card(x, y, 208, 112)
    s.text(x + 16, y + 30, n, 12, 600, GREY)
    s.text(x + 16, y + 70, v, 22, 700)
    s.circle(x + 186, y + 24, 6, fill=tone)
s.caption(780, 104, 2, "Brands")
s.browser(780, 120, 680, 330, "ops.resolv.ai/brands")
for k, h in enumerate(["Brand", "Status", "Docs", "Convos (24h)", ""]):
    s.text(800 + [0, 180, 300, 380, 520][k], 180, h, 11, 700, GREY)
for k, (b, st, tone) in enumerate([("mamaearth", "Live", GREEN), ("boat", "Setup 2/4", BLUE), ("allbirds", "Paused", AMBER)]):
    y = 206 + k * 56
    s.line(796, y - 8, 1444, y - 8, SOFT)
    s.text(800, y + 16, b, 13, 600)
    s.chip(980, y + 2, st, tone)
    s.text(1100, y + 16, "3", 12, 500, GREY)
    s.text(1180, y + 16, "50", 12, 500, GREY)
    s.btn(1320, y, "Resume" if st == "Paused" else "Pause", "danger" if st != "Paused" else "ghost", w=90, h=26)
s.note(800, 380, 640, "Pause = kill switch: widget shows 'Support offline' + email instantly. Confirm before pausing.")
s.caption(40, 494, 3, "Trace one request")
s.browser(40, 510, 700, 360, "ops.resolv.ai/trace?id=…")
s.rect(60, 552, 660, 32, stroke=LINE, r=8)
s.text(72, 573, "request id / case id / brand", 11, 400, GREY)
for k, (t, d, ms) in enumerate([("gateway", "POST /v1/chat · brand mamaearth", "2 ms"), ("supervisor", "intent policy_query", "2.2 s"), ("retrieval", "3 chunks · top Shipping §2", "6 ms"), ("qa", "answer + 1 citation", "1.4 s"), ("saved", "case 505459…", "8 ms")]):
    y = 606 + k * 50
    s.circle(80, y + 12, 7, fill=SKY)
    if k < 4:
        s.line(80, y + 19, 80, y + 55, SOFT, 2)
    s.text(100, y + 10, t, 12, 700)
    s.text(100, y + 28, d, 11, 500, GREY)
    s.text(700, y + 16, ms, 12, 600, INK, "end")
s.caption(780, 494, 4, "Quality")
s.browser(780, 510, 680, 360, "ops.resolv.ai/quality")
for k, (n, v, tone) in enumerate([("Direct questions · top 4", "94%", GREEN), ("Paraphrases · top 4", "27%", RED), ("False evidence (unanswerable)", "38%", RED), ("Known gaps (xfail tests)", "23", AMBER)]):
    x, y = 800 + (k % 2) * 324, 552 + (k // 2) * 140
    s.card(x, y, 308, 124)
    s.text(x + 16, y + 30, n, 12, 600, GREY)
    s.text(x + 16, y + 82, v, 34, 700)
    s.circle(x + 286, y + 24, 6, fill=tone)
s.text(800, 850, "Latest eval run on the reference brand · baseline 22 Dec 2026", 11, 500, GREY)
s.save("10-ops-console.svg")

print("\n".join(sorted(p.name for p in OUT.glob("*.svg"))))
