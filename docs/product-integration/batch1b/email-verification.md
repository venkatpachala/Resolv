# Email ownership verification

New password registrations receive a pending cookie and a generic response. The pending row contains a normalized email, brand, password hash and challenge state. It cannot authorize a merchant request. The six-digit code uses system randomness. Its stored digest is keyed by a separate server secret and bound to the pending ID and generation. The temporary deliverable code is sealed in the outbox.

The default code expires after 600 seconds, the resend cooldown is 60 seconds and each code permits five failed attempts. The pending browser capability expires after 30 minutes. Resend replaces the generator state and clears the old payload. Persistent rate limits cover mailbox and source across flows. The same persistent limiter also governs verification attempts. The worker sweeps expired state in bounded batches.

The signup response is intentionally identical for existing and new addresses. An existing account receives no signup code and retains its previous credentials. The verification page carries the masked address and generic status. If two valid flows prove the same mailbox concurrently, the owner email uniqueness constraint admits one account and the losing savepoint rolls back tenant and key creation. A same-flow race is serialized on the challenge row.

Configure `AUTH_VERIFICATION_SECRET` with a dedicated value of at least 32 characters and keep it server-side. Optional settings are `AUTH_VERIFICATION_TTL_SECONDS`, `AUTH_VERIFICATION_RESEND_SECONDS` and `AUTH_VERIFICATION_MAX_ATTEMPTS`. Rotating the key invalidates in-flight codes and flow proofs. Existing owner sessions use their established session lifecycle.

- [Delivery modes and provider setup](email-delivery.md)
- [Run the synthetic signup flow](developer-setup.md)
