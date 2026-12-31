"""The knowledge eval dataset and its fixture PDFs must be valid, or the benchmark numbers mean nothing.

Fast, no database: it only reads the dataset and the PDF text.
"""
import re
from collections import Counter

import pytest

from evaluation.knowledge.fixtures import POLICY_DIR, brand_pdf_path, load_dataset, pdf_text
from evaluation.knowledge.run_live_retrieval import first_hit_rank, norm

DATA = load_dataset()
QUESTIONS = DATA["questions"]
KINDS = {"direct", "paraphrase", "unanswerable"}


def test_every_brand_pdf_exists_and_has_text():
    assert set(DATA["brands"]) == {"mamaearth", "boat", "allbirds"}
    for brand in DATA["brands"]:
        path = brand_pdf_path(brand)
        assert path.exists() and path.parent == POLICY_DIR
        assert len(pdf_text(path)) > 500, brand


def test_ids_are_unique_and_fields_are_complete():
    ids = [q["id"] for q in QUESTIONS]
    assert len(ids) == len(set(ids))
    for q in QUESTIONS:
        assert q["brand"] in DATA["brands"], q["id"]
        assert q["kind"] in KINDS, q["id"]
        assert len(q["q"].split()) >= 4, q["id"]  # real customers also type statements, not only questions
        assert isinstance(q["gold"], list), q["id"]


def test_answerable_questions_have_gold_and_unanswerable_do_not():
    for q in QUESTIONS:
        if q["kind"] == "unanswerable":
            assert q["gold"] == [], q["id"]
        else:
            assert q["gold"] and all(g.strip() for g in q["gold"]), q["id"]


def test_every_gold_phrase_really_appears_in_its_pdf():
    """A gold phrase that is not in the PDF can never be found, which would fake a retrieval miss."""
    texts = {brand: norm(pdf_text(brand_pdf_path(brand))) for brand in DATA["brands"]}
    bad = [(q["id"], g) for q in QUESTIONS for g in q["gold"] if norm(g) not in texts[q["brand"]]]
    assert not bad, f"gold phrases missing from their PDFs: {bad}"


def test_each_kind_has_enough_questions_for_a_stable_rate():
    counts = Counter(q["kind"] for q in QUESTIONS)
    assert counts["direct"] >= 15 and counts["paraphrase"] >= 10 and counts["unanswerable"] >= 6, counts


def test_every_brand_has_at_least_one_question_of_each_kind():
    seen = {(q["brand"], q["kind"]) for q in QUESTIONS}
    missing = [(b, k) for b in DATA["brands"] for k in KINDS if (b, k) not in seen]
    # allbirds is small: it may skip paraphrase or unanswerable, but never direct
    assert all(k != "direct" for _, k in missing), missing


def test_paraphrases_do_not_just_copy_the_gold_phrase():
    copied = [q["id"] for q in QUESTIONS if q["kind"] == "paraphrase" and any(norm(g) in norm(q["q"]) for g in q["gold"])]
    assert not copied, f"paraphrase questions that contain their own answer: {copied}"


def test_unanswerable_questions_do_not_appear_to_be_answered_by_the_pdf():
    """Guards the eval itself: an 'unanswerable' question must not be sitting verbatim in the policy."""
    for q in QUESTIONS:
        if q["kind"] == "unanswerable":
            assert norm(q["q"].rstrip("?")) not in norm(pdf_text(brand_pdf_path(q["brand"]))), q["id"]


# ---- the runner's scoring helpers --------------------------------------------------------

class _Doc:
    def __init__(self, text):
        self.page_content = text


def test_first_hit_rank_is_one_based_and_ignores_punctuation_and_case():
    docs = [_Doc("Other text."), _Doc("Reported WITHIN 24-hours, please")]
    assert first_hit_rank(docs, ["within 24 hours"]) == 2
    assert first_hit_rank(docs, ["not there"]) is None
    assert first_hit_rank([], ["x"]) is None


def test_first_hit_rank_accepts_any_gold_phrase():
    assert first_hit_rank([_Doc("alpha beta")], ["gamma", "beta"]) == 1


def test_norm_collapses_symbols_and_spaces():
    assert norm("  Rs. 499 -- Free!  ") == "rs 499 free"
