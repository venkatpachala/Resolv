import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { test } from "node:test";
import { chromium, firefox, webkit } from "playwright";
import { fixtureAccess } from "./fixture.mjs";

const base = process.env.E2E_BASE_URL || "http://127.0.0.1:18080";
const evidence = resolve(process.env.E2E_EVIDENCE_DIR || "../../artifacts/browser-v3");
const engines = { chromium, firefox, webkit };
const engine = process.env.E2E_BROWSER || "chromium";
const user = "ops-browser", password = "synthetic-ops-password";

async function merchantWithRequest(browser) {
  const context = await browser.newContext();
  const email = randomUUID() + "@example.test";
  const pending = await context.request.post(base + "/signup", { data: { email, password: randomUUID(), brand: "Ops fixture" } });
  const verified = await context.request.post(base + "/v1/auth/verify-email", {
    headers: { "X-CSRF-Token": (await pending.json()).csrf_token },
    data: { code: fixtureAccess("verification", email).code },
  });
  assert.equal(verified.status(), 200);
  const tenant = (await verified.json()).tenant_id;
  const call = async (method, path) => {
    const proof = (await context.cookies()).find((cookie) => cookie.name === "d2c_csrf")?.value;
    const response = await context.request[method](base + path, { headers: { Origin: base, ...(proof && { "X-CSRF-Token": proof }) } });
    assert.equal(response.status(), 200, path);
    return response.json();
  };
  await (await context.newPage()).goto(base + "/app/account"); // sets the CSRF cookie
  const request = await call("post", "/v1/desk/order-check-requests");
  return { context, tenant, request, call };
}

for (const [label, viewport] of [["desktop", { width: 1280, height: 900 }], ["mobile", { width: 375, height: 812 }]]) {
  test(`ops page: login, pause, resume, order-check decision and errors (${engine}, ${label})`, { timeout: 120_000 }, async () => {
    const browser = await engines[engine].launch();
    mkdirSync(evidence, { recursive: true });
    const errors = [];
    try {
      const merchant = await merchantWithRequest(browser);
      const context = await browser.newContext({ viewport });
      const page = await context.newPage();
      page.on("pageerror", (error) => errors.push(error.message));
      const text = (value) => page.getByText(value, { exact: false }).first().waitFor();
      const yes = (name) => page.locator("#confirm").getByRole("button", { name }).click();
      const fits = async () => assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);

      await page.goto(base + "/ops");
      await page.getByRole("button", { name: "Log in" }).waitFor();
      await page.getByLabel("Username").fill(user);
      await page.getByLabel("Password").fill("wrong");
      await page.getByRole("button", { name: "Log in" }).click();
      await text("Invalid credentials.");
      assert.equal(await page.getByLabel("Password").inputValue(), "");
      await page.waitForTimeout(1500); // the server slows repeated failures
      await page.getByLabel("Password").fill(password);
      await page.getByRole("button", { name: "Log in" }).click();
      await text("Signed in as " + user);
      await fits();
      await page.reload();
      await text("Signed in as " + user);

      // No brand, no request.
      await page.locator("#pause-reason").selectOption("security_review");
      await page.getByRole("button", { name: "Pause brand" }).click();
      await text("Enter a brand ID first.");

      await page.getByLabel("Brand ID").fill("no-such-brand");
      await page.getByRole("button", { name: "Pause brand" }).click();
      await yes("Pause brand");
      await text("Brand not found.");

      await page.getByLabel("Brand ID").fill(merchant.tenant);
      await page.getByRole("button", { name: "Pause brand" }).click();
      await page.keyboard.press("Escape");
      assert.equal(await page.locator("#pause-msg").textContent(), "");
      await page.getByRole("button", { name: "Pause brand" }).click();
      await yes("Pause brand");
      await text(merchant.tenant + " is paused.");
      await page.getByRole("button", { name: "Resume brand" }).click();
      await yes("Resume brand");
      await text(merchant.tenant + " is no longer paused.");

      await page.getByLabel("Request ID").fill(merchant.request.id);
      await page.locator("#decision-status").selectOption("APPROVED");
      await page.locator("#decision-reason").selectOption("policy_review");
      await page.getByRole("button", { name: "Record decision" }).click();
      await text("Tick all three checks to approve.");
      for (const box of await page.getByRole("checkbox").all()) await box.check();
      await page.getByRole("button", { name: "Record decision" }).click();
      await yes("Record decision");
      await text("Recorded: approved.");
      assert.equal((await merchant.call("get", "/v1/desk/order-check-requests")).items[0].status, "APPROVED");
      await page.locator("#decision-status").selectOption("DECLINED");
      await page.getByRole("button", { name: "Record decision" }).click();
      await yes("Record decision");
      await text("Request already decided.");

      // This fixture refuses legacy headers, so the staff refund endpoints turn an ops session away.
      await page.getByRole("button", { name: "Show pending refunds" }).click();
      await text("doesn't let an operations session handle refunds");
      await text("Signed in as " + user);

      // Where a server does allow refunds, the answer is stubbed: hostile text stays text, a
      // rejection needs a note, and nothing is sent until the confirm button is pressed.
      const decisions = [];
      await page.route("**/v1/approvals**", (route) => {
        const request = route.request();
        if (request.method() === "POST") {
          decisions.push({ url: new URL(request.url()).pathname, tenant: request.headers()["x-tenant-id"] });
          return route.fulfill({ json: { workflow_status: "rejected" } });
        }
        return route.fulfill({ json: { approvals: decisions.length ? [] : [{ task_id: "t1", case_id: "c1", amount: 12, order_id: "A1",
          reason: '<img src=x onerror="window.injected=1">', policy_version: "v1", photos_received: false }] } });
      });
      await page.getByRole("button", { name: "Show pending refunds" }).click();
      await text("<img src=x");
      assert.equal(await page.evaluate(() => window.injected), undefined);
      await fits();
      await page.getByRole("button", { name: "Reject", exact: true }).click();
      await text("Write a note before rejecting.");
      await page.getByLabel("Reject note").fill("not eligible");
      await page.getByRole("button", { name: "Reject", exact: true }).click();
      assert.equal(decisions.length, 0);
      await yes("Reject refund");
      await text("Result: rejected.");
      assert.deepEqual(decisions, [{ url: "/v1/approvals/t1/reject", tenant: merchant.tenant }]);
      await page.unroute("**/v1/approvals**");

      await context.setOffline(true);
      await page.getByRole("button", { name: "Pause brand" }).click();
      await yes("Pause brand");
      await text("may or may not have been recorded");
      await context.setOffline(false);
      await fits();
      await page.screenshot({ path: resolve(evidence, `ops-${engine}-${label}.png`), fullPage: true });

      // A session ended elsewhere sends the page back to the login form.
      await context.clearCookies();
      await page.getByRole("button", { name: "Resume brand" }).click();
      await yes("Resume brand");
      await text("Your session ended. Log in again.");
      assert.equal(await page.getByLabel("Brand ID").isVisible(), false);

      await page.getByLabel("Username").fill(user);
      await page.getByLabel("Password").fill(password);
      await page.getByRole("button", { name: "Log in" }).click();
      await page.getByRole("button", { name: "Log out" }).click();
      await text("You're logged out.");
      assert.equal((await context.request.get(base + "/v1/ops/session")).status(), 401);
      assert.deepEqual(errors, []);
    } finally {
      await browser.close();
    }
  });
}
