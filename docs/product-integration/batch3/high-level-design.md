# High-level design

`gateway.main:app` remains the single application. V3 adapters resolve the existing owner session and call canonical services directly. JSON callers continue using the existing supervisor/owner contracts.

```mermaid
flowchart LR
  V[V3 wizard and console] --> A[Canonical authentication / CSRF]
  A --> U[knowledge_ui presentation adapter]
  U --> I[Canonical PDF/text preparation]
  U --> F[Bounded public HTTPS page reader]
  F --> I
  I --> D[Canonical SQL draft content + versions]
  D --> R[Owner review]
  R --> C[Revision-bound publication transaction]
  C --> P[Active document pointer]
  P --> T[TenantRetriever: published active join]
  P --> S[Knowledge signature / Test invalidation]
```

No alternate profile/session/knowledge tables are imported. Existing snapshot status and immutable content JSON hold review state and captured publication revision. No migration, external queue, hosted storage, embedding provider or paid model is required. Processing is synchronous and bounded; a request can fail before review, with an accurate error. This does not claim asynchronous processing or real-model answer quality.

The existing wizard stepper, console sidebar, import tabs, PDF dropzone, editor, history drawer and responsive styles are retained. Unqualified semantic controls are removed from the active flow while their source references remain available.
