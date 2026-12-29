
"""The knowledge-eval ratchet: retrieval quality may only stay equal or improve.

Unit tests pin the comparison rules. The last test runs the real eval (no model,
no key, deterministic) and checks it against evaluation/knowledge/thresholds.json.
"""
import copy

from evaluation.knowledge.ratchet import check, load_thresholds, raised, run_summary

BASE = {
    "direct": {"n": 17, "hit@1": 0.65, "hit@3": 0.94, "hit@4": 0.94, "mrr": 0.78, "miss": 0.06},
    "paraphrase": {"n": 11, "hit@1": 0.18, "hit@3": 0.27, "hit@4": 0.27, "mrr": 0.23, "miss": 0.73},
    "unanswerable": {"n": 8, "false_evidence_rate": 0.38},
}
LOCKS = {
    "metrics": {
        "direct.hit@4": {"value": 0.94, "better": "higher"},
        "paraphrase.hit@4": {"value": 0.27, "better": "higher"},
        "paraphrase.miss": {"value": 0.73, "better": "lower"},
        "unanswerable.false_evidence_rate": {"value": 0.38, "better": "lower"},
    }
}


def test_same_numbers_pass():
    assert check(BASE, LOCKS) == []


def test_drop_in_a_higher_is_better_metric_fails_and_names_it():
    run = copy.deepcopy(BASE)
    run["paraphrase"]["hit@4"] = 0.18
    failures = check(run, LOCKS)
    assert len(failures) == 1
    assert "paraphrase.hit@4" in failures[0]
    assert "0.27" in failures[0] and "0.18" in failures[0]


def test_rise_in_a_lower_is_better_metric_fails():
    run = copy.deepcopy(BASE)
    run["unanswerable"]["false_evidence_rate"] = 0.5
    failures = check(run, LOCKS)
    assert [f for f in failures if "unanswerable.false_evidence_rate" in f]


def test_improvements_pass_and_raise_only_moves_forward():
    run = copy.deepcopy(BASE)
    run["paraphrase"]["hit@4"] = 0.64      # better
    run["unanswerable"]["false_evidence_rate"] = 0.12  # better
    assert check(run, LOCKS) == []
    new = raised(run, LOCKS)
    assert new["metrics"]["paraphrase.hit@4"]["value"] == 0.64
    assert new["metrics"]["unanswerable.false_evidence_rate"]["value"] == 0.12
    worse = copy.deepcopy(BASE)
    worse["direct"]["hit@4"] = 0.80
    assert raised(worse, LOCKS)["metrics"]["direct.hit@4"]["value"] == 0.94  # never lowered


def test_a_locked_metric_missing_from_the_run_fails():
    run = copy.deepcopy(BASE)
    del run["paraphrase"]["miss"]
    failures = check(run, LOCKS)
    assert [f for f in failures if "paraphrase.miss" in f and "missing" in f]


def test_live_retrieval_has_not_regressed():
    failures = check(run_summary(), load_thresholds())
    assert failures == [], "Retrieval got worse:\n" + "\n".join(failures)
