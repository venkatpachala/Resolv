"""A web page, PDF or pasted text -> plain text with '# ' headings, menus and scripts left out."""
from __future__ import annotations

import io
import re
from html.parser import HTMLParser
from typing import List, Tuple

PDF_MAX_BYTES = 8 * 1024 * 1024
PDF_MAX_PAGES = 200
_SKIP = {"script", "style", "noscript", "svg", "template", "nav", "header", "footer", "select", "button", "iframe"}
_BLOCK = {"p", "div", "section", "article", "li", "ul", "ol", "tr", "table", "br", "h1", "h2", "h3", "h4", "h5", "h6",
          "dt", "dd", "summary", "details", "blockquote", "main"}


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: List[str] = []
        self.main: List[str] = []
        self.links: List[Tuple[str, str]] = []
        self.skipping: List[str] = []
        self.in_main = 0
        self.href: str | None = None
        self.link_text = ""
        self.title = ""
        self.in_title = False

    def _add(self, text: str) -> None:
        self.out.append(text)
        if self.in_main:
            self.main.append(text)

    def handle_starttag(self, tag, attrs):
        if tag == "a":  # links are wanted from menus and footers too: that is where policies are linked
            self.href, self.link_text = dict(attrs).get("href") or "", ""
        if tag == "title" and not self.title:
            self.in_title = True
        if tag in _SKIP:
            self.skipping.append(tag)
        if self.skipping:
            return
        if tag == "main":
            self.in_main += 1
        if tag in _BLOCK:
            self._add("\n")
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._add("# ")
        elif tag == "li":
            self._add("- ")
        elif tag in {"td", "th"}:
            self._add(" | ")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "a" and self.href is not None:
            self.links.append((self.href, " ".join(self.link_text.split())))
            self.href = None
        if tag in self.skipping:
            while self.skipping and self.skipping.pop() != tag:
                pass
            return
        if self.skipping:
            return
        if tag in _BLOCK:
            self._add("\n")
        if tag == "main" and self.in_main:
            self.in_main -= 1

    def handle_data(self, data):
        if self.in_title:
            self.title += data
            return
        if self.href is not None:
            self.link_text += data
        if not self.skipping:
            self._add(re.sub(r"\s+", " ", data))


def tidy(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "").replace("\u00a0", " ").replace("\u200b", "")
    lines: List[str] = []
    for line in text.split("\n"):
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line in {"#", "-", "|"} or (lines and line and line == lines[-1]):
            continue
        if line or (lines and lines[-1]):
            lines.append(line)
    return "\n".join(lines).strip()


def html(markup: str) -> Tuple[str, str, List[Tuple[str, str]]]:
    """(text, page title, links as (href, words))."""
    reader = _Reader()
    reader.feed(markup)
    reader.close()
    main = tidy("".join(reader.main))
    return (main if len(main) > 80 else tidy("".join(reader.out))), " ".join(reader.title.split()), reader.links


def pdf(data: bytes) -> str:
    if len(data) > PDF_MAX_BYTES:
        raise ValueError("Use a PDF up to 8 MB.")
    if not data.lstrip().startswith(b"%PDF-"):
        raise ValueError("That file isn't a PDF.")
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        count = len(reader.pages)
        text = "" if count > PDF_MAX_PAGES else "\n\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:
        raise ValueError("We couldn't open that PDF. If it has a password, save a copy without one.") from None
    if count > PDF_MAX_PAGES:
        raise ValueError("Use a PDF with up to 200 pages.")
    if len(text.strip()) < 40:
        raise ValueError("This PDF has no searchable text. Paste the text instead.")
    return tidy(text)
