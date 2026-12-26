# Phase4B actual compiled-graph correctness

## Root cause and correction

`orchestration/escalation_policy.evaluate_escalation` compared parsed `amount >= high_value_refund_limit`, then used refund/return words as a financial signal. Missing amounts parse to zero. A new tenant's zero allowance therefore made `0 >= 0` true even for an informational policy question. The actual graph reached HITL before QA and ended with a financial escalation.

The correction scopes this financial review predicate to financial-action context or non-informational financial requests. Explicit action language overrides an informational model label. An informational question can mention a hypothetical monetary value and still receive the supported policy answer. Zero limits are unchanged: a refund action with an unspecified or positive amount still requires review. Tracking, replacement and greetings do not acquire refund-specific review rules. Existing hard escalation, legal/safety, fraud, identity, confidence, pending approval and workflow policy checks remain.

No threshold, policy YAML, financial eligibility rule, approval override or supervisor output schema was changed. Classification routes work, and the deterministic policy/workflow engine authorizes actions. Neither model intent nor model identity fields confer financial permission.

## Actual path exercised

Input guardrails -> real supervisor classification/heuristics -> graph state and routing -> identity gate for actions -> real planner/executor/workflow policy/verifier where applicable -> real HITL -> real QA. Only model methods and provider/tools are doubled in graph regressions. The HTTP human-owned path stops before entering the graph. The PostgreSQL performance fixture also uses real managed retrieval and real persistence.

Regression cases cover return policy, refund policy, a hypothetical INR500 policy question, terse informational wording, actual anonymous financial action, actual verified TEST refund under zero allowance, pending human approval, mixed policy/action wording, unclear/unsupported intent, policy-to-action continuation, TEST provenance and human ownership. The verified TEST refund creates a pending approval and never calls the fake Stripe method. Existing forged-client-authority regressions remain.

The initial failing pytest run is preserved. Its pending-approval assertion also exposed an incorrect test assumption: `escalation_codes` is not retained in the existing graph state schema. That test now asserts the persisted graph's approval reason and behavior; the graph schema was not expanded to satisfy the assertion. The policy failures themselves were reproduced before the fix, including the accepted-checkpoint actual-graph benchmark.

## Fixture and residual limits

The first performance corpus contained plural “Returns” while the real sparse retrieval query used singular “return.” With the escalation fixed, this correctly abstained rather than fabricating an answer. The failed run is preserved. Later actual-graph qualification uses an explicitly matching synthetic return/refund corpus; its checksum is recorded. No stemming, retrieval ranking or production knowledge algorithm was changed. Comparisons use identical corpus versions per pair.

Existing keyword heuristics can conservatively route a mixed damaged/refund utterance toward a policy/manual-review path. A zero-allowance mixed request remains held; this phase does not reinterpret the shared identity or financial policy contracts to force action completion. Real model quality and broader mixed-intent routing remain separate qualification work.
