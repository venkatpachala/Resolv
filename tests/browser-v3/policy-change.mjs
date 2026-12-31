import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { test } from "node:test";
import { chromium } from "playwright";
import { fixtureAccess } from "./fixture.mjs";

const base = process.env.E2E_BASE_URL || "http://127.0.0.1:18080";

test("V3 a live merchant who changes a policy is told to test again and can turn the chat off", { timeout: 90_000 }, async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext();
    const email = randomUUID() + "@example.test";
    const pending = await context.request.post(base + "/signup", { data: { email, password: randomUUID(), brand: "Live fixture" } });
    const verified = await context.request.post(base + "/v1/auth/verify-email", {
      headers: { "X-CSRF-Token": (await pending.json()).csrf_token },
      data: { code: fixtureAccess("verification", email).code },
    });
    assert.equal(verified.status(), 200);
    const tenant = (await verified.json()).tenant_id;
    const api = async (method, path, data) => {
      const proof = (await context.cookies()).find(cookie => cookie.name === "d2c_csrf")?.value;
      const response = await context.request[method](base + path, { data, headers: { Origin: base, ...(proof && { "X-CSRF-Token": proof }) } });
      assert.equal(response.status(), 200, path);
      return response.json();
    };
    const page = await context.newPage();
    await page.goto(base + "/app/brand?setup=1"); // Sets the CSRF cookie the API calls below send back.
    await api("put", "/v1/desk/settings", { brand_name: "Live fixture", website_url: "shop.example.test", support_email: "help@example.test" });
    const policy = text => ({ title: "Return policy", category: "returns", text });
    await api("post", "/v1/knowledge/text", policy("Returns are accepted within seven days of delivery."));
    const { session_id: session } = await api("post", "/v1/desk/test/sessions");
    await api("post", `/v1/desk/test/sessions/${session}/messages`, { message: "What is the return policy?" });
    await api("put", "/v1/desk/setup", { accept_test: true, skip_installation: true });
    await api("post", "/v1/desk/activation", { enabled: true });
    const widgetState = async () => (await (await context.request.get(`${base}/w/${tenant}/config`)).json()).state;
    assert.equal(await widgetState(), "active");

    await api("post", "/v1/knowledge/text", { title: "Shipping", category: "shipping", text: "Orders ship within two business days." });
    await page.goto(base + "/app/setup/install");
    await page.getByText("Your policies changed", { exact: false }).first().waitFor();
    await page.getByRole("button", { name: "Turn chat off" }).click();
    await page.waitForURL("**/app/setup/test");
    assert.equal(await widgetState(), "not_active");
    assert.equal((await api("get", "/v1/desk/setup")).policy_active, false);
    await page.getByText("Your policies changed", { exact: false }).first().waitFor();
  } finally {
    await browser.close();
  }
});
