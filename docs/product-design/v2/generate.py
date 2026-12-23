"""Step-by-step structural wireframes (v2) for the Resolv product design plan.

Each step is one simple frame in a navy outline style: generic regions, crossed
placeholder boxes, plain buttons. The button clicked to reach the next step is
ringed in blue and numbered. Each flow also gets a _flow file that lays its steps
out in order with arrows.

    python generate.py <output-dir>            writes SVG files
    python generate.py <output-dir> --png      also renders PNG with Microsoft Edge (Windows)
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape

NAVY, WHITE, ACC, RED, DIM = "#1C1046", "#FFFFFF", "#2BB6E6", "#E5484D", "#1C104633"
FONT = "Inter, Segoe UI, Helvetica, Arial, sans-serif"
FRAME = {"phone": (300, 560), "desk": (720, 450)}


# ---------------------------------------------------------------------------------------
# drawing primitives (local coordinates, returned as SVG strings)
# ---------------------------------------------------------------------------------------
def rect(x, y, w, h, fill=WHITE, stroke=NAVY, sw=2, r=0, dash=False):
    d = ' stroke-dasharray="6 5"' if dash else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>'


def text(x, y, t, size=13, color=NAVY, weight=500, anchor="middle"):
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}" text-anchor="{anchor}">{escape(t)}</text>')


def line(x1, y1, x2, y2, color=NAVY, sw=2):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"/>'


def circle(cx, cy, r, fill=WHITE, stroke=NAVY, sw=2):
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'


def label_box(x, y, w, h, label, size=12, fill=WHITE, stroke=NAVY, color=NAVY, r=0, dash=False):
    return rect(x, y, w, h, fill, stroke, 2, r, dash) + text(x + w / 2, y + h / 2 + size * 0.35, label, size, color, 600)


def xbox(x, y, w, h, label):
    gap = 18
    cx, cy = x + w / 2, y + h / 2
    out = rect(x, y, w, h)
    out += line(x, y, cx - gap * w / h * 0.4 - 6, cy - gap * 0.6)
    out += line(x + w, y, cx + gap * w / h * 0.4 + 6, cy - gap * 0.6)
    out += line(x, y + h, cx - gap * w / h * 0.4 - 6, cy + gap * 0.6)
    out += line(x + w, y + h, cx + gap * w / h * 0.4 + 6, cy + gap * 0.6)
    return out + text(cx, cy + 4, label, 12)


def marker(x, y, n):
    return circle(x, y, 12, ACC, WHITE, 2) + text(x, y + 4.5, str(n), 12, WHITE, 700)


def ring(x, y, w, h, r=4):
    return rect(x - 5, y - 5, w + 10, h + 10, "none", ACC, 3, r + 4)


# ---------------------------------------------------------------------------------------
# frame layout: a frame is a kind ("phone" or "desk") plus a list of components stacked
# top to bottom. A component tuple starts with its type; "!" as the last item marks the
# element that is clicked to move to the next step.
# ---------------------------------------------------------------------------------------
class Frame:
    def __init__(self, kind, items, nav="Top Navigation", nav_right=None, sidebar=False, overlay=None, toast=None):
        self.kind, self.items, self.nav, self.nav_right = kind, items, nav, nav_right
        self.sidebar, self.overlay, self.toast = sidebar, overlay, toast
        self.click = None  # (x, y, w, h)

    def draw(self, n):
        W, H = FRAME[self.kind]
        out = [rect(0, 0, W, H, r=22 if self.kind == "phone" else 14)]
        nav_h = 54 if self.kind == "phone" else 44
        out.append(line(0, nav_h, W, nav_h))
        out.append(text(W / 2, nav_h / 2 + 5, self.nav, 13))
        if self.nav_right:
            out.append(text(W - 16, nav_h / 2 + 5, self.nav_right, 12, NAVY, 600, "end"))
        x0, top, width = 16, nav_h + 16, W - 32
        if self.sidebar:
            out.append(line(150, nav_h, 150, H))
            out.append(text(75, nav_h + 26, "Sidebar", 11, NAVY, 600))
            active = self.sidebar if isinstance(self.sidebar, int) else 0
            for i in range(6):
                y = nav_h + 44 + i * 30
                if i == active:
                    out.append(rect(12, y - 4, 126, 24, NAVY, NAVY, 2, 12))
                    out.append(rect(26, y + 2, 70, 8, WHITE, "none", 0, 4))
                else:
                    out.append(rect(26, y + 2, 70, 8, DIM, "none", 0, 4))
            x0, width = 166, W - 182
        y = top
        for item in self.items:
            y = self._item(out, item, x0, y, width, n) + 12
        if self.overlay:
            out.append(rect(0, nav_h, W, H - nav_h, DIM, "none", 0, 0))
            dw = min(W - 60, 380 if self.kind == "desk" else 250)
            dh = 40 + sum(self._height(i, dw - 32) + 12 for i in self.overlay)
            dx, dy = (W - dw) / 2, max(nav_h + 20, (H - dh) / 2)
            out.append(rect(dx, dy, dw, dh, WHITE, NAVY, 2, 10))
            out.append(text(dx + dw / 2, dy + 24, "Dialog", 12, NAVY, 700))
            yy = dy + 40
            for item in self.overlay:
                yy = self._item(out, item, dx + 16, yy, dw - 32, n) + 12
        if self.toast:
            tw = 200 if self.kind == "desk" else 220
            tx, ty = W - tw - 16, H - 52
            out.append(rect(tx, ty, tw, 36, NAVY, NAVY, 2, 8))
            out.append(text(tx + 16, ty + 23, "Toast", 12, WHITE, 600, "start"))
            if self.toast != "Toast":  # the right-hand text is the toast's action, e.g. Undo
                out.append(text(tx + tw - 16, ty + 23, self.toast, 12, WHITE, 700, "end"))
        if self.click:
            cx, cy, cw, ch = self.click
            out.append(ring(cx, cy, cw, ch))
            out.append(marker(cx + cw + 4, cy - 4, n))
        return "".join(out)

    @staticmethod
    def _height(item, width):
        t = item[0]
        num = item[1] if len(item) > 1 and isinstance(item[1], int) else None
        n2 = item[2] if len(item) > 2 and isinstance(item[2], int) else None
        if t == "lines":
            return 14 * (num or 2)
        if t == "x":
            return n2 or 120
        if t == "box":
            return n2 or 70
        if t == "table":
            return 30 + 30 * (num or 4)
        if t == "space":
            return num if num is not None else 10
        fixed = {"input": 34, "error": 50, "btn": 38, "btn2": 38, "danger": 38, "link": 16, "pills": 30,
                 "tabs": 30, "stepper": 34, "chip": 22, "banner": 30, "switch": 30, "msgs": 104, "code": 54}
        return fixed.get(t, 30)

    def _mark(self, item, x, y, w, h):
        if item[-1] == "!":
            self.click = (x, y, w, h)

    def _item(self, out, item, x, y, width, n):
        t = item[0]
        h = self._height(item, width)
        if t == "lines":
            for i in range(item[1] if len(item) > 1 and isinstance(item[1], int) else 2):
                out.append(line(x, y + 6 + i * 14, x + width * (0.75 if i % 2 == 0 else 0.5), y + 6 + i * 14, NAVY, 1.6))
        elif t == "x":
            out.append(xbox(x, y, width, h, item[1]))
        elif t == "box":
            out.append(label_box(x, y, width, h, item[1], 12))
            self._mark(item, x, y, width, h)
        elif t == "input":
            out.append(rect(x, y, width, h, WHITE, NAVY, 1.6, 6))
            out.append(text(x + 12, y + 21, item[1] if len(item) > 1 and item[1] != "!" else "Input", 11, NAVY, 500, "start"))
            self._mark(item, x, y, width, h)
        elif t == "error":
            out.append(rect(x, y, width, 34, WHITE, RED, 2, 6))
            out.append(text(x + 12, y + 21, item[1] if len(item) > 1 else "Input", 11, NAVY, 500, "start"))
            out.append(line(x, y + 46, x + width * 0.55, y + 46, RED, 2))
        elif t in ("btn", "btn2", "danger"):
            label = item[1] if len(item) > 1 and item[1] != "!" else {"btn": "Primary Button", "btn2": "Secondary Button", "danger": "Danger Button"}[t]
            bw = width if not (len(item) > 2 and isinstance(item[2], int)) else item[2]
            fill, stroke, color = {"btn": (NAVY, NAVY, WHITE), "btn2": (WHITE, NAVY, NAVY), "danger": (WHITE, RED, RED)}[t]
            out.append(label_box(x, y, bw, h, label, 12, fill, stroke, color, 4))
            self._mark(item, x, y, bw, h)
        elif t == "link":
            label = item[1] if len(item) > 1 and item[1] != "!" else "Link"
            out.append(text(x, y + 12, label, 11, NAVY, 600, "start"))
            out.append(line(x, y + 15, x + len(label) * 6.4, y + 15, NAVY, 1))
            self._mark(item, x - 2, y, len(label) * 6.4 + 4, 16)
        elif t == "pills":
            k = item[1] if len(item) > 1 and isinstance(item[1], int) else 3
            pick = item[2] if len(item) > 2 and isinstance(item[2], int) else None
            pw = (width - (k - 1) * 8) / k
            for i in range(k):
                px = x + i * (pw + 8)
                out.append(rect(px, y, pw, h, WHITE, NAVY, 1.6, 15))
                out.append(rect(px + 14, y + 11, pw * 0.55, 8, DIM, "none", 0, 4))
                if pick == i:
                    self.click = (px, y, pw, h)
        elif t == "tabs":
            k = item[1] if len(item) > 1 and isinstance(item[1], int) else 3
            pick = item[2] if len(item) > 2 and isinstance(item[2], int) else None
            tw = min(120, (width - (k - 1) * 8) / k)
            for i in range(k):
                tx = x + i * (tw + 8)
                out.append(label_box(tx, y, tw, h, f"Tab {i + 1}", 11, NAVY if i == 0 else WHITE, NAVY, WHITE if i == 0 else NAVY, 15))
                if pick == i:
                    self.click = (tx, y, tw, h)
        elif t == "stepper":
            cur = item[1]
            k = 4
            gap = min(110, width / (k + 0.5))
            sx = x + (width - gap * (k - 1)) / 2
            for i in range(k):
                cx = sx + i * gap
                if i < k - 1:
                    out.append(line(cx + 12, y + 12, cx + gap - 12, y + 12, NAVY, 2 if i < cur else 1))
                out.append(circle(cx, y + 12, 11, NAVY if i <= cur else WHITE))
                out.append(text(cx, y + 16.5, "✓" if i < cur else str(i + 1), 11, WHITE if i <= cur else NAVY, 700))
        elif t == "chip":
            label = item[1]
            cw = len(label) * 6.6 + 28
            out.append(rect(x, y, cw, h, WHITE, NAVY, 1.6, 11))
            out.append(circle(x + 11, y + 11, 4, NAVY, "none", 0))
            out.append(text(x + 20, y + 15, label, 11, NAVY, 600, "start"))
            self._mark(item, x, y, cw, h)
        elif t == "banner":
            out.append(label_box(x, y, width, h, item[1] if len(item) > 1 else "Banner", 11, WHITE, NAVY, NAVY, 6, True))
            self._mark(item, x, y, width, h)
        elif t == "row":
            kids = item[1]
            weights = item[2] if len(item) > 2 else [1] * len(kids)
            total, cx = sum(weights), x
            for kid, wt in zip(kids, weights):
                kw = (width - 12 * (len(kids) - 1)) * wt / total
                self._item(out, kid, cx, y, kw, n)
                cx += kw + 12
        elif t == "table":
            rows = item[1] if len(item) > 1 else 4
            pick = item[2] if len(item) > 2 and isinstance(item[2], int) else None
            out.append(rect(x, y, width, h, WHITE, NAVY, 2, 0))
            out.append(text(x + 12, y + 20, "Table Header", 11, NAVY, 700, "start"))
            for i in range(rows):
                ry = y + 30 + i * 30
                out.append(line(x, ry, x + width, ry, NAVY, 1))
                out.append(rect(x + 12, ry + 11, width * 0.35, 8, DIM, "none", 0, 4))
                out.append(rect(x + width - 90, ry + 7, 74, 16, WHITE, NAVY, 1.4, 8))
                if pick == i:
                    self.click = (x + width - 90, ry + 7, 74, 16)
        elif t == "switch":
            out.append(text(x, y + 19, item[1] if len(item) > 1 and item[1] != "!" else "Switch", 12, NAVY, 600, "start"))
            sx = x + width - 56
            out.append(rect(sx, y + 3, 52, 26, NAVY, NAVY, 2, 13))
            out.append(circle(sx + 39, y + 16, 9, WHITE, "none", 0))
            self._mark(item, sx, y + 3, 52, 26)
        elif t == "msgs":
            out.append(rect(x + width * 0.45, y, width * 0.55, 30, NAVY, NAVY, 2, 10))
            out.append(text(x + width * 0.725, y + 19, "Question", 11, WHITE, 600))
            out.append(rect(x, y + 40, width * 0.7, 56, WHITE, NAVY, 2, 10))
            out.append(text(x + width * 0.35, y + 72, item[1] if len(item) > 1 else "Answer", 11, NAVY, 600))
        elif t == "code":
            out.append(label_box(x, y, width, h, "Code Snippet", 12, NAVY, NAVY, WHITE, 6))
        return y + h


# ---------------------------------------------------------------------------------------
# flows: user folder -> flow folder -> ordered steps (file name, caption, Frame)
# ---------------------------------------------------------------------------------------
P, D = "phone", "desk"
WIDGET = dict(nav="Chat Header", nav_right="Close")
SB = dict(sidebar=True)

FLOWS = {
    "1-shopper": {
        "1.1-ask-and-answer": [
            ("01-store-page", "Brand website", Frame(P, [("lines", 2), ("x", "Product Image", 170), ("lines", 3), ("space", 120), ("row", [("space",), ("box", "Launcher", 44, "!")], [3, 1])], nav="Store Navigation")),
            ("02-greeting", "Widget opens", Frame(P, [("box", "Greeting", 60), ("pills", 1, 0), ("pills", 1), ("pills", 1), ("space", 160), ("input", "Message Input")], **WIDGET)),
            ("03-type-question", "Shopper types", Frame(P, [("box", "Greeting", 60), ("space", 230), ("row", [("input", "Typed Question"), ("btn", "Send", 60, "!")], [4, 1])], **WIDGET)),
            ("04-answer", "Answer with source", Frame(P, [("msgs", "Answer"), ("chip", "Source", "!"), ("space", 150), ("input", "Message Input")], **WIDGET)),
            ("05-source-open", "Source clause opens", Frame(P, [("msgs", "Answer"), ("box", "Policy Clause", 120), ("lines", 1), ("space", 20), ("input", "Message Input")], **WIDGET)),
        ],
        "1.2-handoff": [
            ("01-not-covered", "Not in policy", Frame(P, [("msgs", "Not Covered Notice"), ("btn", "Talk to a Person", None, "!"), ("space", 170), ("input", "Message Input")], **WIDGET)),
            ("02-handoff-form", "Contact details", Frame(P, [("msgs", "Not Covered Notice"), ("input", "Email Input"), ("input", "Order Number Input"), ("btn", "Send to Team", None, "!")], **WIDGET)),
            ("03-sent", "Request sent", Frame(P, [("msgs", "Not Covered Notice"), ("box", "Confirmation", 70), ("space", 120), ("input", "Message Input")], **WIDGET)),
            ("04-reply-arrives", "Team reply arrives", Frame(P, [("box", "Confirmation", 60), ("box", "Team Reply", 90), ("space", 120), ("input", "Message Input")], **WIDGET)),
        ],
        "1.3-errors": [
            ("01-error-retry", "Something failed", Frame(P, [("msgs", "Error Message"), ("btn", "Retry", None, "!"), ("link", "Support Email"), ("space", 150), ("input", "Message Input")], **WIDGET)),
            ("02-offline", "Brand paused", Frame(P, [("x", "Offline Notice", 150), ("lines", 3), ("link", "Support Email")], **WIDGET)),
        ],
    },
    "2-brand-owner": {
        "2.1-sign-up": [
            ("01-landing", "Landing page", Frame(D, [("row", [("col",), ("x", "Illustration", 200)], [1, 1]), ("row", [("btn", "Primary Button", 160, "!"), ("btn2", "Secondary Button", 160)], [1, 1]), ("row", [("box", "Step 1", 70), ("box", "Step 2", 70), ("box", "Step 3", 70)])], nav="Top Navigation")),
            ("02-sign-up-form", "Sign-up form", Frame(D, [("space", 10), ("row", [("space",), ("input", "Brand Name Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("input", "Email Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("input", "Password Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("btn", "Create Account", None, "!"), ("space",)], [1, 2, 1]), ("row", [("space",), ("link", "Log In Link"), ("space",)], [1, 2, 1])])),
            ("03-field-error", "Inline error, input kept", Frame(D, [("space", 20), ("row", [("space",), ("input", "Brand Name Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("error", "Email Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("input", "Password Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("btn", "Create Account", None, "!"), ("space",)], [1, 2, 1])])),
            ("04-setup-starts", "Setup wizard opens", Frame(D, [("stepper", 0), ("row", [("input", "Input"), ("input", "Input")]), ("row", [("input", "Input"), ("x", "Logo", 80)]), ("space", 60), ("row", [("space",), ("btn", "Continue", None)], [3, 1])])),
        ],
        "2.2-log-in-and-reset": [
            ("01-log-in", "Log in", Frame(D, [("space", 20), ("row", [("space",), ("input", "Email Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("input", "Password Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("btn", "Log In"), ("space",)], [1, 2, 1]), ("row", [("space",), ("link", "Forgot Password Link", "!"), ("space",)], [1, 2, 1])])),
            ("02-forgot-password", "Request reset link", Frame(D, [("space", 40), ("row", [("space",), ("input", "Email Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("btn", "Send Reset Link", None, "!"), ("space",)], [1, 2, 1])])),
            ("03-link-sent", "Check your email", Frame(D, [("space", 40), ("row", [("space",), ("box", "Confirmation", 90), ("space",)], [1, 2, 1])])),
            ("04-new-password", "Set new password", Frame(D, [("space", 20), ("row", [("space",), ("input", "New Password Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("input", "Confirm Password Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("btn", "Save New Password", None, "!"), ("space",)], [1, 2, 1])])),
            ("05-home", "Back in the console", Frame(D, [("row", [("box", "Hero Card", 150), ("box", "Coverage Card", 150)], [3, 2]), ("row", [("box", "Card", 90), ("box", "Card", 90), ("box", "Card", 90)])], toast="Toast", **SB)),
        ],
        "2.3-setup-wizard": [
            ("01-brand", "Step 1 · Brand details", Frame(D, [("stepper", 0), ("row", [("input", "Input"), ("input", "Input")]), ("row", [("input", "Input"), ("x", "Logo Upload", 80)]), ("space", 40), ("row", [("space",), ("btn", "Continue", None, "!")], [3, 1])])),
            ("02-choose-method", "Step 2 · Choose input", Frame(D, [("stepper", 1), ("tabs", 3, 0), ("row", [("box", "Text Area", 180), ("box", "Coverage Card", 180)], [3, 2])])),
            ("03-paste-policies", "Step 2 · Paste and check", Frame(D, [("stepper", 1), ("tabs", 3), ("row", [("col",), ("box", "Coverage Card", 150)], [3, 2]), ("row", [("btn2", "Answer Missing Topic", None, "!"), ("btn", "Continue", None)], [1, 1])])),
            ("04-missing-topic", "Fill the gap", Frame(D, [("stepper", 1), ("tabs", 3), ("box", "Text Area", 190)], overlay=[("lines", 1), ("input", "Answer Input"), ("btn", "Save Answer", None, "!")])),
            ("05-test", "Step 3 · Try it", Frame(D, [("stepper", 2), ("row", [("box", "Chat Preview", 220), ("col2",)], [3, 2]), ("row", [("space",), ("btn", "Looks Good", None, "!")], [3, 1])])),
            ("06-install", "Step 4 · Install", Frame(D, [("stepper", 3), ("code",), ("row", [("space",), ("btn2", "Copy", 100)], [4, 1]), ("row", [("btn", "Check Installation", None, "!"), ("space",)], [1, 1]), ("lines", 2)])),
            ("07-detected", "Widget detected", Frame(D, [("stepper", 3), ("code",), ("chip", "Detected"), ("space", 40), ("row", [("space",), ("switch", "Go Live", "!")], [1, 1])])),
            ("08-go-live-confirm", "Confirm go live", Frame(D, [("stepper", 3), ("code",), ("space", 120)], overlay=[("lines", 2), ("row", [("btn2", "Cancel"), ("btn", "Go Live", None, "!")])])),
            ("09-live", "Live", Frame(D, [("space", 10), ("row", [("space",), ("x", "Success Illustration", 170), ("space",)], [1, 2, 1]), ("row", [("space",), ("btn", "Open Home", None, "!"), ("space",)], [1, 2, 1])])),
        ],
        "2.4-daily-inbox": [
            ("01-home", "Home: what needs me", Frame(D, [("row", [("box", "Hero Card", 120), ("box", "Coverage Card", 120)], [3, 2]), ("btn", "Open Inbox", 160, "!"), ("row", [("box", "Card", 90), ("box", "Card", 90), ("box", "Card", 90)])], **SB)),
            ("02-inbox-list", "Pick a conversation", Frame(D, [("tabs", 3), ("row", [("table", 6, 0), ("box", "Thread Area", 210)], [2, 3])], sidebar=1)),
            ("03-thread", "Read thread and sources", Frame(D, [("row", [("space",), ("btn", "Take Over", 110, "!"), ("btn2", "Resolve", 100)], [3, 1, 1]), ("row", [("table", 5), ("col3",)], [2, 3])], sidebar=1)),
            ("04-reply", "Write and send reply", Frame(D, [("row", [("space",), ("btn2", "Hand Back", 110), ("btn2", "Resolve", 100)], [3, 1, 1]), ("row", [("table", 5), ("col4",)], [2, 3])], sidebar=1)),
            ("05-reply-sent", "Reply sent", Frame(D, [("row", [("space",), ("btn2", "Hand Back", 110), ("btn2", "Resolve", 100, "!")], [3, 1, 1]), ("row", [("table", 5), ("box", "Thread With Reply", 200)], [2, 3])], toast="Toast", sidebar=1)),
            ("06-resolved", "Resolved, undo available", Frame(D, [("tabs", 3), ("row", [("table", 5), ("box", "Thread Area", 180)], [2, 3])], toast="Undo", sidebar=1)),
        ],
        "2.5-knowledge": [
            ("01-policy-list", "Policy list", Frame(D, [("row", [("space",), ("btn", "Add Policy", 120, "!")], [3, 1]), ("tabs", 3), ("table", 4)], sidebar=2)),
            ("02-add-policy", "Add a policy", Frame(D, [("tabs", 3), ("table", 4)], overlay=[("tabs", 3), ("input", "Name Input"), ("box", "Text Area", 70), ("btn", "Add Policy", None, "!")], sidebar=2)),
            ("03-ingesting", "Processing, then live", Frame(D, [("row", [("space",), ("btn", "Add Policy", 120)], [3, 1]), ("tabs", 3), ("table", 4, 0)], toast="Toast", sidebar=2)),
            ("04-version-history", "Version history", Frame(D, [("row", [("table", 4), ("col5",)], [3, 2])], sidebar=2)),
            ("05-restore-confirm", "Confirm restore", Frame(D, [("row", [("table", 4), ("box", "Versions", 200)], [3, 2])], overlay=[("lines", 2), ("row", [("btn2", "Cancel"), ("btn", "Restore", None, "!")])], sidebar=2)),
            ("06-unanswered", "Unanswered questions", Frame(D, [("tabs", 3, 2), ("table", 4, 0)], sidebar=2)),
            ("07-add-answer", "Add an answer", Frame(D, [("tabs", 3), ("table", 4)], overlay=[("box", "Question", 40), ("box", "Answer Area", 70), ("btn", "Save Answer", None, "!")], sidebar=2)),
            ("08-delete-confirm", "Confirm delete", Frame(D, [("tabs", 3), ("table", 4)], overlay=[("lines", 2), ("row", [("btn2", "Cancel"), ("danger", "Delete", None, "!")])], sidebar=2)),
            ("09-undo", "Deleted, undo for 10 s", Frame(D, [("tabs", 3), ("table", 3)], toast="Undo", sidebar=2)),
        ],
        "2.6-test": [
            ("01-test-page", "Test mode", Frame(D, [("banner", "Test Mode Banner"), ("row", [("space",), ("btn2", "New Conversation", 150, "!")], [3, 1]), ("row", [("box", "Chat Preview", 210), ("col2",)], [3, 2])], sidebar=3)),
            ("02-ask", "Ask a suggested question", Frame(D, [("banner", "Test Mode Banner"), ("row", [("box", "Empty Chat", 250), ("col6",)], [3, 2])], sidebar=3)),
            ("03-answer", "Answer with source", Frame(D, [("banner", "Test Mode Banner"), ("row", [("col7",), ("col2",)], [3, 2])], sidebar=3)),
            ("04-retrieved-text", "See what was retrieved", Frame(D, [("banner", "Test Mode Banner"), ("row", [("box", "Chat Preview", 250), ("box", "Retrieved Chunks", 250)], [3, 2])], sidebar=3)),
        ],
        "2.7-install": [
            ("01-copy-snippet", "Copy the snippet", Frame(D, [("code",), ("row", [("space",), ("btn2", "Copy", 100, "!")], [4, 1]), ("tabs", 2), ("lines", 3)], sidebar=4)),
            ("02-check", "Check installation", Frame(D, [("code",), ("tabs", 2), ("lines", 3), ("btn", "Check Installation", 180, "!")], sidebar=4)),
            ("03-not-detected", "Not detected: checklist", Frame(D, [("code",), ("chip", "Not Detected"), ("box", "Checklist", 110), ("btn", "Check Again", 160, "!")], sidebar=4)),
            ("04-detected", "Detected", Frame(D, [("code",), ("chip", "Detected"), ("x", "Widget Preview", 160)], sidebar=4)),
        ],
        "2.8-settings": [
            ("01-brand-widget", "Brand and widget", Frame(D, [("tabs", 3), ("row", [("col8",), ("x", "Live Preview", 230)], [1, 1])], sidebar=5)),
            ("02-saved", "Saved", Frame(D, [("tabs", 3), ("row", [("box", "Form", 230), ("x", "Live Preview", 230)], [1, 1])], toast="Toast", sidebar=5)),
            ("03-connections", "Connections", Frame(D, [("tabs", 3, 1), ("row", [("box", "Shopify Card", 80), ("btn", "Connect", 110, "!")], [4, 1]), ("row", [("box", "Email Card", 80), ("btn2", "Send Test", 110)], [4, 1])], sidebar=5)),
            ("04-connect-store", "Connect store", Frame(D, [("tabs", 3), ("box", "Shopify Card", 80), ("box", "Email Card", 80)], overlay=[("input", "Store Address Input"), ("btn", "Connect", None, "!")], sidebar=5)),
            ("05-connected", "Connected", Frame(D, [("tabs", 3), ("row", [("box", "Shopify Card", 80), ("danger", "Disconnect", 110, "!")], [4, 1]), ("chip", "Connected")], sidebar=5)),
            ("06-disconnect-confirm", "Confirm disconnect", Frame(D, [("tabs", 3), ("box", "Shopify Card", 80)], overlay=[("lines", 2), ("row", [("btn2", "Cancel"), ("danger", "Disconnect", None, "!")])], sidebar=5)),
            ("07-account", "Account", Frame(D, [("tabs", 3, 2), ("row", [("col9",), ("box", "Danger Zone", 180)], [1, 1])], sidebar=5)),
            ("08-delete-brand", "Type name to delete", Frame(D, [("tabs", 3), ("box", "Account Form", 180)], overlay=[("lines", 2), ("input", "Brand Name Input"), ("row", [("btn2", "Cancel"), ("danger", "Delete", None, "!")])], sidebar=5)),
        ],
        "2.9-pause-and-resume": [
            ("01-home-live", "Home, bot live", Frame(D, [("row", [("space",), ("switch", "Pause Bot", "!")], [1, 1]), ("row", [("box", "Hero Card", 140), ("box", "Coverage Card", 140)], [3, 2])], **SB)),
            ("02-pause-confirm", "Confirm pause", Frame(D, [("box", "Hero Card", 140)], overlay=[("lines", 2), ("row", [("btn2", "Cancel"), ("danger", "Pause", None, "!")])], **SB)),
            ("03-paused", "Paused banner", Frame(D, [("banner", "Paused Banner"), ("row", [("space",), ("btn", "Resume", 120, "!")], [3, 1]), ("box", "Hero Card", 140)], **SB)),
            ("04-live-again", "Live again", Frame(D, [("row", [("box", "Hero Card", 140), ("box", "Coverage Card", 140)], [3, 2])], toast="Toast", **SB)),
        ],
    },
    "3-resolv-team": {
        "3.1-ops": [
            ("01-ops-log-in", "Ops log in", Frame(D, [("space", 40), ("row", [("space",), ("input", "Ops Password Input"), ("space",)], [1, 2, 1]), ("row", [("space",), ("btn", "Log In", None, "!"), ("space",)], [1, 2, 1])], nav="Ops Navigation")),
            ("02-health", "Health", Frame(D, [("row", [("box", "Tile", 90), ("box", "Tile", 90), ("box", "Tile", 90)]), ("row", [("box", "Tile", 90), ("box", "Tile", 90), ("space",)])], nav="Ops Navigation", sidebar=0)),
            ("03-brands", "Brands", Frame(D, [("input", "Search Input"), ("table", 4, 0)], nav="Ops Navigation", sidebar=1)),
            ("04-pause-confirm", "Confirm pause", Frame(D, [("input", "Search Input"), ("table", 4)], overlay=[("lines", 2), ("row", [("btn2", "Cancel"), ("danger", "Pause", None, "!")])], nav="Ops Navigation", sidebar=1)),
            ("05-trace-search", "Find a request", Frame(D, [("row", [("input", "Request Id Input"), ("btn", "Search", 100, "!")], [4, 1]), ("box", "Empty Timeline", 200)], nav="Ops Navigation", sidebar=2)),
            ("06-trace-timeline", "Step timeline", Frame(D, [("row", [("input", "Request Id Input"), ("btn", "Search", 100)], [4, 1]), ("table", 5)], nav="Ops Navigation", sidebar=2)),
            ("07-quality", "Quality report", Frame(D, [("row", [("box", "Score Card", 110), ("box", "Score Card", 110)]), ("row", [("box", "Score Card", 110), ("box", "Score Card", 110)])], nav="Ops Navigation", sidebar=3)),
        ],
        "3.2-dev-loop": [
            ("01-start-services", "Start API, worker, web", Frame(D, [("box", "Terminal: API", 100), ("row", [("box", "Terminal: Worker", 100), ("box", "Terminal: Web", 100)]), ("chip", "Ready")], nav="Editor")),
            ("02-run-tests", "Run tests", Frame(D, [("box", "Terminal: Test Run", 200), ("chip", "All Passed")], nav="Editor")),
            ("03-run-evals", "Run knowledge evals", Frame(D, [("box", "Terminal: Eval Run", 150), ("row", [("box", "Score", 60), ("box", "Score", 60), ("box", "Score", 60)])], nav="Editor")),
            ("04-open-pr", "Open pull request", Frame(D, [("input", "Title Input"), ("box", "Description With Evidence", 150), ("btn", "Create Pull Request", 200, "!")], nav="Code Host")),
        ],
    },
}

# composite columns used above (kept here so the flow table stays readable)
COLS = {
    "col": [("lines", 3), ("space", 60)],
    "col2": [("pills", 1, None), ("pills", 1), ("pills", 1)],
    "col3": [("msgs", "Bot Answer"), ("chip", "Source"), ("box", "Handoff Reason", 50)],
    "col4": [("msgs", "Bot Answer"), ("row", [("input", "Reply Composer"), ("btn", "Reply", 80, "!")], [3, 1])],
    "col5": [("box", "Version", 50), ("row", [("box", "Version", 50), ("btn2", "Restore", 80, "!")], [2, 1]), ("box", "Version", 50)],
    "col6": [("pills", 1, 0), ("pills", 1), ("pills", 1)],
    "col7": [("msgs", "Answer"), ("chip", "Source"), ("link", "Show Retrieved Text", "!")],
    "col8": [("input", "Input"), ("input", "Input"), ("input", "Input"), ("btn", "Save Changes", None, "!")],
    "col9": [("input", "Email Input"), ("btn2", "Change Password"), ("btn2", "Log Out")],
}


def expand(item):
    if item[0] in COLS:
        return ("stack", COLS[item[0]])
    if item[0] == "row":
        return ("row", [expand(k) for k in item[1]]) + tuple(item[2:])
    return item


_orig_item, _orig_height = Frame._item, Frame._height


def _item(self, out, item, x, y, width, n):
    item = expand(item)
    if item[0] == "stack":
        yy = y
        for kid in item[1]:
            yy = _item(self, out, kid, x, yy, width, n) + 10
        return yy - 10
    if item[0] == "row":
        kids = item[1]
        weights = item[2] if len(item) > 2 else [1] * len(kids)
        total, cx, h = sum(weights), x, 0
        for kid, wt in zip(kids, weights):
            kw = (width - 12 * (len(kids) - 1)) * wt / total
            h = max(h, _item(self, out, kid, cx, y, kw, n) - y)
            cx += kw + 12
        return y + h
    if item[0] == "space" and len(item) == 1:
        return y
    return _orig_item(self, out, item, x, y, width, n)


def _height(item, width):
    item = expand(item)
    if item[0] == "stack":
        return sum(_height(k, width) + 10 for k in item[1]) - 10
    if item[0] == "row":
        return max([_height(k, width) for k in item[1]] or [0])
    if item[0] == "space" and len(item) == 1:
        return 0
    return _orig_height(item, width)


Frame._item, Frame._height = _item, staticmethod(_height)


# ---------------------------------------------------------------------------------------
# output
# ---------------------------------------------------------------------------------------
def svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<rect width="{w}" height="{h}" fill="#FFFFFF"/>{body}</svg>\n')


def step_svg(code, idx, caption, frame):
    W, H = FRAME[frame.kind]
    body = text(30, 34, f"{code} · {idx:02d}  {caption}", 15, NAVY, 700, "start")
    body += f'<g transform="translate(30,56)">{frame.draw(idx)}</g>'
    return svg(W + 60, H + 86, body)


def flow_svg(code, title, steps):
    kind = steps[0][2].kind
    W, H = FRAME[kind]
    s = 0.62 if kind == "phone" else 0.42
    fw, fh = W * s, H * s
    per_row = 5 if kind == "phone" else 4
    gap, vgap = 70, 96
    rows = (len(steps) + per_row - 1) // per_row
    cw = 40 + per_row * fw + (per_row - 1) * gap + 40
    ch = 90 + rows * (fh + vgap)
    body = text(40, 44, f"{code}  {title}", 20, NAVY, 700, "start")
    for i, (_, cap, fr) in enumerate(steps):
        r, c = divmod(i, per_row)
        x, y = 40 + c * (fw + gap), 80 + r * (fh + vgap)
        body += f'<g transform="translate({x},{y}) scale({s})">{fr.draw(i + 1)}</g>'
        body += text(x + fw / 2, y + fh + 22, f"{i + 1:02d}  {cap}", 12, NAVY, 600)
        if i + 1 < len(steps):
            if c + 1 < per_row:
                ax, ay = x + fw + 10, y + fh / 2
                body += line(ax, ay, ax + gap - 20, ay, ACC, 2.5)
                body += f'<polygon points="{ax + gap - 14},{ay} {ax + gap - 24},{ay - 6} {ax + gap - 24},{ay + 6}" fill="{ACC}"/>'
            else:
                # elbow connector: down from this frame, back to the left, down into the next row
                sx, ty = x + fw / 2, y + fh + vgap
                mid = y + fh + 48
                ex = 40 + fw / 2
                body += (f'<path d="M{sx},{y + fh + 32} L{sx},{mid} L{ex},{mid} L{ex},{ty - 10}" '
                         f'fill="none" stroke="{ACC}" stroke-width="2.5"/>')
                body += f'<polygon points="{ex},{ty - 2} {ex - 6},{ty - 12} {ex + 6},{ty - 12}" fill="{ACC}"/>'
    return svg(int(cw), int(ch), body)


def render_png(svg_path, png_path):
    edge = shutil.which("msedge") or r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    head = svg_path.read_text(encoding="utf-8")[:200]
    w = int(head.split('width="')[1].split('"')[0])
    h = int(head.split('height="')[1].split('"')[0])
    subprocess.run([edge, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--force-device-scale-factor=2", f"--window-size={w},{h}",
                    f"--user-data-dir={png_path.parent / '.edge'}",
                    f"--screenshot={png_path}", svg_path.resolve().as_uri()],
                   check=False, capture_output=True, timeout=60)
    # the Edge launcher returns before the screenshot is written: wait for the file
    for _ in range(100):
        if png_path.exists() and png_path.stat().st_size > 0:
            time.sleep(0.2)
            return True
        time.sleep(0.2)
    return False


def main():
    out = Path(sys.argv[1])
    png = "--png" in sys.argv
    titles = {
        "1.1-ask-and-answer": "Shopper · Ask and get an answer", "1.2-handoff": "Shopper · Hand off to a person",
        "1.3-errors": "Shopper · Errors and offline", "2.1-sign-up": "Brand owner · Sign up",
        "2.2-log-in-and-reset": "Brand owner · Log in and reset password", "2.3-setup-wizard": "Brand owner · Setup wizard to go live",
        "2.4-daily-inbox": "Brand owner · Daily work in the Inbox", "2.5-knowledge": "Brand owner · Manage knowledge",
        "2.6-test": "Brand owner · Test answers", "2.7-install": "Brand owner · Install the widget",
        "2.8-settings": "Brand owner · Settings", "2.9-pause-and-resume": "Brand owner · Pause and resume the bot",
        "3.1-ops": "Resolv team · Ops console", "3.2-dev-loop": "Resolv team · Development loop",
    }
    made = []
    for user, flows in FLOWS.items():
        for flow, steps in flows.items():
            folder = out / user / flow
            folder.mkdir(parents=True, exist_ok=True)
            code = flow.split("-")[0]
            for i, (name, cap, fr) in enumerate(steps, start=1):
                p = folder / f"{name}.svg"
                p.write_text(step_svg(code, i, cap, fr), encoding="utf-8")
                made.append(p)
            p = folder / "_flow.svg"
            p.write_text(flow_svg(code, titles[flow], steps), encoding="utf-8")
            made.append(p)
    if png:
        failed = [p for p in made if not render_png(p, p.with_suffix(".png"))]
        for p in made:
            if p not in failed:
                p.unlink()
        if failed:
            print("PNG not rendered (SVG kept):", *failed, sep="\n  ")
        for d in out.rglob(".edge"):
            shutil.rmtree(d, ignore_errors=True)
    print(f"{len(made)} files")


if __name__ == "__main__":
    main()
