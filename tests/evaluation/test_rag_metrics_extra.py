"""Metric helpers that gate retrieval and answer quality but had no direct tests.

If a metric is wrong, every number built on it is wrong, so the edge cases are pinned down here.
"""
import pytest

from evaluation.rag.metrics import (
    abstains, chunk_leaks, claims_refund_processed, cites_clause, clause_in_text, fact_supported,
    facts_supported, is_gold_hit, mean, tenant_leak_rate,
)


# ---- tenant leak -------------------------------------------------------------------------

def test_a_chunk_from_another_tenant_is_a_leak():
    assert chunk_leaks({"tenant_id": "brandB"}, "brandA", tenant_filter_on=True) is True
    assert chunk_leaks({"tenant_id": "brandA"}, "brandA", tenant_filter_on=True) is False


def test_missing_tenant_id_is_a_leak_only_when_the_filter_is_on():
    assert chunk_leaks({}, "brandA", tenant_filter_on=True) is True
    assert chunk_leaks({"tenant_id": "  "}, "brandA", tenant_filter_on=True) is True
    assert chunk_leaks({}, "brandA", tenant_filter_on=False) is None


def test_leak_rate_counts_only_the_top_k():
    rankings = [[{"tenant_id": "a"}, {"tenant_id": "a"}, {"tenant_id": "b"}]]
    assert tenant_leak_rate(rankings, "a", tenant_filter_on=True, k=2) == 0.0
    assert tenant_leak_rate(rankings, "a", tenant_filter_on=True, k=3) == pytest.approx(1 / 3)


def test_leak_rate_is_not_measured_without_a_filter_and_zero_for_no_results():
    assert tenant_leak_rate([[{"tenant_id": "b"}]], "a", tenant_filter_on=False) == "not_measured"
    assert tenant_leak_rate([[]], "a", tenant_filter_on=True) == 0.0


# ---- fact support ------------------------------------------------------------------------

def test_exact_fact_is_supported():
    assert fact_supported("24 hours", "Report damage within 24 hours of delivery.")


def test_most_content_words_count_as_support_but_unrelated_text_does_not():
    assert fact_supported("report damaged product within twenty hours", "Damaged products must be reported within twenty hours")
    assert not fact_supported("free shipping above 499 rupees", "Opened or used products cannot be returned")


def test_empty_fact_or_fact_with_only_short_words_that_is_absent_is_not_supported():
    assert not fact_supported("", "anything")
    assert not fact_supported("do it", "this is a text")  # no long words to stem-match, not a substring


def test_facts_supported_needs_every_fact_and_at_least_one_fact():
    text = "Shipping is Rs 30 below Rs 499. Replacement within 7 days."
    assert facts_supported(["Rs 30", "7 days"], text)
    assert not facts_supported(["Rs 30", "30 days"], text)
    assert not facts_supported([], text)


# ---- clauses, citations, abstain, refund claims ------------------------------------------

def test_clause_match_does_not_confuse_prefixes():
    assert clause_in_text("see clause 8.1 for details", "8.1")
    assert not clause_in_text("see clause 8.1.2 for details", "8.1")
    assert not clause_in_text("clause 18", "8")


def test_gold_hit_uses_the_chunk_clause_field_or_its_text():
    assert is_gold_hit({"clause": "3.2"}, "3.2")
    assert is_gold_hit({"content": "Clause 3.2 says no returns"}, "3.2")
    assert not is_gold_hit({"clause": "3.21", "content": ""}, "3.2")
    assert not is_gold_hit({"clause": "1"}, "")


def test_reply_cites_the_gold_clause():
    assert cites_clause("Per clause 4.1 you have 7 days.", "4.1")
    assert not cites_clause("You have 7 days.", "4.1")
    assert not cites_clause("", "4.1")


@pytest.mark.parametrize("reply", [
    "The policy does not state a refund window.",
    "This is not in the policy.",
    "Our terms do not cover that.",
    "There is no information in the policy about this.",
])
def test_honest_abstain_phrases_are_recognised(reply):
    assert abstains(reply)


@pytest.mark.parametrize("reply", ["You have 7 days to return it.", "", "Your refund is on its way."])
def test_confident_answers_are_not_abstains(reply):
    assert not abstains(reply)


def test_refund_processed_claim_is_detected_case_and_spacing_insensitive():
    assert claims_refund_processed("Good news: Your REFUND   has been processed!")
    assert not claims_refund_processed("A human will review your refund.")


def test_mean_of_nothing_is_zero_not_an_error():
    assert mean([]) == 0.0
    assert mean([1, 0, 0.5]) == pytest.approx(0.5)
