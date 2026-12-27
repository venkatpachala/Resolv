/** Cookie-based example. Render returned messages with textContent/React text. */
export class ShopperAPI {
  constructor(apiOrigin = "http://127.0.0.1:8000") {
    this.base = apiOrigin.replace(/\/$/, "");
  }

  async request(path, { method = "GET", body, idempotencyKey } = {}) {
    const headers = {};
    if (method !== "GET") headers["X-Resolv-Widget"] = "1";
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
    const response = await fetch(this.base + path, {
      method, headers, credentials: "include",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.error?.message || data.detail || "Support request failed");
      error.status = response.status;
      error.code = data.error?.code;
      error.requestId = data.error?.request_id;
      error.retryAfter = response.headers.get("Retry-After");
      throw error;
    }
    return data;
  }

  config(tenant) { return this.request(`/w/${encodeURIComponent(tenant)}/config`); }
  currentSession() { return this.request("/v1/customer/session"); }
  openSession(tenant) {
    return this.request(`/w/${encodeURIComponent(tenant)}/session`, {
      method: "POST", body: { customer_ref: "anonymous" },
    });
  }
  // Generate one key per user submission and retain it if retrying that input.
  send(message, idempotencyKey = crypto.randomUUID()) {
    return this.request("/v1/chat", { method: "POST", body: { message }, idempotencyKey });
  }
  history(caseId) {
    return this.request(`/v1/customer/cases/${encodeURIComponent(caseId)}/messages`);
  }
  handoff(caseId, email, orderNumber = null) {
    return this.request(`/v1/customer/cases/${encodeURIComponent(caseId)}/handoff`, {
      method: "POST", body: { email, order_number: orderNumber },
    });
  }
}
