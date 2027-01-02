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

      // Refunds are the merchant's to decide: operations has no control for them.
      assert.equal(await page.getByText(/refund/i).count(), 0);

      // An answer for a brand that is no longer on screen is not shown against the next one.
      for (const status of [200, 404]) {
        await page.getByLabel("Brand ID").fill(merchant.tenant);
        let release;
        const held = new Promise((resolve) => { release = resolve; });
        await page.route("**/pause", async (route) => {
          await held;
          await route.fulfill({ status, json: status === 200 ? { paused: true } : { detail: "brand not found" } });
        });
        await page.getByRole("button", { name: "Pause brand" }).click();
        await yes("Pause brand");
        await page.getByLabel("Brand ID").fill("another-brand");
        const answered = page.waitForResponse("**/pause");
        release();
        await answered;
        await page.getByRole("button", { name: "Pause brand", disabled: false }).waitFor();
        assert.equal(await page.locator("#pause-msg").textContent(), "");
        await page.unroute("**/pause");
      }
      await page.getByLabel("Brand ID").fill(merchant.tenant);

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

test(`ops page: a merchant and an operator signed in to one browser keep their own sessions (${engine})`, { timeout: 120_000 }, async () => {
  const browser = await engines[engine].launch();
  try {
    const { context, call } = await merchantWithRequest(browser);
    const merchant = await context.newPage();
    await merchant.goto(base + "/app/connections");
    const ops = await context.newPage();
    await ops.goto(base + "/ops");
    await ops.getByLabel("Username").fill(user);
    await ops.getByLabel("Password").fill(password);
    await ops.getByRole("button", { name: "Log in" }).click();
    await ops.getByText("Signed in as " + user).waitFor();

    // The merchant page, open since before the operator signed in, can still change things.
    await merchant.goto(base + "/app/account");
    assert.equal(new URL(merchant.url()).pathname, "/app/account");
    await call("post", "/v1/desk/order-check-requests");

    // Logging the operator out leaves the merchant signed in.
    await ops.getByRole("button", { name: "Log out" }).click();
    await ops.getByText("You're logged out.").waitFor();
    await merchant.reload();
    assert.equal(new URL(merchant.url()).pathname, "/app/account");
    await call("post", "/v1/desk/order-check-requests");

    // And a merchant logging out leaves a new operator session alone.
    await ops.getByLabel("Username").fill(user);
    await ops.getByLabel("Password").fill(password);
    await ops.getByRole("button", { name: "Log in" }).click();
    await ops.getByText("Signed in as " + user).waitFor();
    await merchant.goto(base + "/app/account");
    await merchant.locator(".section").getByRole("button", { name: "Log out", exact: true }).click();
    await merchant.getByRole("dialog").getByRole("button", { name: "Log out", exact: true }).click();
    await merchant.waitForURL((url) => url.pathname !== "/app/account");
    await ops.reload();
    await ops.getByText("Signed in as " + user).waitFor();
    await ops.getByLabel("Brand ID").fill("no-such-brand");
    await ops.locator("#pause-reason").selectOption("security_review");
    await ops.getByRole("button", { name: "Pause brand" }).click();
    await ops.locator("#confirm").getByRole("button", { name: "Pause brand" }).click();
    await ops.getByText("Brand not found.").waitFor();
  } finally {
    await browser.close();
  }
});
