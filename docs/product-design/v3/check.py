"""Rule checks for the v3 design system.

Run: python docs/product-design/v3/check.py
Exits 0 and prints OK when every rule holds.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOKENS = ROOT / "foundations" / "tokens.css"

REQUIRED = [
    "ink", "ink-800", "ink-600", "ink-400", "ink-200", "ink-100", "canvas", "paper",
    "lime", "lime-50", "lime-200", "lime-600", "lime-900",
    "line", "muted", "error", "on-error",
    "font-serif", "font-sans", "font-button", "font-mono",
    "r-sm", "r-md", "r-lg", "r-xl",
    "shadow-1", "shadow-2", "dur-fast", "dur-base",
]
# two tones only: ink and lime, errors included
PALETTE = {"ink": "#0F0F0F", "lime": "#DCF58F", "canvas": "#F4F5F7", "paper": "#FFFFFF"}
BANNED = ["sky", "sky-press", "tint-amber", "tint-blue", "tint-green"]
# text colour on background colour, both token names
CONTRAST_PAIRS = [("ink", "canvas"), ("ink", "lime"), ("ink-600", "paper"), ("ink-600", "canvas"),
                  ("paper", "ink"), ("lime", "ink"), ("lime-900", "lime-50"), ("lime-900", "lime"),
                  ("ink-800", "ink-100")]
COLOUR_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(")


def tokens() -> dict[str, str]:
    text = TOKENS.read_text(encoding="utf-8")
    return {m[1]: m[2].strip() for m in re.finditer(r"--([a-z0-9-]+)\s*:\s*([^;]+);", text)}


def luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    chans = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in chans]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    la, lb = sorted([luminance(a), luminance(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def main() -> int:
    errors: list[str] = []
    if not TOKENS.exists():
        print(f"FAIL: {TOKENS} missing")
        return 1
    t = tokens()
    errors += [f"missing token --{n}" for n in REQUIRED if n not in t]
    errors += [f"--{n} must not exist (two-tone palette)" for n in BANNED if n in t]
    errors += [f"--{k} is {t.get(k)}, spec says {v}" for k, v in PALETTE.items()
               if t.get(k, "").upper() != v]
    for fg, bg in CONTRAST_PAIRS:
        if fg in t and bg in t and t[fg].startswith("#") and t[bg].startswith("#"):
            ratio = contrast(t[fg], t[bg])
            if ratio < 4.5:
                errors.append(f"contrast --{fg} on --{bg} is {ratio:.2f}, needs 4.5")
    for f in ROOT.rglob("*"):
        if f.suffix not in {".css", ".html"} or f == TOKENS or "png" in f.parts:
            continue
        text = f.read_text(encoding="utf-8")
        if f.suffix == ".html":
            # only styling counts: <style> blocks, style="" and fill/stroke attributes; page text like "#1042" is content
            styled = re.findall(r"<style[^>]*>(.*?)</style>|style=\"([^\"]*)\"|(?:fill|stroke)=\"([^\"]*)\"", text, re.S)
            chunks = ["".join(g) for g in styled]
        else:
            chunks = [text]
        for chunk in chunks:
            if COLOUR_LITERAL.search(chunk):
                errors.append(f"colour literal in {f.relative_to(ROOT)}: {COLOUR_LITERAL.search(chunk)[0]}")
        for n, line in enumerate(text.splitlines(), 1):
            if "@keyframes" in line and "reduced-motion" not in f.read_text(encoding="utf-8"):
                errors.append(f"{f.relative_to(ROOT)} animates without a reduced-motion rule")
                break
    for e in errors:
        print("FAIL:", e)
    if not errors:
        print("OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
