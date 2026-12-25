"""Policy chunker. Pure functions on real brand policy text (no database, no model).

Tests marked xfail describe the behaviour a customer-facing policy bot needs. They fail today
(strict=True), so fixing the chunker turns them into errors that say: remove the marker.
"""
import re

import pytest
from langchain_core.documents import Document

from evaluation.knowledge.fixtures import POLICY_DIR, pdf_pages
from rag.chunking import create_policy_chunks, split_text_by_clauses

BRANDS = ["mamaearth-refund-policy.pdf", "boat-return-policy.pdf", "allbirds-returns-policy.pdf"]


def _chunks(name):
    pages = [Document(page_content=text, metadata={"page": i + 1}) for i, text in enumerate(pdf_pages(POLICY_DIR / name))]
    return pages, create_policy_chunks(pages)


def _words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


@pytest.mark.xfail(strict=True, reason="chunker drops blocks under 20 chars and a short preamble (e.g. a dated header line)")
@pytest.mark.parametrize("name", BRANDS)
def test_no_policy_text_is_lost(name):
    pages, chunks = _chunks(name)
    kept = set(_words(" ".join(c.page_content for c in chunks)))
    missing = [w for page in pages for w in _words(page.page_content) if w not in kept]
    assert not missing, f"words dropped by the chunker: {missing[:10]}"


@pytest.mark.xfail(strict=True, reason="a short rule such as '2. No returns.' (under 20 chars) is silently dropped")
def test_short_policy_rule_is_not_dropped():
    text = "1. Items can be returned within fifteen days of delivery.\n2. No returns.\n3. Refunds go to the original payment method."
    joined = " ".join(c.page_content.lower() for c in split_text_by_clauses(text, 1))
    assert "no returns" in joined


@pytest.mark.parametrize("name", BRANDS)
def test_every_chunk_keeps_its_page_number(name):
    _, chunks = _chunks(name)
    assert chunks
    assert all(isinstance(c.metadata.get("page"), int) and c.metadata["page"] >= 1 for c in chunks)


def test_empty_and_whitespace_pages_make_no_chunks():
    assert split_text_by_clauses("", 1) == []
    assert split_text_by_clauses("   \n\n  ", 1) == []
    assert create_policy_chunks([Document(page_content="", metadata={"page": 1})]) == []


def test_text_without_numbered_headings_becomes_one_chunk():
    text = "Items can be returned within fifteen days. Refunds go to the original payment method."
    chunks = split_text_by_clauses(text, 3)
    assert len(chunks) == 1
    assert chunks[0].metadata["page"] == 3
    assert "original payment method" in chunks[0].page_content


def test_nul_bytes_and_runs_of_blank_lines_are_cleaned():
    chunks = split_text_by_clauses("Returns\x00 are  allowed.\n\n\n\nWithin 7 days.", 1)
    joined = " ".join(c.page_content for c in chunks)
    assert "\x00" not in joined
    assert "\n\n\n" not in joined


@pytest.mark.xfail(strict=True, reason="chunker splits on every numbered list item, so heading-only chunks exist")
@pytest.mark.parametrize("name", BRANDS)
def test_no_heading_only_chunks(name):
    _, chunks = _chunks(name)
    tiny = [c.page_content for c in chunks if len(c.page_content) < 60]
    assert not tiny, f"{len(tiny)} tiny chunks, e.g. {tiny[:3]}"


@pytest.mark.xfail(strict=True, reason="a list item loses the section it belongs to, so 'Opened products' has no context")
def test_list_item_keeps_its_section_heading():
    _, chunks = _chunks("mamaearth-refund-policy.pdf")
    item = next(c for c in chunks if "opened, used or altered" in c.page_content.lower())
    assert "will not be accepted" in item.page_content.lower() or "not accept" in item.page_content.lower()


@pytest.mark.xfail(strict=True, reason="clause labels are list positions (1, 2, 3...) and repeat, so citations are ambiguous")
@pytest.mark.parametrize("name", BRANDS)
def test_citation_labels_are_unique_within_a_document(name):
    _, chunks = _chunks(name)
    labels = [(c.metadata["page"], c.metadata.get("clause")) for c in chunks]
    assert len(labels) == len(set(labels))
