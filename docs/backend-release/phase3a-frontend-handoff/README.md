# Pritam: security integration handoff

Canonical contracts: ../phase3-openapi.json, ../phase3-response-fixtures.json and ../phase3-api-contracts.md. This directory provides the required browser handling instructions; no frontend implementation was modified or browser-qualified.

Breaking contracts: old stateless owner/ops cookies require login; owner fallback using the shared ops password is removed; production cookie mutations require session-bound CSRF plus trusted Origin; widget keys no longer authorize staff/provider/sandbox promotion endpoints; repeated API-key reveal is removed; reset requires a fresh login; legacy live-enable/purge console mutations return403. Existing owner logout redirects303 to /, not /login. Ops login preserves the historical role=supervisor response label but creates only an ops-domain cookie; GET /v1/ops/session returns role=ops.

Follow csrf-and-cookies.md and reset-and-expiry.md. An approved order-check decision still returns enabled=false and requires provider qualification. Do not display Shopify/order checks/refunds as enabled on approval. No SMTP delivery is claimed by a queued notification.
