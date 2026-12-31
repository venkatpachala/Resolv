"""Shared helpers for knowledge tests and the live-path eval: tiny PDF builders and dataset loading."""
from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

HERE = Path(__file__).resolve().parent
POLICY_DIR = HERE / "policies"


def load_dataset() -> Dict[str, Any]:
    return json.loads((HERE / "dataset.json").read_text(encoding="utf-8"))


def brand_pdf_path(brand: str) -> Path:
    return HERE / load_dataset()["brands"][brand]


def pdf_text(path: Path) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)


def pdf_pages(path: Path) -> List[str]:
    return [page.extract_text() or "" for page in PdfReader(str(path)).pages]


def _font() -> DictionaryObject:
    return DictionaryObject({NameObject("/Font"): DictionaryObject({
        NameObject("/F1"): DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica")})})})


def text_pdf(text: str) -> bytes:
    """One page holding a single line of text."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    page[NameObject("/Resources")] = _font()
    safe = re.sub(r"[()\\]", " ", text)
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 50 700 Td ({safe}) Tj ET".encode())
    page[NameObject("/Contents")] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def blank_pdf(pages: int = 1) -> bytes:
    """Pages with no text at all, like a scan with no OCR layer."""
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
