# Section 2 setup state machine

```mermaid
stateDiagram-v2
  [*] --> Brand
  Brand --> Policies: Valid committed brand, HTTPS site and support contact
  Policies --> Test: Active version of a nondeleted policy
  Test --> Install: Explicit acceptance of Test evidence for the active knowledge
  Install --> Complete: Explicit installation skip
  Test --> Policies: Active policy removed
  Install --> Test: Active knowledge signature changes
  Complete --> Test: Active knowledge signature changes
  Complete --> Brand: New-schema profile becomes invalid
```

The implementation recomputes prerequisites on GET. It can jump back multiple steps when multiple prerequisites are missing. Returning to the console resumes the first unmet step. A valid Save and exit commits the profile and navigates to home. The home checklist distinguishes setup completion from activation.

The blocker codes, in priority order, are `PROFILE_REQUIRED`, `KNOWLEDGE_REQUIRED`, `TEST_ACCEPTANCE_REQUIRED` and `INSTALL_OR_SKIP_REQUIRED`. Version-2 profiles are validated on read before receiving credit for the brand step. A previously eligible name-only legacy profile retains the pre-existing rule. Malformed current-generation required fields reopen the brand step.

A merchant Test turn now records the active knowledge signature in its existing interaction metadata when the signature matches at the beginning and end of execution. New acceptance checks that signature against persisted TEST evidence for the same tenant. Previously recorded acceptance for that exact signature still counts. An old turn alone cannot re-accept changed knowledge. This uses the established signature of ingested snapshots and does not certify answer quality or pin a full versioned retrieval snapshot for the entire turn.

Installation skip is explicit and available only after brand, policy and Test predicates are met. A `verified` status is reserved for future trusted evidence. There is no verification service in this release. Activation requires current prerequisites and a separate explicit action. Existing provider, order and financial enablement stays outside it.
