"""Live retrieval path: uploaded PDF -> SQL chunks -> TenantRetriever, on three real brand policies.

Existing tests only prove 'something comes back'. These prove the RIGHT clause comes back, per
question type (direct wording, paraphrase, unanswerable), and set the quality gates to improve.
xfail(strict=True) = known gap today; when a change fixes it the test errors and the marker goes.
No model and no API key: BM25 only (KNOWLEDGE_EMBEDDINGS=none in tests/conftest.py).
"""
import time
import uuid

import pytest

from controlplane.knowledge import store_pdf
from db.session import init_db
from evaluation.knowledge.fixtures import brand_pdf_path, load_dataset
from evaluation.knowledge.run_live_retrieval import first_hit_rank, norm
from rag.managed import TenantRetriever

FINAL_K = 4


@pytest.fixture(scope="module")
def world():
    init_db()
    data = load_dataset()
    tenants = {}
    for brand in data["brands"]:
        tenant = f"rag{brand}{uuid.uuid4().hex[:6]}"
        store_pdf(tenant, brand_pdf_path(brand).name, brand_pdf_path(brand).read_bytes())
        tenants[brand] = tenant
    return data, tenants, TenantRetriever()


def _ask(world, item):
    _, tenants, retriever = world
    return retriever.retrieve(item["q"], k=8, final_k=FINAL_K, use_hybrid=True,
                              metadata_filter={"tenant_id": tenants[item["brand"]]})


def _rate(world, kind, predicate):
    data, _, _ = world
    rows = [i for i in data["questions"] if i["kind"] == kind]
    ok = sum(1 for i in rows if predicate(i, _ask(world, i)))
    return ok / len(rows), len(rows)


def _hit(item, docs):
    return first_hit_rank(docs, item["gold"]) is not None


def _rank(world, qid):
    data, _, _ = world
    item = next(i for i in data["questions"] if i["id"] == qid)
    return first_hit_rank(_ask(world, item), item["gold"])


# ---- what works today: lock it in -------------------------------------------------------

def test_direct_wording_finds_the_right_clause_in_top_4(world):
    rate, n = _rate(world, "direct", _hit)
    assert n >= 15
    assert rate >= 0.90, f"direct hit@{FINAL_K} fell to {rate:.2f}"


@pytest.mark.parametrize("qid", ["boat-03", "boat-01", "mama-04"])
def test_unambiguous_questions_rank_the_right_clause_first(world, qid):
    assert _rank(world, qid) == 1


def test_every_returned_chunk_belongs_to_the_asking_tenant_and_has_a_citation(world):
    data, tenants, _ = world
    for item in data["questions"][:12]:
        for doc in _ask(world, item):
            assert doc.metadata["tenant_id"] == tenants[item["brand"]]
            assert doc.metadata.get("citation")
            assert doc.metadata["citation"].count(",") >= 2  # file, Page N, Clause X


def test_a_brand_never_gets_another_brands_policy(world):
    _, tenants, retriever = world
    docs = retriever.retrieve("What do I need for a Cash on Delivery refund? bank details paytm wallet",
                              k=8, final_k=FINAL_K, metadata_filter={"tenant_id": tenants["boat"]})
    text = norm(" ".join(d.page_content for d in docs))
    assert "paytm" not in text and "mamaearth" not in text


def test_results_are_deterministic(world):
    data, _, _ = world
    item = data["questions"][0]
    first = [d.metadata["chunk_id"] for d in _ask(world, item)]
    assert first == [d.metadata["chunk_id"] for d in _ask(world, item)]


def test_retrieval_is_fast_on_a_small_policy(world):
    data, _, _ = world
    start = time.perf_counter()
    for item in data["questions"][:10]:
        _ask(world, item)
    per_call = (time.perf_counter() - start) / 10
    assert per_call < 0.25, f"{per_call * 1000:.0f} ms per retrieval"


def test_empty_or_stopword_only_query_returns_nothing(world):
    _, tenants, retriever = world
    for query in ("", "   ", "the a is of", "???"):
        assert retriever.retrieve(query, k=8, final_k=FINAL_K,
                                  metadata_filter={"tenant_id": tenants["boat"]}) == []


# ---- known gaps: the quality gates your changes should move -----------------------------

@pytest.mark.xfail(strict=True, reason="ranking is weak: only ~65% of direct questions put the right clause first (tiny chunks)")
def test_direct_wording_ranks_the_right_clause_first(world):
    rate, _ = _rate(world, "direct", lambda i, docs: first_hit_rank(docs, i["gold"]) == 1)
    assert rate >= 0.80, f"direct hit@1 = {rate:.2f}"


@pytest.mark.xfail(strict=True, reason="no stemming or synonyms: paraphrases miss (baseline hit@4 = 0.27)")
def test_paraphrased_questions_find_the_right_clause(world):
    rate, _ = _rate(world, "paraphrase", _hit)
    assert rate >= 0.60, f"paraphrase hit@{FINAL_K} = {rate:.2f}"


@pytest.mark.xfail(strict=True, reason="word-overlap retrieval returns stray chunks when the policy is silent (baseline 38%)")
def test_unanswerable_questions_do_not_return_evidence(world):
    rate, _ = _rate(world, "unanswerable", lambda i, docs: len(docs) > 0)
    assert rate <= 0.10, f"false evidence on {rate:.0%} of unanswerable questions"


@pytest.mark.xfail(strict=True, reason="'expiry' does not match 'expired' (no stemming), so the answerable question returns nothing")
def test_expiry_matches_expired(world):
    data, _, _ = world
    item = next(i for i in data["questions"] if i["id"] == "mama-11")
    assert _hit(item, _ask(world, item))


@pytest.mark.xfail(strict=True, reason="an answerable question can return nothing, which triggers a false 'policy does not specify'")
def test_answerable_questions_never_return_nothing(world):
    data, _, _ = world
    empty = [i["id"] for i in data["questions"] if i["kind"] != "unanswerable" and not _ask(world, i)]
    assert not empty, f"no evidence at all for: {empty}"


@pytest.mark.xfail(strict=True, reason="a retrieved set can cite the same clause label twice")
def test_citations_in_one_answer_are_distinct(world):
    data, _, _ = world
    for item in data["questions"]:
        cites = [d.metadata["citation"] for d in _ask(world, item)]
        assert len(cites) == len(set(cites)), f"{item['id']}: {cites}"
