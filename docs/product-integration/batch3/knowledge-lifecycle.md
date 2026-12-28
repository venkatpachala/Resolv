# Knowledge lifecycle state machine

```mermaid
stateDiagram-v2
  [*] --> Processing: bounded import request
  Processing --> Draft: valid parsed content committed
  Processing --> Failed: parser or indexing error
  Draft --> Cancelled: owner cancellation
  Draft --> Active: explicit confirmation and matching revision
  Active --> Superseded: replacement or restore
  Active --> Deleted: deactivation
  Superseded --> Active: revision-bound restoration
  Deleted --> Active: revision-bound undo
```

Processing is a synchronous HTTP state, not a fabricated persistent worker job. Successful draft creation is durable. Failed PDF attempts can appear in immutable version history; invalid URL/text inputs rejected before persistence return an error without a fake import ID.

An initial draft document has revision 1 and no active pointer. Confirmation increments to 2. Existing directly ingested documents retain historical revision 1 behavior. Subsequent publication, restore and delete increment the document revision. Multiple drafts may share one captured base revision, but only one can publish.

Save and exit preserves already committed drafts. It does not save unsent form fields. Reload, fresh login and process reopening use SQL state. The wizard advances based on canonical published policies_available, not draft presence. No missing policy/Test/install prerequisite is bypassed.
