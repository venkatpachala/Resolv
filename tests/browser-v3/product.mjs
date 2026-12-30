import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { test } from "node:test";
import { chromium } from "playwright";
import { fixtureAccess } from "./fixture.mjs";

const base = process.env.E2E_BASE_URL || "http://127.0.0.1:18080";
const evidence = resolve(process.env.E2E_EVIDENCE_DIR || "../../artifacts/browser-v3");
const policy = resolve("../../artifacts/pilot-policy.pdf");
const origin = new URL(base).origin;

async function open(browser, viewport) {
  const context = await browser.newContext({ viewport });
  await context.route("**/*", (route) => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  return context;
}

function record(page, events, errors) {
  page.on("pageerror", (error) => errors.push(error.name));
  page.on("response", (response) => {
    const url = new URL(response.url());
    if (url.origin !== origin) return;
    const path = url.pathname.replace(/\/[^/]{20,}(?=\/|$)/g, "/[id]");
    events.push({ method: response.request().method(), path, status: response.status() });
  });
}

async function json(response, expected) {
  assert.equal(response.status(), expected, new URL(response.url()).pathname);
  return response.json();
}

async function clickAndRespond(page, selector, pathname, method) {
  const [response] = await Promise.all([
    page.waitForResponse((r) => new URL(r.url()).pathname === pathname && r.request().method() === method),
    selector.click(),
  ]);
  return response;
}

test("V3 landing and canonical merchant-to-shopper journey", { timeout: 120_000 }, async () => {
  const browser = await chromium.launch();
  const events = [];
  const errors = [];
  mkdirSync(evidence, { recursive: true });
  try {
    const owner = await open(browser, { width: 1280, height: 800 });
    const page = await owner.newPage();
    record(page, events, errors);
    await page.goto(base, { waitUntil: "networkidle" });
    await page.getByRole("heading", { name: /Live chat that answers/ }).waitFor();
    assert.equal(await page.evaluate(() => Boolean(window.gsap && window.ScrollTrigger)), true);
    await page.screenshot({ path: resolve(evidence, "landing-desktop.png") });

    const email = `${randomUUID()}@example.test`;
    const password = randomUUID();
    await page.getByRole("link", { name: "Start free", exact: true }).first().click();
    await page.getByLabel("Brand name").fill("Synthetic pilot store");
    await page.getByLabel("Work email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password);
    const signup = await clickAndRespond(page, page.getByRole("button", { name: "Create account", exact: true }), "/signup", "POST");
    assert.equal(signup.status(), 303);
    await page.waitForURL("**/verify-email");
    assert.equal((await owner.request.get(`${base}/v1/me`)).status(), 401);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("heading", { name: "Verify your email" }).waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.screenshot({ path: resolve(evidence, "v3-verify-email-mobile.png") });
    await page.getByLabel("Verification code").fill(fixtureAccess("verification", email).code);
    const verified = await clickAndRespond(page, page.getByRole("button", { name: "Verify email", exact: true }), "/v1/auth/verify-email", "POST");
    assert.equal(verified.status(), 303);
    await page.waitForURL("**/app/install");
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.locator("#test-key").waitFor();
    assert.ok((await page.locator("#test-key").innerText()).length > 20);
    const me = await json(await owner.request.get(`${base}/v1/me`), 200);
    assert.ok(me.tenant_id);
    assert.equal(me.widget_key, undefined);
    assert.equal(me.supervisor_key, undefined);
    await page.reload();
    assert.equal(await page.locator("#test-key").count(), 0);
    const ownerCookie = (await owner.cookies()).find((cookie) => cookie.name === "d2c_owner");
    assert.equal(ownerCookie.httpOnly, true);
    const invalid = await owner.request.post(`${base}/signup`, {
      headers: { Origin: "https://foreign.example.invalid" }, data: { email, password },
    });
    assert.equal(invalid.status(), 403);

    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await page.waitForURL(`${base}/`);
    assert.equal((await owner.request.get(`${base}/v1/me`)).status(), 401);
    await page.goto(`${base}/login`);
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password);
    const login = await clickAndRespond(page, page.getByRole("button", { name: "Log in", exact: true }), "/login", "POST");
    assert.equal(login.status(), 303);
    await page.waitForURL("**/app/brand?setup=1");
    assert.notEqual((await owner.cookies()).find((cookie) => cookie.name === "d2c_owner").value, ownerCookie.value);
    const stranger = await open(browser, { width: 390, height: 844 });
    await stranger.addCookies([{ name: "d2c_owner", value: ownerCookie.value, url: base }]);
    assert.equal((await stranger.request.get(`${base}/v1/me`)).status(), 401);
    await stranger.clearCookies();

    await page.goto(`${base}/app/knowledge/add?tab=pdf`);
    await page.locator('input[name="name"]').fill("pilot-policy.pdf");
    await page.locator('input[type="file"]').setInputFiles(policy);
    const uploaded = await clickAndRespond(page, page.getByRole("button", { name: "Read policy", exact: true }), "/app/knowledge/import", "POST");
    assert.equal(uploaded.status(), 303);
    await page.waitForURL("**/app/knowledge/review/**");
    assert.match(await page.getByLabel("Source text (read only)").inputValue(), /photographs/);
    const publishPath = new URL(page.url()).pathname + "/confirm";
    const published = await clickAndRespond(page, page.getByRole("button", { name: "Confirm and publish", exact: true }), publishPath, "POST");
    assert.equal(published.status(), 303);
    await page.waitForURL("**/app/knowledge/policy/**");
    const proof = (await owner.cookies()).find((cookie) => cookie.name === "d2c_csrf").value;
    const headers = { Origin: origin, "X-CSRF-Token": proof };
    const merchant = (method, path, data, extra) => owner.request[method](`${base}${path}`, { data, headers: { ...headers, ...extra } });
    await json(await merchant("put", "/v1/desk/settings", { brand_name: "Synthetic pilot store", website_url: "shop.example.test", support_email: "help@example.test" }), 200);
    const testSession = await json(await merchant("post", "/v1/desk/test/sessions"), 200);
    const sample = { message: "What is the policy for photographs of damaged items?" };
    const tested = await json(await merchant("post", `/v1/desk/test/sessions/${testSession.session_id}/messages`, sample), 200);
    assert.ok(tested.citations.some((source) => source.includes("pilot-policy.pdf")));
    const setup = await json(await merchant("put", "/v1/desk/setup", { accept_test: true, skip_installation: true }), 200);
    assert.equal(setup.completed, true);
    const activation = await json(await merchant("post", "/v1/desk/activation", { enabled: true }), 200);
    assert.equal(activation.financial_actions_enabled, false);
    await page.goto(`${base}/app`);
    await page.waitForURL("**/app/home");
    await page.getByText("Setup complete", { exact: true }).waitFor();
    await page.getByText("Widget installation was skipped during setup.", { exact: true }).waitFor();

    const chat = await stranger.newPage();
    record(chat, events, errors);
    await chat.goto(base, { waitUntil: "networkidle" });
    await chat.getByRole("heading", { name: /Live chat that answers/ }).waitFor();
    assert.equal(await chat.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await chat.screenshot({ path: resolve(evidence, "landing-mobile.png") });
    // Opened directly, the window starts open and takes its own anonymous session.
    const [chatSession] = await Promise.all([
      chat.waitForResponse((r) => new URL(r.url()).pathname === `/w/${me.tenant_id}/session`),
      chat.goto(`${base}/w/${me.tenant_id}`),
    ]);
    assert.equal(chatSession.status(), 200);
    assert.equal(chatSession.request().headers()["x-resolv-widget"], "1");
    await chat.getByLabel("Your question").fill(sample.message);
    const firstMessage = await clickAndRespond(chat, chat.getByRole("button", { name: "Send", exact: true }), "/v1/chat", "POST");
    assert.equal(firstMessage.request().headers()["x-resolv-widget"], "1");
    const first = await json(firstMessage, 200);
    assert.ok(first.citations.some((source) => source.includes("pilot-policy.pdf")));
    const answer = first.response.replace(/\n\nSources: [^\n]*$/, "").split("\n")[0];
    await chat.getByRole("log").getByText(answer).waitFor();
    // Shoppers never see source file names.
    assert.equal(await chat.getByRole("log").getByText("pilot-policy.pdf").count(), 0);
    await chat.screenshot({ path: resolve(evidence, "widget-mobile.png") });
    await chat.reload();
    await chat.getByRole("log").getByText(sample.message).waitFor();
    const cases = await json(await merchant("get", "/v1/desk/cases"), 200);
    assert.equal(cases.items.length, 1);
    assert.equal(cases.items[0].id, first.case_id);
    const history = `/v1/customer/cases/${first.case_id}/messages`;
    assert.equal((await json(await stranger.request.get(`${base}${history}`), 200)).items.length, 2);
    const handoff = await json(await stranger.request.post(`${base}/v1/customer/cases/${first.case_id}/handoff`, {
      data: { email: "shopper@example.invalid", order_number: "SYNTHETIC-1" },
    }), 200);
    assert.equal(handoff.status, "human_owned");
    assert.equal(handoff.notification_status, "queued");
    const desk = `/v1/desk/cases/${first.case_id}`;
    await json(await merchant("post", `${desk}/action`, { action: "claim" }), 200);
    const reply = "A human agent is reviewing your request now.";
    await json(await merchant("post", `${desk}/reply`, { body: reply }, { "Idempotency-Key": randomUUID() }), 200);
    const delivered = await json(await stranger.request.get(`${base}${history}`), 200);
    assert.equal(delivered.items.filter((item) => item.text === reply).length, 1);
    await json(await merchant("post", `${desk}/action`, { action: "resolve" }), 200);
    assert.equal((await json(await merchant("get", desk), 200)).conversation.status, "resolved");
    assert.equal((await stranger.request.get(`${base}${desk}`)).status(), 401);
    assert.deepEqual(errors, []);
  } finally {
    writeFileSync(resolve(evidence, "network.json"), JSON.stringify({ events, errors }, null, 2));
    await browser.close();
  }
});
