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

for (const [label, viewport] of [["desktop", { width: 1280, height: 900 }], ["mobile", { width: 375, height: 812 }]]) {
  test(`console: Test, Install, keys, pause and connections (${engine}, ${label})`, { timeout: 120_000 }, async () => {
    const browser = await engines[engine].launch();
    mkdirSync(evidence, { recursive: true });
    const errors = [];
    try {
      const context = await browser.newContext({ viewport });
      const email = randomUUID() + "@example.test";
      const pending = await context.request.post(base + "/signup", { data: { email, password: randomUUID(), brand: "Console fixture" } });
      const verified = await context.request.post(base + "/v1/auth/verify-email", {
        headers: { "X-CSRF-Token": (await pending.json()).csrf_token },
        data: { code: fixtureAccess("verification", email).code },
      });
      assert.equal(verified.status(), 200);
      const tenant = (await verified.json()).tenant_id;
      const page = await context.newPage();
      page.on("pageerror", (error) => errors.push(error.message));
      const text = (value) => page.getByText(value, { exact: false }).first().waitFor();
      const button = (name) => page.getByRole("button", { name, exact: true });
      const fits = async () => assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, page.url());
      const shot = (name) => page.screenshot({ path: resolve(evidence, `${name}-${engine}-${label}.png`), fullPage: true });

      // The test key is shown once, and only replaced after a confirmation.
      await page.goto(base + "/app/install");
      const first = await page.locator("#test-key").innerText();
      assert.ok(first.length > 20);
      await fits();
      await shot("install");
      await page.reload();
      assert.equal(await page.locator("#test-key").count(), 0);
      await button("Replace test key").click();
      await page.keyboard.press("Escape");
      assert.equal(await page.locator("#test-key").count(), 0);
      await button("Replace test key").click();
      await button("Replace key").click();
      await page.locator("#test-key").waitFor();
      assert.notEqual(await page.locator("#test-key").innerText(), first);
      assert.equal((await context.request.get(base + "/v1/me", { headers: { Authorization: "Bearer " + first } })).status(), 401);

      // Pause states what it wants, survives a lost connection, and can't lift an operations pause.
      await button("Pause chat").click();
      await context.setOffline(true);
      await page.locator("#pause-chat").getByRole("button", { name: "Pause chat" }).click();
      await text("We couldn't reach the server.");
      await context.setOffline(false);
      await button("Pause chat").click();
      await page.locator("#pause-chat").getByRole("button", { name: "Pause chat" }).click();
      await text("The bot is paused.");
      await button("Resume chat").click();
      await page.getByRole("button", { name: "Pause chat", exact: true }).waitFor();
      const ops = await browser.newContext();
      assert.equal((await ops.request.post(base + "/v1/ops/login", { data: { username: "ops-browser", password: "synthetic-ops-password" } })).status(), 200);
      const csrf = (await (await ops.request.get(base + "/v1/ops/session")).json()).csrf_token;
      const held = await ops.request.post(`${base}/v1/ops/brands/${tenant}/pause`, { headers: { "X-CSRF-Token": csrf }, data: { paused: true, reason: "security_review" } });
      assert.equal(held.status(), 200);
      await page.reload();
      await button("Resume chat").click();
      await text("Operations pause requires operations resume.");
      await ops.request.post(`${base}/v1/ops/brands/${tenant}/pause`, { headers: { "X-CSRF-Token": csrf }, data: { paused: false, reason: "security_review" } });
      await ops.close();

      // Merchant Test: a policy is quoted, a lost connection keeps the question, and the key check runs.
      const proof = (await context.cookies()).find((cookie) => cookie.name === "d2c_csrf").value;
      assert.equal((await context.request.post(base + "/v1/knowledge/text", {
        headers: { Origin: base, "X-CSRF-Token": proof },
        data: { title: "Return policy", category: "returns", text: "Returns are accepted within seven days of delivery." },
      })).status(), 200);
      // The passages come from the evidence endpoint. Its answer is set here so both outcomes are shown.
      let passages = [{ chunk_id: "c0", clause: null, page: null, excerpt: "Returns are accepted within seven days of delivery." }];
      await page.route("**/v1/desk/test/sessions/*/evidence", async (route) => {
        assert.equal((await route.fetch()).status(), 200);
        await route.fulfill({ json: { items: [{ interaction_id: randomUUID(), citations: ["Return policy"], chunks: passages }] } });
      });
      await page.goto(base + "/app/sandbox");
      await page.getByRole("heading", { name: "Test the bot" }).waitFor();
      await context.setOffline(true);
      await page.getByLabel("Question").fill("Are returns accepted within seven days of delivery?");
      await button("Send").click();
      await text("We couldn't reach the server.");
      assert.equal(await page.getByLabel("Question").inputValue(), "Are returns accepted within seven days of delivery?");
      await context.setOffline(false);
      await button("Send").click();
      await text("From: Return policy");
      await fits();
      // The answer can be checked against the text it was built from.
      const retrieved = page.locator(".test-chat details").first();
      await retrieved.locator("summary").click();
      await retrieved.getByText("within seven days of delivery").waitFor();
      await fits();
      passages = [];
      await page.getByLabel("Question").fill("How many days do I have to return?");
      await button("Send").click();
      await text("The passage behind this answer isn't available.");

      // A new conversation resets the session on the server; a lost connection leaves the old one on screen.
      await context.setOffline(true);
      await button("New conversation").click();
      await text("We couldn't reach the server.");
      assert.notEqual(await page.locator(".test-chat .msg").count(), 0);
      await context.setOffline(false);
      const reset = page.waitForResponse((response) => response.url().endsWith("/reset"));
      await button("New conversation").click();
      const answer = await reset;
      assert.equal(answer.status(), 200);
      const old = new URL(answer.url()).pathname.split("/").at(-2);
      assert.notEqual((await answer.json()).session_id, old);
      await page.waitForFunction(() => !document.querySelector(".test-chat .msg"));
      assert.equal((await context.request.get(`${base}/v1/desk/test/sessions/${old}/evidence`)).status(), 404);
      await button("Run check").click();
      await page.locator(".checklist li").first().waitFor({ timeout: 60_000 });
      await shot("test");
      // Settings: order checks are requested once, a saved token is never shown again.
      await page.goto(base + "/app/connections");
      await page.getByRole("heading", { name: "Settings" }).waitFor();
      await context.setOffline(true);
      await button("Request order checks").click();
      await text("We couldn't reach the server.");
      await context.setOffline(false);
      await button("Request order checks").click();
      await text("Resolv is reviewing your request.");
      assert.equal(await button("Request order checks").count(), 0);
      const secret = "sk_test_synthetic_never_shown_4242";
      await page.getByLabel("Stripe token").fill(secret);
      await page.locator('form[action="/app/connections/stripe"]').getByRole("button", { name: "Save" }).click();
      await text("Token ending 4242.");
      assert.equal((await page.content()).includes(secret), false);
      // A saved token is never shown as a working connection, and nothing is switched on by it.
      await text("Saved, not verified");
      await text("A saved token isn't a qualified connection.");
      assert.equal(await page.getByText(/^(Live|Connected)$|Live tools are on/).count(), 0);
      const activation = await (await context.request.get(base + "/v1/desk/order-check-requests")).json();
      assert.ok(activation.items.every((item) => item.enabled === false));
      await button("Check saved Stripe token").click();
      await page.getByRole("status").first().waitFor();
      await page.getByLabel("Store address").fill("not-a-shop.example");
      await page.getByLabel("Shopify token").fill("synthetic");
      await page.locator('form[action="/app/connections/shopify"]').getByRole("button", { name: "Save" }).click();
      await text("use the store's canonical .myshopify.com domain");
      await fits();
      await shot("connections");
      assert.deepEqual(errors, []);
    } finally {
      await browser.close();
    }
  });
}
