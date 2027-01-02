import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { test } from "node:test";
import { chromium } from "playwright";
import { fixtureAccess } from "./fixture.mjs";

const base = process.env.E2E_BASE_URL || "http://127.0.0.1:18080";
const evidence = resolve(process.env.E2E_EVIDENCE_DIR || "../../artifacts/browser-v3");
async function verifiedMerchant(context, brand) {
  const email = randomUUID() + "@example.test";
  const pending = await context.request.post(base + "/signup", {
    data: { email, password: randomUUID(), brand },
  });
  assert.equal(pending.status(), 202);
  const verified = await context.request.post(base + "/v1/auth/verify-email", {
    headers: { "X-CSRF-Token": (await pending.json()).csrf_token },
    data: { code: fixtureAccess("verification", email).code },
  });
  assert.equal(verified.status(), 200);
  return (await verified.json()).tenant_id;
}

test("V3 verified merchant brand setup, save exit, settings and widget projection", { timeout: 120000 }, async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext();
  const events = [];
  const errors = [];
  await context.route("**/*", route => new URL(route.request().url()).origin === new URL(base).origin ? route.continue() : route.abort());
  try {
    const page = await context.newPage();
    page.on("pageerror", error => errors.push(error.name));
    page.on("response", response => {
      const url = new URL(response.url());
      if (url.origin === new URL(base).origin) events.push({ path: url.pathname, status: response.status() });
    });
    const email = randomUUID() + "@example.test";
    await page.goto(base + "/signup");
    await page.getByLabel("Brand name", { exact: true }).fill("Onboarding fixture");
    await page.getByLabel("Work email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(randomUUID());
    await page.getByRole("button", { name: "Create account", exact: true }).click();
    await page.waitForURL("**/verify-email");
    await page.getByLabel("Verification code").fill(fixtureAccess("verification", email).code);
    await page.getByRole("button", { name: "Verify email", exact: true }).click();
    await page.waitForURL("**/app/brand?setup=1");
    assert.equal((await context.request.get(base + "/v1/auth/session")).status(), 200);
    assert.equal((await context.request.get(base + "/v1/desk/settings")).status(), 200);
    await page.locator('[name="brand_name"]').fill("Onboarding fixture");
    await page.locator('[name="website_url"]').fill("store.example.test");
    await page.locator('[name="support_email"]').fill("care@example.test");
    await page.locator('[name="timezone"]').fill("Asia/Kolkata");
    await page.locator('[name="tone"]').fill("Friendly and concise");
    await page.getByRole("button", { name: "Save and exit", exact: true }).click();
    await page.waitForURL("**/app/home");
    const settings = await (await context.request.get(base + "/v1/desk/settings")).json();
    assert.equal(settings.website_url, "https://store.example.test");
    assert.equal((await (await context.request.get(base + "/v1/desk/setup")).json()).current_step, "policies");
    await page.getByRole("link", { name: "Continue setup", exact: true }).click();
    await page.waitForURL("**/app/setup/policies");
    await page.getByRole("link", { name: "Back to Home", exact: true }).click();
    await page.getByRole("link", { name: "Settings", exact: true }).click();
    await page.getByRole("link", { name: "Brand & widget", exact: true }).click();
    await page.waitForURL("**/app/brand"); // Load includes the deferred script that draws the preview.
    const greeting = "Welcome to our synthetic store";
    await page.locator('[name="widget_greeting"]').fill(greeting);
    await page.locator('[name="widget_accent_colour"]').fill("#123ABC");
    await page.locator('[name="widget_position"][value="bottom_left"]').check();
    assert.equal(await page.locator("[data-preview-text]").textContent(), greeting);
    await page.locator('button[type="submit"]').last().click();
    await page.waitForURL("**/app/brand?saved=1");
    const committed = await (await context.request.get(base + "/v1/desk/settings")).json();
    const me = await (await context.request.get(base + "/v1/auth/session")).json();
    const publicConfig = await (await context.request.get(base + "/w/" + me.tenant_id + "/config")).json();
    assert.equal(publicConfig.greeting, greeting);
    assert.equal(publicConfig.accent_colour.toUpperCase(), "#123ABC");
    assert.equal(publicConfig.position, "bottom_left");
    assert.equal(committed.support_email, "care@example.test");
    await page.reload();
    const greetingInput = page.locator('[name="widget_greeting"]');
    assert.equal(await greetingInput.inputValue(), greeting);
    await greetingInput.fill("Unsaved preview <script>example</script>");
    const visitor = await browser.newContext();
    const unauthenticated = await visitor.request.get(base + "/w/" + me.tenant_id + "/config");
    assert.equal(unauthenticated.status(), 200);
    assert.equal((await unauthenticated.json()).greeting, greeting);
    assert.equal((await visitor.request.get(base + "/v1/desk/settings")).status(), 401);
    await visitor.close();
    assert.equal(await page.locator("[data-preview-text]").textContent(), "Unsaved preview <script>example</script>");
    assert.equal(await page.locator("[data-preview-text] script").count(), 0);
    await page.getByRole("link", { name: "Discard", exact: true }).press("Enter");
    await page.locator("[data-brand-dirty]").waitFor({ state: "hidden" });
    assert.equal(await greetingInput.inputValue(), greeting);
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    mkdirSync(evidence, { recursive: true });
    await page.screenshot({ path: resolve(evidence, "brand-mobile.png") });
    assert.deepEqual(errors, []);
  } finally {
    mkdirSync(evidence, { recursive: true });
    writeFileSync(resolve(evidence, "onboarding-network.json"), JSON.stringify({ events, pageErrors: errors }, null, 2));
    await context.close();
    await browser.close();
  }
});

