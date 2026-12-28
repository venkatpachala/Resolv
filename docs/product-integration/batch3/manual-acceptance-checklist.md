# Section 3 manual owner acceptance

Run the disposable fixture using [developer setup](developer-setup.md). These are instructions, not a claim that Venkat has already accepted Section 3.

1. Register a fresh synthetic merchant and verify its local captured OTP. Confirm the explicit one-time key reveal still works. Continue to Brand, save brand name, HTTPS website and support email. The next persisted step is Policies.
2. Start with no knowledge. `/app/setup/policies` must not offer a usable continue-to-Test action. `/app/knowledge` shows an empty list.
3. Paste a distinctive synthetic returns policy, choose its source category and click **Read policy**. Inspect the review text and SHA-256. GET `/v1/desk/setup` must still show policies_available=false; GET the import status must show draft.
4. Refresh review, navigate Home, then Knowledge and reopen **Review draft**. The draft remains. **Save and exit** retains only already saved drafts; unsent text is not saved.
5. **Cancel draft**. The source is not published and cannot be activated through restore. Create another draft and **Confirm and publish**. Repeated confirmation has one revision effect. Setup now allows Continue to Test; it does not automatically accept Test or activate the assistant.
6. Open Knowledge, **Edit / history**, edit text and **Review changes**. Before confirmation, active retrieval still uses the previous version. Confirm and inspect history; the old content remains available.
7. Open the same policy in two tabs before editing. Publish from tab A. Submit tab B using its original revision. Expect HTTP 409 and no overwrite. Copy its unsaved text from the conflict page if needed; reload current knowledge before retrying.
8. Restore a previous version from history. Confirm GET `/v1/knowledge/{document_id}/active` points to the selected version and old replacement chunks are excluded from retrieval.
9. **Delete policy**, check deleted state and no active retrieval. **Undo deletion** restores an eligible published historical version. A stale restore revision must be rejected.
10. Generate `artifacts/pilot-policy.pdf` using the setup command. Upload through Add policy → Upload PDF. Inspect extracted review text, cancel once, then upload and publish. On an existing policy use **Replace with PDF** and verify version history. An unreadable `%PDF` file must return an error without changing the active pointer.
11. Import `https://policies.example.test/returns` in the synthetic fixture. Confirm readable text, final source URL, script removal, draft boundary and publication. Reject a private address, invalid scheme or missing page. This is a synthetic website workflow, not live provider qualification.
12. Coverage displays owner-selected published-source counts with an explicit semantic-coverage limitation. Deleted, superseded and draft sources do not inflate counts. Unanswered clearly says curation unavailable and links to canonical inbox evidence.
13. In a separate browser profile register merchant B. It must not read A's policy, import status or review IDs. Shopper credentials must not access private settings or knowledge management. Missing CSRF/foreign Origin mutations fail.
14. Run Test against current published knowledge using the existing Test screen. Knowledge publication, restore or deletion invalidates acceptance recorded against an older signature. Draft creation alone must not invalidate it. Financial/provider capabilities remain unchanged.
15. Repeat key forms at 390px width with keyboard navigation: explicit labels, visible focus, readable errors and no horizontal page overflow. Check desktop history drawers and safe text rendering. Formal app-wide accessibility certification is not implied.

Record actual results and remaining owner observations beside the automated qualification report. Do not reuse real customer documents for this review.
