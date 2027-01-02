import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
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

// A pretend shop on its own address, loading the widget the way a real shop does.
async function shopServer() {
  const server = createServer((request, response) => {
    const tenant = new URL(request.url, "http://shop").searchParams.get("tenant");
    const query = tenant === null ? "" : `?tenant=${encodeURIComponent(tenant)}`;
    response.writeHead(200, { "Content-Type": "text/html" });
    response.end(`<!doctype html><meta name="viewport" content="width=device-width"><h1>Pretend shop</h1>
      <script src="${base}/widget.js${query}" async></script>`);
  });
  await new Promise((ready) => server.listen(0, ready));
  return server;
}

async function shopper(browser, viewport, errors) {
  const context = await browser.newContext({ viewport });
  const page = await context.newPage();
  page.on("pageerror", (error) => errors.push(error.name));
  const chat = page.frameLocator("iframe[data-resolv-widget]");
  return { context, page, chat };
}

async function storefront(browser, { tenant, merchant, question, errors }) {
  await json(await merchant("put", "/v1/desk/settings", {
    brand_name: "Synthetic pilot store", website_url: "shop.example.test", support_email: "help@example.test",
    widget_greeting: "Hello from the pretend shop", widget_accent_colour: "#1D4ED8", widget_position: "bottom_left",
  }), 200);
  const server = await shopServer();
  const port = server.address().port;
  const sameSite = `http://127.0.0.1:${port}`;    // another origin, same site: the session cookie works
  const crossSite = `http://localhost:${port}`;   // another site: the browser keeps the cookie back
  try {
    const { context, page, chat } = await shopper(browser, { width: 1280, height: 860 }, errors);
    await page.goto(`${sameSite}/?tenant=${tenant}`);
    const frame = page.locator("iframe[data-resolv-widget]");
    await chat.locator("#launcher").click();
    await chat.getByRole("heading", { name: "Hello from the pretend shop" }).waitFor();
    assert.equal(await frame.evaluate((node) => node.style.left), "0px");
    assert.equal(await chat.locator("html").evaluate((node) => node.style.getPropertyValue("--brand")), "#1D4ED8");
    const ask = chat.getByLabel("Your question");
    const send = chat.getByRole("button", { name: "Send", exact: true });
    await ask.fill(question);
    await send.click();
    await chat.getByRole("log").locator(".from-bot .bubble").first().waitFor();
    await page.screenshot({ path: resolve(evidence, "shop-desktop.png") });
    await chat.locator("#close").click();
    // The window finishes its closing animation before it takes the next click.
    await chat.locator('#launcher[aria-expanded="false"]').waitFor();
    await chat.locator("#launcher").click();
    await chat.locator('#launcher[aria-expanded="true"]').waitFor();
    await page.reload();
    await chat.getByRole("log").getByText(question).waitFor();

    // A dropped connection keeps the message with a Retry, and sends it once.
    await context.route("**/v1/chat", (route) => route.abort(), { times: 1 });
    await ask.fill("Is there a time limit for that?");
    await send.click();
    await chat.getByRole("button", { name: "Retry" }).click();
    await chat.getByRole("button", { name: "Retry" }).waitFor({ state: "detached" });
    assert.equal(await chat.getByRole("log").getByText("Is there a time limit for that?").count(), 1);
    await context.route("**/v1/chat", (route) => route.fulfill({ status: 504, json: {} }), { times: 1 });
    await ask.fill("Does it cover lost parcels?");
    await send.click();
    await chat.getByText("That took too long to answer.").waitFor();
    await chat.getByRole("button", { name: "Edit" }).click();
    await ask.fill("");

    // The buttons follow the server's disposition, whatever the answer says.
    await context.route("**/v1/chat", (route) => route.fulfill({
      status: 200, json: { response: "Reworded: our policy is silent on that.", disposition: "abstained" },
    }), { times: 1 });
    await ask.fill("Do you gift wrap?");
    await send.click();
    await chat.getByRole("button", { name: "Something else" }).waitFor();

    // The "Talk to a person" button, all the way to the team and back.
    await chat.getByRole("button", { name: "New conversation" }).click();
    await chat.locator("#confirm-yes").click();
    const [handed] = await Promise.all([
      page.waitForResponse((r) => new URL(r.url()).pathname === "/v1/chat"),
      chat.getByRole("button", { name: "Talk to a person" }).first().click(),
    ]);
    const asked = await json(handed, 200);
    assert.equal(asked.disposition, "handoff");
    await chat.getByText("Sent to the team. Their replies will show here.").waitFor();
    const inbox = await json(await merchant("get", "/v1/desk/cases"), 200);
    assert.ok(inbox.items.some((item) => item.id === asked.case_id));
    const desk = `/v1/desk/cases/${asked.case_id}`;
    await json(await merchant("post", `${desk}/action`, { action: "claim" }), 200);
    const [owned] = await Promise.all([
      page.waitForResponse((r) => new URL(r.url()).pathname === "/v1/chat"),
      ask.fill("Are you there?").then(() => send.click()),
    ]);
    assert.equal((await json(owned, 200)).disposition, "human_owned");
    await json(await merchant("post", `${desk}/reply`, { body: "A person here. How can I help?" },
      { "Idempotency-Key": randomUUID() }), 200);
    await chat.getByText("A person here. How can I help?").waitFor({ timeout: 25_000 });
    await page.screenshot({ path: resolve(evidence, "shop-team-reply.png") });

    // A session that has ended is said plainly, and never silently replaced.
    await context.route("**/v1/chat", (route) => route.fulfill({ status: 401, json: {} }), { times: 1 });
    await ask.fill("Still with me?");
    await send.click();
    await chat.getByText("Your chat timed out").waitFor();
    await context.close();

    const phone = await shopper(browser, { width: 390, height: 844 }, errors);
    await phone.page.goto(`${sameSite}/?tenant=${tenant}`);
    await phone.chat.locator("#launcher").click();
    await phone.chat.getByRole("heading", { name: "Hello from the pretend shop" }).waitFor();
    await phone.page.waitForFunction(() => document.querySelector("iframe[data-resolv-widget]").style.width === "100%");
    await phone.page.screenshot({ path: resolve(evidence, "shop-phone.png") });
    await phone.context.close();

    const other = await shopper(browser, { width: 1280, height: 860 }, errors);
    await other.page.goto(`${crossSite}/?tenant=${tenant}`);
    await other.chat.locator("#launcher").click();
    await other.chat.getByText("Your browser is blocking the chat").waitFor();
    await other.page.screenshot({ path: resolve(evidence, "shop-cookies-blocked.png") });
    await other.page.goto(`${sameSite}/`);
    assert.equal(await other.page.locator("iframe[data-resolv-widget]").count(), 0);
    const unknown = other.page.waitForResponse((r) => new URL(r.url()).pathname === "/w/no-such-brand");
    await other.page.goto(`${sameSite}/?tenant=no-such-brand`);
    assert.equal((await unknown).status(), 404);
    assert.equal(await other.page.locator("iframe[data-resolv-widget]").evaluate((node) => node.style.visibility), "hidden");
    await other.context.close();
  } finally {
    server.close();
  }
}

