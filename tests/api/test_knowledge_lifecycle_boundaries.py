"""What the other knowledge tests leave open: every change refused across tenants, and every change
refused when it was made from an older revision. In both cases the published policy must not move."""

import pytest

from controlplane import knowledge_fetch, knowledge_review
from controlplane.knowledge import store_text
from controlplane.tenant_context import use_tenant
from controlplane.keys import issue_key
from rag.managed import TenantRetriever
from tests.api.test_batch3_knowledge import TEXT, merchant, post
from tests.platform.test_launch_integration import pdf

NEW_TEXT = "Refunds are processed within seven business days after the parcel is inspected."


def published():
    """A merchant with one published policy and one prepared, unpublished edit of it."""
    client, tenant = merchant()
    with use_tenant(tenant):
        first = store_text(tenant, "Returns", "returns", TEXT)
        edit = store_text(tenant, "Returns", "returns", NEW_TEXT, draft=True,
                          document_id=first["document_id"], expected_revision=1)
    return client, tenant, first["document_id"], first["id"], edit["id"]


def state(tenant, doc):
    with use_tenant(tenant):
        value = knowledge_review.policy(tenant, doc)
    return (value["revision"], value["active_version_id"], value["deleted"],
            sorted((v["version_id"], v["state"]) for v in value["versions"]))


def bearer(tenant):
    return {"Authorization": "Bearer " + issue_key(tenant, role="supervisor", mode="test")[1]}


def upload(client, doc, revision, data):
    return client.post("/app/knowledge/import", data={"_csrf": client.cookies["d2c_csrf"], "kind": "pdf",
                       "document_id": doc, "expected_revision": str(revision)},
                       files={"file": ("policy.pdf", data, "application/pdf")})


def test_another_merchant_cannot_change_a_policy_or_its_draft():
    client, tenant, doc, first, edit = published()
    other, other_tenant = merchant()
    before = state(tenant, doc)
    page = "/app/knowledge/policy/" + doc
    for response in (
        post(other, page, expected_revision="1", body=NEW_TEXT),
        post(other, page + "/delete", expected_revision="1"),
        post(other, page + "/restore/" + first, expected_revision="1"),
        post(other, f"/app/knowledge/review/{edit}/cancel"),
        post(other, "/app/knowledge/import", kind="paste", text=NEW_TEXT, document_id=doc, expected_revision="1"),
        upload(other, doc, 1, pdf(NEW_TEXT)),
    ):
        assert response.status_code == 404, (response.request.url, response.status_code)
    headers = bearer(other_tenant)
    url = "/v1/knowledge/" + doc
    body = {"title": "Taken", "category": "returns", "text": NEW_TEXT, "expected_revision": 1}
    other.cookies.clear()
    assert other.put(url + "/text", headers=headers, json=body).status_code == 404
    assert other.put(url + "/pdf", headers=headers, data={"expected_revision": "1"},
                     files={"file": ("a.pdf", pdf(NEW_TEXT), "application/pdf")}).status_code == 404
    assert other.delete("/v1/knowledge/" + first, headers=headers).status_code == 404
    assert state(tenant, doc) == before
    with use_tenant(other_tenant):
        assert not TenantRetriever().retrieve("refunds inspection", metadata_filter={"tenant_id": other_tenant})


def test_a_version_of_one_policy_cannot_be_restored_into_another():
    client, tenant, doc, first, edit = published()
    with use_tenant(tenant):
        shipping = store_text(tenant, "Shipping", "shipping", "Shipping takes five business days from dispatch.")
    before = state(tenant, doc)
    # The other policy's version, and this policy's own unpublished draft.
    for version in (shipping["id"], edit):
        response = post(client, f"/app/knowledge/policy/{doc}/restore/{version}", expected_revision="1")
        assert response.status_code in {409, 422}, response.status_code
    assert state(tenant, doc) == before


def test_changes_made_from_an_old_revision_are_refused():
    client, tenant, doc, first, edit = published()
    page = "/app/knowledge/policy/" + doc
    assert post(client, f"/app/knowledge/review/{edit}/confirm", expected_revision="1").status_code == 303
    before = state(tenant, doc)
    assert before[:3] == (2, edit, False)
    assert post(client, page, expected_revision="1", body=TEXT).status_code == 409
    assert post(client, page + "/delete", expected_revision="1").status_code == 409
    assert post(client, page + "/restore/" + first, expected_revision="1").status_code == 409
    assert upload(client, doc, 1, pdf(TEXT + " Older copy.")).status_code == 409
    url = "/v1/knowledge/" + doc
    headers = bearer(tenant)
    client.cookies.clear()
    assert client.put(url + "/pdf", headers=headers, data={"expected_revision": "1"},
                      files={"file": ("a.pdf", pdf(TEXT + " Older copy."), "application/pdf")}).status_code == 409
    assert state(tenant, doc)[:3] == before[:3]
    with use_tenant(tenant):
        docs = TenantRetriever().retrieve("refunds inspection", metadata_filter={"tenant_id": tenant})
    assert docs and all(d.metadata["knowledge_snapshot"] == edit for d in docs)


def test_a_draft_prepared_before_a_deletion_cannot_bring_the_policy_back():
    client, tenant, doc, first, edit = published()
    assert post(client, f"/app/knowledge/policy/{doc}/delete", expected_revision="1").status_code == 303
    assert post(client, f"/app/knowledge/review/{edit}/confirm", expected_revision="1").status_code == 409
    assert state(tenant, doc)[:3] == (2, None, True)
    with use_tenant(tenant):
        assert not TenantRetriever().retrieve("returns packaging", metadata_filter={"tenant_id": tenant})


def test_a_cancelled_draft_cannot_be_published():
    client, tenant, doc, first, edit = published()
    assert post(client, f"/app/knowledge/review/{edit}/cancel").status_code == 303
    assert post(client, f"/app/knowledge/review/{edit}/cancel").status_code == 303  # Repeating it is harmless.
    assert post(client, f"/app/knowledge/review/{edit}/confirm", expected_revision="1").status_code == 409
    assert state(tenant, doc)[:3] == (1, first, False)


@pytest.mark.parametrize("failure", [ValueError("The page could not be read"), RuntimeError("timed out")])
def test_a_failed_website_import_publishes_nothing(monkeypatch, failure):
    client, tenant, doc, first, edit = published()
    before = state(tenant, doc)

    def broken(url):
        raise failure
    monkeypatch.setattr(knowledge_fetch, "fetch", broken)
    response = post(client, "/app/knowledge/import", kind="link", link="https://policy.example.test/returns")
    assert response.status_code == 422
    assert "timed out" not in response.text  # Driver errors are not shown.
    assert state(tenant, doc) == before
    with use_tenant(tenant):
        assert len(knowledge_review.inventory(tenant)) == 1


def test_a_policy_cannot_be_replaced_from_a_website_yet(monkeypatch):
    client, tenant, doc, first, edit = published()
    before = state(tenant, doc)
    monkeypatch.setattr(knowledge_fetch, "fetch", lambda url: pytest.fail("must not fetch"))
    response = post(client, "/app/knowledge/import", kind="link", link="https://policy.example.test/returns",
                    document_id=doc, expected_revision="1")
    assert response.status_code == 422
    assert state(tenant, doc) == before