test("V3 native form rejects an unchanged stale revision across two edited tabs", { timeout: 45_000 }, async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext();
    const tenant = await verifiedMerchant(context, "Concurrent fixture");
    const other = await browser.newContext();
    const otherTenant = await verifiedMerchant(other, "Independent fixture");
    assert.ok(tenant !== otherTenant);
    const privateSettings = await (await other.request.get(base + "/v1/desk/settings?tenant_id=" + tenant)).json();
    assert.equal(privateSettings.brand_name, "Independent fixture");
    assert.equal((await other.request.put(base + "/v1/desk/settings", {
      data: { tenant_id: tenant, widget_greeting: "Cross-tenant write" },
    })).status(), 422);
    const initial = await context.request.put(base + "/v1/desk/settings", {
      data: { website_url: "shop.example.test", support_email: "support@example.test" },
    });
    assert.equal(initial.status(), 200);
    const [a, b] = await Promise.all([context.newPage(), context.newPage()]);
    const path = base + "/app/brand";
    await Promise.all([a.goto(path), b.goto(path)]);
    const revisionField = page => page.locator('input[name="expected_revision"]');
    const greeting = page => page.getByLabel("Greeting", { exact: true });
    const original = String((await initial.json()).revision);
    assert.equal(await revisionField(a).inputValue(), original);
    assert.equal(await revisionField(b).inputValue(), original);
    const textA = "Welcome from tab A";
    const textB = "Welcome from tab B";
    await greeting(a).fill(textA);
    await greeting(b).fill(textB);

    async function submit(page, expectedRevision, text, status) {
      const result = page.waitForResponse(response =>
        response.url() === path && response.request().method() === "POST");
      await page.getByRole("button", { name: "Save", exact: true }).click();
      const response = await result;
      assert.equal(response.status(), status);
      const fields = new URLSearchParams(response.request().postData());
      assert.equal(fields.get("expected_revision"), expectedRevision);
      assert.equal(fields.get("widget_greeting"), text);
    }

    async function snapshot() {
      const response = await context.request.get(base + "/v1/desk/settings");
      assert.equal(response.status(), 200);
      const { revision, widget_greeting } = await response.json();
      return { revision, widget_greeting };
    }

    await submit(a, original, textA, 303);
    const savedA = { revision: Number(original) + 1, widget_greeting: textA };
    assert.deepEqual(await snapshot(), savedA);
    assert.equal(await revisionField(b).inputValue(), original);
    await submit(b, original, textB, 409);
    await b.getByRole("alert").getByText("Settings changed in another session. Reload before saving.").waitFor();
    assert.deepEqual(await snapshot(), savedA);
    await submit(b, original, textB, 409);
    assert.deepEqual(await snapshot(), savedA);
    // This explicitly fetches the form after the stale POST response.
    await b.goto(path);
    const refreshed = String(savedA.revision);
    assert.equal(await revisionField(b).inputValue(), refreshed);
    await greeting(b).fill(textB);
    await submit(b, refreshed, textB, 303);
    assert.deepEqual(await snapshot(), { revision: savedA.revision + 1, widget_greeting: textB });
  } finally {
    await browser.close();
  }
});

test("V3 new merchant saves and leaves setup, finds the test key from the console and resumes", { timeout: 90_000 }, async () => {
  const browser = await chromium.launch();
  try {
    const page = await (await browser.newContext()).newPage();
    const email = randomUUID() + "@example.test";
    const password = randomUUID();
    await page.goto(base + "/signup");
    await page.getByLabel("Brand name", { exact: true }).fill("Resume fixture");
    await page.getByLabel("Work email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Create account", exact: true }).click();
    await page.waitForURL("**/verify-email");
    await page.getByLabel("Verification code").fill(fixtureAccess("verification", email).code);
    await page.getByRole("button", { name: "Verify email", exact: true }).click();
    await page.waitForURL("**/app/brand?setup=1");
    await page.locator('[name="website_url"]').fill("resume.example.test");
    await page.locator('[name="support_email"]').fill("care@example.test");
    await page.locator('[name="timezone"]').fill("Asia/Kolkata");
    await page.locator('[name="tone"]').fill("Friendly");
    await page.getByRole("button", { name: "Save and exit", exact: true }).click();
    await page.waitForURL("**/app/home");

    await page.getByRole("link", { name: "Install", exact: true }).first().click();
    await page.waitForURL("**/app/install");
    const first = await page.locator("#test-key").innerText();
    assert.ok(first.length > 20);
    await page.reload();
    assert.equal(await page.locator("#test-key").count(), 0);
    await page.getByRole("button", { name: "Replace test key", exact: true }).click();
    await page.getByRole("button", { name: "Replace key", exact: true }).click();
    await page.locator("#test-key").waitFor();
    const rotated = await page.locator("#test-key").innerText();
    assert.ok(rotated.length > 20 && rotated !== first);
    await page.reload();
    assert.equal(await page.locator("#test-key").count(), 0);

    await page.locator("summary.me").click();
    await page.getByRole("button", { name: "Log out", exact: true }).click();
    await page.locator("dialog.logout-ask").getByRole("button", { name: "Log out", exact: true }).click();
    await page.waitForURL(base + "/");
    await page.goto(base + "/login");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Log in", exact: true }).click();
    await page.waitForURL("**/app/setup/policies");
  } finally {
    await browser.close();
  }
});