test("V3 landing and canonical merchant-to-shopper journey", { timeout: 240_000 }, async () => {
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
    await page.waitForURL("**/app/brand?setup=1");
    await page.goto(`${base}/app/install`);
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

    await page.locator("summary.me").click();
    await page.getByRole("button", { name: "Log out", exact: true }).click();
    await page.locator("dialog.logout-ask").getByRole("button", { name: "Log out", exact: true }).click();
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
    const sample = { message: "What is the policy for photographs of damaged items?" };
    await page.goto(`${base}/app/setup/test`);
    await page.getByLabel("Question").fill(sample.message);
    const [testReply] = await Promise.all([
      page.waitForResponse((r) => /^\/v1\/desk\/test\/sessions\/[^/]+\/messages$/.test(new URL(r.url()).pathname)),
      page.getByRole("button", { name: "Send", exact: true }).click(),
    ]);
    const tested = await json(testReply, 200);
    assert.ok(tested.citations.some((source) => source.includes("pilot-policy.pdf")));
    await page.getByRole("button", { name: "Accept and continue" }).click();
    await page.waitForURL("**/app/setup/install");
    assert.equal(await page.getByRole("button", { name: "Go live" }).isDisabled(), true);
    await page.getByText("Add the code to your store, or skip installation").waitFor();
    await page.getByRole("button", { name: "Skip installation for now" }).click();
    await page.getByRole("button", { name: "Go live" }).and(page.locator(":enabled")).waitFor();
    await page.screenshot({ path: resolve(evidence, "go-live-ready.png"), fullPage: true });
    await page.getByRole("button", { name: "Go live" }).click();
    await page.getByText("Your chat is live").waitFor();
    await page.screenshot({ path: resolve(evidence, "go-live-done.png"), fullPage: true });
    await page.goto(`${base}/app`);
    await page.waitForURL("**/app/home");
    await page.getByText("Setup complete", { exact: true }).waitFor();
    await page.getByText("Widget installation was skipped during setup.", { exact: true }).waitFor();
    await page.getByText("Daily requests used", { exact: true }).waitFor();
    await page.screenshot({ path: resolve(evidence, "home-dashboard.png"), fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.screenshot({ path: resolve(evidence, "home-dashboard-mobile.png"), fullPage: true });
    await page.setViewportSize({ width: 1280, height: 720 });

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
    await storefront(browser, { tenant: me.tenant_id, merchant, question: sample.message, errors });
    // The merchant inbox, by clicking.
    await page.goto(`${base}/app/inbox?case=${first.case_id}`);
    await page.getByRole("button", { name: "Reopen" }).click();
    await page.getByRole("button", { name: "Give back to bot" }).click();
    await page.getByRole("button", { name: "Take over" }).click();
    await page.getByRole("button", { name: "Give back to bot" }).waitFor();
    const typed = "Thanks for waiting, we are on it.";
    await page.getByLabel("Reply to the shopper").fill(typed);
    await page.getByRole("button", { name: "Reply", exact: true }).click();
    await page.getByText("Sent in the chat. An email copy is queued.").waitFor();
    await page.locator("[data-messages]").getByText(typed).waitFor();
    assert.equal(await page.locator("[data-messages]").getByText(typed).count(), 1);
    await page.screenshot({ path: resolve(evidence, "inbox.png") });
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.screenshot({ path: resolve(evidence, "inbox-mobile.png") });
    await page.setViewportSize({ width: 1280, height: 800 });
    // Resolving asks first: cancelling changes nothing.
    await page.getByRole("button", { name: "Resolve", exact: true }).click();
    const confirmResolve = page.getByRole("dialog", { name: "Resolve this conversation?" });
    await confirmResolve.getByRole("button", { name: "Cancel" }).click();
    await confirmResolve.waitFor({ state: "hidden" });
    assert.equal((await json(await merchant("get", desk), 200)).conversation.status, "human_owned");
    await page.getByRole("button", { name: "Resolve", exact: true }).click();
    await confirmResolve.getByRole("button", { name: "Mark resolved" }).click();
    await page.getByRole("button", { name: "Reopen" }).waitFor();
    assert.equal(await page.getByLabel("Reply to the shopper").isDisabled(), true);
    await page.getByRole("button", { name: "Resolved", exact: true }).click();
    await page.locator("[data-rows] button").first().waitFor();

    // Slow answers, two conversations: what is on screen is always what an action applies to.
    const ask = async (message) => {
      const shopper = await open(browser, { width: 390, height: 844 });
      const post = (path, data) => shopper.request.post(`${base}${path}`, { data, headers: { Origin: origin, "X-Resolv-Widget": "1" } });
      await json(await post(`/w/${me.tenant_id}/session`, { customer_ref: "widget" }), 200);
      return (await json(await post("/v1/chat", { message }), 200)).case_id;
    };
    const one = await ask("Race check one: what photographs do you need?");
    const two = await ask("Race check two: what photographs do you need?");
    const pattern = (id, rest = "") => `**/v1/desk/cases/${id}${rest}`;
    // Holds every matching request until released, and counts them.
    const hold = async (url) => {
      const waiting = [];
      let open_ = false;
      await page.route(url, (route) => (open_ ? route.continue() : waiting.push(route)));
      return { count: () => waiting.length, release: async () => { open_ = true; await Promise.all(waiting.map((route) => route.continue())); await page.unroute(url); } };
    };
    const until = async (check) => { for (let i = 0; i < 100 && !(await check()); i++) await page.waitForTimeout(100); assert.ok(await check()); };
    const row = (id) => page.locator(`[data-rows] [data-id="${id}"]`);
    const shows = (text) => page.locator("[data-messages]").getByText(text);
    const box = page.getByLabel("Reply to the shopper");
    await page.goto(`${base}/app/inbox`);
    await page.getByRole("button", { name: "All", exact: true }).click();
    await row(one).click();
    await shows("Race check one").waitFor();
    await page.getByText(/Sources cited/).click();
    await page.locator("[data-evidence]").getByText(/pilot-policy\.pdf/).first().waitFor();
    // The mock assistant keeps no passages, so this answer's evidence is supplied here.
    const cited = await owner.newPage();
    await cited.route(pattern(one), async (route) => {
      const response = await route.fetch();
      await route.fulfill({ response, json: { ...(await response.json()), evidence: [
        // The same stored passage twice, and the same words from another snapshot.
        { citations: ["Refund policy"], chunks: ["a", "a", "b"].map((snapshot_id) => (
          { snapshot_id, chunk_id: "c1", excerpt: "Synthetic passage.", clause: "2", page: null })) },
        { citations: ["Old policy"], chunks: [] },
      ] } });
    });
    await cited.goto(`${base}/app/inbox?case=${one}`);
    await cited.getByText("Sources cited: 2 · Passages shown: 2").click();
    assert.equal(await cited.getByText("Clause 2. Synthetic passage.").count(), 2);
    await cited.getByText("Cited in answers with passages: Refund policy. A cited source may have no passage here.").waitFor();
    await cited.getByText("Old policy (passage not available)").waitFor();
    await cited.close();

    // Unintercepted: the signed-in owner can read the case route the panel uses.
    const real = await json(await owner.request.get(`${base}/v1/cases/${one}`), 200);
    assert.equal(real.case_id, one);
    assert.ok(Array.isArray(real.pending_tasks) && "workflow_status" in real);

    // A slow workflow read holds nothing up, and its late answer never lands on another case.
    const slow = await owner.newPage();
    let releaseFlow;
    const heldFlow = new Promise((done) => { releaseFlow = done; });
    const synthetic = (status) => ({ json: { workflow_status: status, pending_tasks: [] } });
    await slow.route(`**/v1/cases/${one}`, async (route) => { await heldFlow; await route.fulfill(synthetic("late_answer")); });
    await slow.route(`**/v1/cases/${two}`, (route) => route.fulfill(synthetic("second_case")));
    await slow.goto(`${base}/app/inbox?case=${one}`);
    await slow.locator("[data-messages]").getByText("Race check one").waitFor();
    await slow.getByText("Loading workflow status…").waitFor();
    assert.equal(await slow.getByRole("button", { name: "Take over" }).isEnabled(), true);
    assert.equal(await slow.getByRole("button", { name: "Resolve", exact: true }).isEnabled(), true);
    assert.equal(await slow.getByLabel("Reply to the shopper").isEnabled(), true);
    await slow.getByRole("button", { name: "All", exact: true }).click();
    await slow.locator(`[data-rows] [data-id="${two}"]`).click();
    await slow.getByText("Workflow: second case").waitFor();
    const late = slow.waitForResponse((r) => r.url().endsWith(`/v1/cases/${one}`));
    releaseFlow();
    await late;
    await slow.waitForTimeout(300);
    assert.equal(await slow.getByText("Workflow: late answer").count(), 0);
    assert.equal(await slow.getByText("Workflow: second case").isVisible(), true);
    await slow.close();

    // Synthetic answers from here: the mock assistant raises no approvals.
    const flow = await owner.newPage();
    let caseReply = { status: 200, json: { workflow_status: "waiting_approval", pending_tasks: [{ id: "t", type: "refund_approval", amount: 500, order_id: "A-1" }] } };
    await flow.route(`**/v1/cases/${one}`, (route) => route.fulfill(caseReply));
    await flow.goto(`${base}/app/inbox?case=${one}`);
    await flow.getByText("Workflow: waiting approval").waitFor();
    await flow.getByText("Waiting for approval: refund approval, amount 500, order A-1.").waitFor();
    assert.equal(await flow.getByRole("link", { name: "Open approvals" }).getAttribute("href"), "/app/approvals");
    await flow.screenshot({ path: resolve(evidence, "inbox-workflow.png"), fullPage: true });
    caseReply = { status: 500, json: {} };
    await flow.reload();
    await flow.getByText("Couldn't load approval and workflow status.").waitFor();
    await flow.locator("[data-messages]").getByText("Race check one").waitFor();
    // The list answering after the failed lookup must not wipe the message.
    let release;
    const gate = new Promise((done) => { release = done; });
    await flow.route(/\/v1\/desk\/cases\?/, async (route) => { await gate; await route.continue(); });
    const asked = [];  // workflow reads for a conversation the desk route rejects
    flow.on("request", (r) => { if (r.url().endsWith("/v1/cases/no-such-case")) asked.push(r.url()); });
    await flow.goto(`${base}/app/inbox?case=no-such-case`);
    await flow.getByText("That conversation wasn't found.").waitFor();
    const listed = flow.waitForResponse((r) => r.url().includes("/v1/desk/cases?"));
    release();
    await listed;
    await flow.waitForTimeout(300);
    assert.equal(await flow.getByText("That conversation wasn't found.").isVisible(), true);
    assert.equal(new URL(flow.url()).search, "");
    assert.equal(await flow.locator("[data-case]").isHidden(), true);
    assert.deepEqual(asked, []);
    await flow.close();

    let held = await hold(pattern(two));
    await row(two).click();
    await page.locator("[data-case]").waitFor({ state: "hidden" });
    assert.equal(await page.getByRole("button", { name: /^(Take over|Give back to bot|Resolve|Reopen)$/ }).count(), 0);
    await row(one).click();  // left before the other one answered
    await shows("Race check one").waitFor();
    await held.release();
    await page.waitForTimeout(500);
    assert.equal(await shows("Race check two").count(), 0);
    assert.equal(new URL(page.url()).searchParams.get("case"), one);

    held = await hold(pattern(one, "/action"));
    await page.getByRole("button", { name: "Take over" }).dblclick();
    await page.waitForTimeout(300);
    assert.equal(held.count(), 1);
    await row(two).click();
    await shows("Race check two").waitFor();
    await held.release();
    await page.waitForTimeout(800);
    assert.equal(new URL(page.url()).searchParams.get("case"), two);
    assert.equal(await shows("Race check one").count(), 0);

    await page.route(pattern(one), (route) => route.fulfill({ status: 500, json: { detail: "broken" } }), { times: 1 });
    await row(one).click();
    await page.getByText("Broken.").waitFor();
    assert.equal(await page.locator("[data-case]").isVisible(), false);
    await row(one).click();
    await shows("Race check one").waitFor();

    // A reply in flight: one send, and a newer draft survives it.
    held = await hold(pattern(one, "/reply"));
    await box.fill("First answer");
    await page.getByRole("button", { name: "Reply", exact: true }).dblclick();
    await box.fill("A second thought");
    await row(two).click();
    await shows("Race check two").waitFor();
    assert.equal(await box.inputValue(), "");
    assert.equal(held.count(), 1);
    await held.release();
    await row(one).click();
    await shows("First answer").waitFor();
    assert.equal(await box.inputValue(), "A second thought");

    // A lost answer is retried with the same key, even after the text was edited and put back.
    const keys = [];
    await page.route(pattern(one, "/reply"), async (route) => {
      keys.push(route.request().headers()["idempotency-key"]);
      if (keys.length === 1) { await route.fetch(); return route.abort(); }
      return route.continue();
    });
    await page.getByRole("button", { name: "Reply", exact: true }).click();
    await page.getByText(/Your reply is still here/).waitFor();
    await box.fill("A second thought!");
    await box.fill("A second thought");
    await page.getByRole("button", { name: "Reply", exact: true }).click();
    await until(async () => (await box.inputValue()) === "");
    assert.equal(keys[0], keys[1]);
    await page.unroute(pattern(one, "/reply"));
    await until(async () => (await shows("A second thought").count()) === 1);

    // Resolve asks first: Escape changes nothing, confirm sends once.
    const actionsSent = [];
    const countActions = (request) => { if (request.url().endsWith(`${one}/action`)) actionsSent.push(request.postDataJSON().action); };
    page.on("request", countActions);
    const dialog = page.getByRole("dialog", { name: "Resolve this conversation?" });
    await page.getByRole("button", { name: "Resolve", exact: true }).click();
    await page.keyboard.press("Escape");
    await dialog.waitFor({ state: "hidden" });
    assert.deepEqual(actionsSent, []);
    await page.getByRole("button", { name: "Resolve", exact: true }).click();
    await dialog.getByRole("button", { name: "Mark resolved" }).dblclick();
    await page.getByRole("button", { name: "Reopen" }).click();
    await page.getByRole("button", { name: "Resolve", exact: true }).waitFor();
    assert.deepEqual(actionsSent, ["resolve", "reopen"]);
    assert.equal(await box.isDisabled(), false);
    // Resolved in another tab while the question is open: the question goes away.
    await page.getByRole("button", { name: "Resolve", exact: true }).click();
    await json(await merchant("post", `/v1/desk/cases/${one}/action`, { action: "resolve" }), 200);
    await dialog.waitFor({ state: "hidden", timeout: 15000 });
    assert.deepEqual(actionsSent, ["resolve", "reopen"]);
    await page.getByRole("button", { name: "Reopen" }).click();
    await page.getByRole("button", { name: "Resolve", exact: true }).waitFor();
    page.off("request", countActions);

    // Resolved elsewhere while this page is behind: the reply is refused and kept.
    await box.fill("Too late");
    await json(await merchant("post", `/v1/desk/cases/${one}/action`, { action: "resolve" }), 200);
    await page.getByRole("button", { name: "Reply", exact: true }).click();
    await page.getByRole("button", { name: "Reopen" }).waitFor();
    assert.equal(await box.isDisabled(), true);
    assert.equal(await box.inputValue(), "Too late");
    const changed = "This conversation changed somewhere else. You're seeing the latest now.";
    await page.getByText(changed).waitFor();

    // Two tabs on one conversation: the tab left behind is told, and its draft is kept.
    const three = await ask("Two tabs check: what photographs do you need?");
    const tab = async () => {
      const view = await owner.newPage();
      view.on("pageerror", (error) => errors.push(error.name));
      await view.goto(`${base}/app/inbox?case=${three}`);
      await view.getByRole("button", { name: "Take over" }).waitFor();
      return view;
    };
    const behind = await tab(), ahead = await tab();
    const draftBox = behind.getByLabel("Reply to the shopper");
    await draftBox.fill("My half-written answer");
    await ahead.getByRole("button", { name: "Take over" }).click();
    await ahead.getByRole("button", { name: "Give back to bot" }).waitFor();
    await behind.getByText(changed).waitFor({ timeout: 15000 });
    await behind.getByRole("button", { name: "Give back to bot" }).waitFor();
    assert.equal(await draftBox.inputValue(), "My half-written answer");
    // The tab that made the change is not told about its own.
    await ahead.getByLabel("Reply to the shopper").fill("Answered from the other tab.");
    await ahead.getByRole("button", { name: "Reply", exact: true }).click();
    await ahead.getByText(/Sent in the chat/).waitFor();
    await ahead.locator("[data-messages]").getByText("Answered from the other tab.").waitFor();
    assert.equal(await ahead.getByText(changed).isVisible(), false);
    // Another teammate's reply counts as a change, even with the status unchanged.
    await behind.locator("[data-messages]").getByText("Answered from the other tab.").waitFor({ timeout: 15000 });
    assert.equal(await behind.getByText(changed).isVisible(), true);
    assert.equal(await draftBox.inputValue(), "My half-written answer");
    // Picking another conversation clears the notice.
    await behind.getByRole("button", { name: "All", exact: true }).click();
    await behind.locator(`[data-rows] [data-id="${one}"]`).click();
    await behind.locator("[data-messages]").getByText("Race check one").waitFor();
    assert.equal(await behind.getByText(changed).isVisible(), false);
    await behind.close();
    await ahead.close();

    // Handed to another teammate: same status and messages, only the assignee differs. The DTO is
    // synthetic, so this covers what the screen does, not two operators claiming at the backend.
    const handed = await owner.newPage();
    let assignee = null;
    await handed.route(pattern(three), async (route) => {
      const response = await route.fetch();
      const data = await response.json();
      if (assignee) data.conversation.assignee = assignee;
      await route.fulfill({ response, json: data });
    });
    await handed.goto(`${base}/app/inbox?case=${three}`);
    await handed.getByRole("button", { name: "Give back to bot" }).waitFor();
    await handed.getByLabel("Reply to the shopper").fill("Still typing");
    assert.equal(await handed.getByText(changed).isVisible(), false);
    assignee = "Synthetic teammate";
    await handed.getByText(changed).waitFor({ timeout: 15000 });
    assert.equal(await handed.getByLabel("Reply to the shopper").inputValue(), "Still typing");
    await handed.close();

    // A refused request names the reference the server gave it; a conflict needs none.
    await page.getByRole("button", { name: "Reopen" }).click();
    await page.getByRole("button", { name: "Resolve", exact: true }).waitFor();
    await page.route(pattern(one, "/action"), (route) => route.fulfill({ status: 500,
      json: { detail: "Request could not be completed", error: { code: "REQUEST_FAILED", request_id: "synthetic-reference-1" } } }), { times: 1 });
    await page.getByRole("button", { name: "Give back to bot" }).click();
    await page.getByText("Request could not be completed. Reference: synthetic-reference-1").waitFor();
    await page.route(pattern(one, "/action"), (route) => route.fulfill({ status: 409,
      json: { detail: "reopen the case first", error: { code: "CONFLICT", request_id: "synthetic-reference-2" } } }), { times: 1 });
    await page.getByRole("button", { name: "Give back to bot" }).click();
    await page.getByText("Reopen the case first.").waitFor();
    assert.equal(await page.getByText("synthetic-reference-2").count(), 0);
    // Synthetic refusals: a 403 names its reference when it has one; 422 and 429 never do.
    for (const [status, error, shown] of [
      [403, { request_id: "synthetic-reference-3" }, "Not allowed here. Reference: synthetic-reference-3"],
      [403, {}, "Not allowed here."],
      [422, { request_id: "synthetic-reference-4" }, "Check the request."],
      [429, { request_id: "synthetic-reference-5" }, "Too many requests. Try again in 60 seconds."],
      [500, {}, "Request could not be completed."],
    ]) {
      const detail = { 403: "not allowed here", 422: "check the request", 500: "request could not be completed" }[status];
      await page.route(pattern(one, "/action"), (route) => route.fulfill({ status, json: { detail, error } }), { times: 1 });
      await page.getByRole("button", { name: "Give back to bot" }).click();
      await page.getByText(shown, { exact: true }).waitFor();
    }

    // A teammate writes, then our own action is refused: their change is still announced.
    assert.equal(await page.getByText(changed).isVisible(), false);
    await json(await merchant("post", `/v1/desk/cases/${one}/reply`, { body: "A teammate wrote this." },
      { "Idempotency-Key": randomUUID() }), 200);
    await page.route(pattern(one, "/action"), (route) => route.fulfill({ status: 422,
      json: { detail: "that was refused" } }), { times: 1 });
    await page.getByRole("button", { name: "Give back to bot" }).click();
    await page.getByText("That was refused.", { exact: true }).waitFor();
    await page.locator("[data-messages]").getByText("A teammate wrote this.").waitFor();
    assert.equal(await page.getByText(changed).isVisible(), true);

    // A stale page and an ended session are said plainly, without retrying.
    await page.goto(`${base}/app/inbox?case=${first.case_id}`);
    await page.getByRole("button", { name: "Reopen" }).waitFor();
    await page.route("**/action", (route) => route.fulfill({ status: 403,
      json: { detail: "CSRF validation failed", error: { code: "CSRF_FAILED" } } }), { times: 1 });
    await page.getByRole("button", { name: "Reopen" }).click();
    await page.getByText("This page is out of date. Reload it and try again.").waitFor();
    await owner.clearCookies();
    await page.getByRole("button", { name: "Reopen" }).click();
    await page.waitForURL("**/login?expired=1&next=%2Fapp%2Finbox");

    // Handoff contact, against the real routes.
    const second = await open(browser, { width: 390, height: 844 });
    const help = await second.newPage();
    record(help, events, errors);
    await help.goto(`${base}/w/${me.tenant_id}`);
    await help.getByRole("button", { name: "Talk to a person" }).click();
    await help.getByLabel("Your email").fill("not-an-email");
    await help.getByRole("button", { name: "Send to the team" }).click();
    await help.getByText("Enter an email like name@example.com.").waitFor();
    await help.getByLabel("Your email").fill("shopper@example.invalid");
    await help.screenshot({ path: resolve(evidence, "widget-handoff-form.png") });
    const sent = await clickAndRespond(help, help.getByRole("button", { name: "Send to the team" }),
      `/v1/customer/cases/${await help.evaluate((key) => localStorage.getItem(key), `resolv:${me.tenant_id}:case`)}/handoff`, "POST");
    assert.equal(sent.status(), 200);
    await help.getByText(/Your contact details are saved/).waitFor();

    // A photo for the team: wrong type refused before sending, a lost connection keeps the form, then saved.
    await help.getByRole("button", { name: "Add a photo" }).click();
    const picker = help.getByLabel("Photo");
    const sendPhoto = help.getByRole("button", { name: "Send photo" });
    const photos = [];
    help.on("request", (request) => { if (request.url().endsWith("/evidence")) photos.push(request.url()); });
    await sendPhoto.click();
    await help.getByText("Choose a photo first.").waitFor();
    await picker.setInputFiles({ name: "note.txt", mimeType: "text/plain", buffer: Buffer.from("synthetic") });
    await sendPhoto.click();
    await help.getByText("Only PNG and JPEG photos can be sent.").waitFor();
    assert.equal(photos.length, 0);
    await picker.setInputFiles({ name: "parcel.png", mimeType: "image/png", buffer: Buffer.from("89504e470d0a1a0a00000000", "hex") });
    await second.route("**/evidence", (route) => route.abort(), { times: 1 });
    await sendPhoto.click();
    await help.getByText("Check your connection and try again.").waitFor();
    const photoSaved = help.waitForResponse((response) => response.url().endsWith("/evidence"));
    await sendPhoto.click();
    assert.equal((await photoSaved).status(), 200);
    await help.getByText("The team can't see it in their inbox yet").waitFor();
    await help.getByRole("button", { name: "Add another photo" }).waitFor();
    assert.equal(await help.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await help.screenshot({ path: resolve(evidence, "widget-photo.png") });

    // Verification is off for this brand, so nothing offers it. With the server's flag on and synthetic
    // answers, a wrong code is refused, the right one verifies, and the offer goes away.
    assert.equal(await help.getByRole("button", { name: "Verify your order" }).count(), 0);
    await help.route(`**/w/${me.tenant_id}`, async (route) => {
      const response = await route.fetch();
      await route.fulfill({ response, body: (await response.text()).replace("<body ", '<body data-verify="on" ') });
    });
    await help.route("**/v1/customer/verification**", (route) => {
      const body = route.request().postDataJSON();
      if (body.order_id) return route.fulfill({ json: { challenge_id: "synthetic", message: "If the order has a registered email, a code will be sent there." } });
      return route.fulfill(body.code === "123456" ? { json: { verified: true } } : { status: 400, json: { detail: "code is invalid or expired" } });
    });
    await help.reload();
    await help.getByRole("button", { name: "Verify your order" }).click();
    await help.getByLabel("Order number").fill("A-100");
    await help.getByRole("button", { name: "Send code" }).click();
    await help.getByLabel("6-digit code").fill("000000");
    await help.getByRole("button", { name: "Confirm" }).click();
    await help.getByText("That code is wrong or has expired.").waitFor();
    await help.getByLabel("6-digit code").fill("123456");
    await help.getByRole("button", { name: "Confirm" }).click();
    await help.getByText("Your order is verified for this conversation.").waitFor();
    assert.equal(await help.getByRole("button", { name: "Verify your order" }).count(), 0);
    assert.equal(await help.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await help.screenshot({ path: resolve(evidence, "widget-verified.png") });
    await help.unrouteAll();

    // The same form on a shop on another origin: dismissed, resumed, refused and sent once.
    const shop = await shopServer();
    try {
      const { context, page: front, chat: inner } = await shopper(browser, { width: 1280, height: 860 }, errors);
      await front.goto(`http://127.0.0.1:${shop.address().port}/?tenant=${me.tenant_id}`);
      await inner.locator("#launcher").click();
      await inner.getByRole("button", { name: "Talk to a person" }).first().click();
      const again = inner.getByRole("button", { name: "Leave your contact details" });
      await inner.getByRole("button", { name: "Not now" }).click();
      await again.click();
      await inner.getByRole("button", { name: "Not now" }).click();
      await front.reload();  // the open state is remembered
      await again.click();
      const email = inner.getByLabel("Your email"), order = inner.getByLabel("Order number (optional)");
      const submit = inner.getByRole("button", { name: "Send to the team" });
      await email.fill("shopper@example.invalid");
      await order.fill("<12>");
      await submit.click();
      await inner.getByText("Use letters, numbers, spaces and # . / - only.").waitFor();
      await order.fill("#10023");
      const posted = [];
      let answer = { status: 500, json: {} };
      await context.route("**/handoff", (route) => {
        posted.push(route.request().postDataJSON());
        return answer ? route.fulfill(answer) : route.continue();
      });
      await submit.click();
      await inner.getByText("That didn't send. Check the details and try again.").waitFor();
      answer = { status: 404, json: { detail: "case not found" } };
      await submit.click();
      await inner.getByText("This conversation isn't available any more.").waitFor();
      await front.reload();
      await again.click();
      await email.fill("shopper@example.invalid");
      answer = null;
      await submit.dblclick();
      await inner.getByText(/Your contact details are saved/).waitFor();
      assert.equal(posted.length, 3);
      assert.deepEqual(posted[2], { email: "shopper@example.invalid", order_number: null });
      await front.reload();
      await inner.getByText("Sent to the team. Their replies will show here.").waitFor();
      assert.equal(await again.count(), 0);
      assert.equal(await email.count(), 0);
      // Sent from elsewhere already (another device): said plainly, and not offered again.
      await inner.locator("html").evaluate(() => Object.keys(localStorage).filter((k) => k.endsWith(":handoff")).forEach((k) => localStorage.removeItem(k)));
      await front.reload();
      await again.click();
      answer = { status: 409, json: { detail: "handoff contact already submitted" } };
      await email.fill("other@example.invalid");
      await submit.click();
      await inner.getByText("Contact details were already sent for this conversation.").waitFor();
      assert.equal(await again.count(), 0);
      // An ended session is said plainly.
      await inner.locator("html").evaluate(() => Object.keys(localStorage).filter((k) => k.endsWith(":handoff")).forEach((k) => localStorage.removeItem(k)));
      await front.reload();
      await again.click();
      answer = { status: 401, json: {} };
      await email.fill("shopper@example.invalid");
      await submit.click();
      await inner.getByText("Your chat timed out").waitFor();
      await context.close();

      // A submission that is still out when the shopper moves on stays recoverable.
      const late = await shopper(browser, { width: 1280, height: 860 }, errors);
      const held = [];
      await late.context.route("**/handoff", (route) => held.push(route));
      await late.page.goto(`http://127.0.0.1:${shop.address().port}/?tenant=${me.tenant_id}`);
      await late.chat.locator("#launcher").click();
      const talk = () => late.chat.getByRole("button", { name: "Talk to a person" }).first().click();
      const retry = late.chat.getByRole("button", { name: "Leave your contact details" });
      const failed = late.chat.getByText("Your contact details didn't send.");
      const fill = () => late.chat.getByLabel("Your email").fill("shopper@example.invalid");
      const go = () => late.chat.getByRole("button", { name: "Send to the team" }).click();
      const arrived = async (n) => { for (let i = 0; i < 100 && held.length < n; i++) await late.page.waitForTimeout(100); assert.equal(held.length, n); };
      const fail = (route) => route.fulfill({ status: 500, json: {} });
      await talk();
      await fill(); await go(); await arrived(1);
      await late.chat.getByRole("button", { name: "Not now" }).click();  // closed while sending
      await fail(held[0]);
      await failed.waitFor();
      await retry.click();
      await fill(); await go(); await arrived(2);
      await late.chat.getByLabel("Your question").fill("Are you there?");  // another message while sending
      await Promise.all([
        late.page.waitForResponse((r) => new URL(r.url()).pathname === "/v1/chat"),
        late.chat.getByRole("button", { name: "Send", exact: true }).click(),
      ]);
      await late.chat.getByLabel("Your email").waitFor({ state: "detached" });
      await late.page.waitForTimeout(500);  // the reply is drawn before the submission fails
      await fail(held[1]);
      await failed.nth(1).waitFor();
      await retry.click();
      await fill(); await go(); await arrived(3);
      // An old conversation's late answer must not unlock the new one's submission.
      await late.chat.getByRole("button", { name: "New conversation" }).click();
      await late.chat.locator("#confirm-yes").click();
      await talk();
      await fill(); await go(); await arrived(4);
      await fail(held[2]);
      await late.page.waitForTimeout(500);
      await late.chat.getByRole("button", { name: "Not now" }).click();
      assert.equal(await retry.count(), 0);  // still sending, so not offered again
      await fail(held[3]);
      await retry.waitFor();
      await late.context.close();
    } finally {
      shop.close();
    }
    assert.deepEqual(errors, []);
  } finally {
    writeFileSync(resolve(evidence, "network.json"), JSON.stringify({ events, errors }, null, 2));
    await browser.close();
  }
});
