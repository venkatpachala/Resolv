# Owner manual acceptance evidence

The owner reported these observations during final Section 3 review, using **native Windows Chrome against the disposable WSL fixture on port 18330**. This is owner-observed workflow evidence, separately recorded from automation. It is not a native Windows Python backend test or a real-model/retrieval quality evaluation.

Observed successful journeys:

- Registration, mailbox verification and canonical brand onboarding.
- Entry into V3 Policies setup.
- Upload and publication of `Zepto Terms of Use.pdf`, reported as 36 pages.
- Listing returned status `ingested`, with no recorded ingestion error.
- Setup advanced from Policies to Test and removed `KNOWLEDGE_REQUIRED`.
- Policy assistant remained inactive because subsequent prerequisites were incomplete.
- V3 Knowledge displayed published content.
- Plain-text ingestion/publication, editor and version history.
- Updates created new snapshots and superseded previous snapshots.
- Historical restoration reused an existing snapshot without creating unnecessary source-content copies.
- Soft deletion retained historical snapshots.
- Exact-version undo restored the actual previously active snapshot.
- Text-policy operations left the unrelated PDF knowledge unchanged.
- Revision advanced during deletion and undo.

Reported snapshot sequence:

| Evidence | Owner observation |
|---|---|
| `snap_d3bec6f0d0ba` | Oldest text snapshot; selected by restoration |
| `snap_6829ea416674` | Subsequent text snapshot |
| `snap_640d73f596cc` | Latest-created text snapshot |
| Restoration | Reactivated `snap_d3bec6f0d0ba` |
| Deletion | Changed the selected oldest snapshot to `deleted` |
| Undo | Restored that same snapshot to `ingested`; revision 7 → 8 |
| Newer snapshots | Remained superseded |
| Unrelated PDF | Remained ingested |

No raw source document or private fixture database is included in Git. These observations establish the reported manual lifecycle behavior; they do not establish complete extraction accuracy, OCR support, model answer quality, retrieval isolation, live website compatibility or production latency. Automated evidence and its independent scopes are recorded in the engineering audit.
