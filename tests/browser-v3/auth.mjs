import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { test } from "node:test";
import { engine, fixtureAccess, launch } from "./fixture.mjs";

const base = process.env.E2E_BASE_URL || "http://127.0.0.1:18080";
const evidence = resolve(process.env.E2E_EVIDENCE_DIR || "../../artifacts/browser-v3");
const email = `${randomUUID()}@example.test`;
const password = randomUUID();
const statuses = [];
const errors = [];
const external = [];

function fixture(action, details = {}, account = email) {
  return fixtureAccess(action, account, details);
}

async function open(browser, viewport = { width: 1280, height: 800 }) {
  const context = await browser.newContext({ viewport, reducedMotion: "reduce" });
  await context.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin === base) return route.continue();
    external.push(url.origin);
    return route.abort();
  });
  const page = await context.newPage();
  page.on("pageerror", (error) => errors.push(error.name));
  page.on("response", (response) => {
    const url = new URL(response.url());
    if (url.origin !== base || response.request().method() === "GET") return;
    statuses.push({ method: response.request().method(), path: url.pathname.replace(/\/w\/[^/]+\//, "/w/[tenant]/"), status: response.status() });
  });
  return { context, page };
}

async function submit(page, path, button, status) {
  const loaded = page.waitForEvent("load").catch(() => {}); // Only awaited when the form loads a new page.
  const [result] = await Promise.all([
    page.waitForResponse((response) => new URL(response.url()).pathname === path && response.request().method() === "POST"),
    button.click(),
  ]);
  // Without this WebKit cancels the next visit because the answer is still loading.
  if (result.request().isNavigationRequest()) await loaded;
  if (status !== undefined) assert.equal(result.status(), status, path);
  return result.status();
}

const currentSession = (context) => context.request.get(`${base}/v1/auth/session`);
async function sessionToken(context) {
  const owner = (await context.cookies()).find((item) => item.name === "d2c_owner");
  // Playwright's WebKit on Windows reports every cookie as SameSite=None, whatever the server sent.
  const lax = (engine === "webkit" && process.platform === "win32") || owner?.sameSite === "Lax";
  assert.ok(owner && owner.httpOnly && lax, "canonical owner cookie must be HttpOnly and Lax");
  return owner.value;
}

async function login(page, secret, { next = "", status = 303 } = {}) {
  await page.goto(`${base}/login${next ? `?next=${encodeURIComponent(next)}` : ""}`);
  await page.getByRole("heading", { name: "Welcome back" }).waitFor();
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(secret);
  await submit(page, "/login", page.getByRole("button", { name: "Log in", exact: true }), status);
}

async function recover(page, account) {
  await page.goto(`${base}/forgot-password`);
  await page.getByLabel("Email", { exact: true }).fill(account);
  await submit(page, "/v1/auth/forgot-password", page.getByRole("button", { name: "Send reset link" }), 200);
  await page.getByRole("heading", { name: "Check your email" }).waitFor();
  return page.locator(".sent p").innerText();
}

async function openResetLink(page, url) {
  try {
    await page.goto(url);
  } catch {
    throw new Error("Could not navigate to the synthetic reset link");
  }
}

async function fillReset(page, url, replacement) {
  await openResetLink(page, url);
  await page.getByLabel("New password", { exact: true }).fill(replacement);
  await page.getByLabel("Confirm password", { exact: true }).fill(replacement);
  assert.ok(!new URL(page.url()).hash, "Reset fragment should be removed");
  return page.getByRole("button", { name: "Save new password" });
}

async function assertNoOverflow(page) {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
}

test("Batch 1B actual V3 auth, email verification, recovery and browser boundaries", { timeout: 135_000 }, async () => {
  const browser = await launch();
  mkdirSync(evidence, { recursive: true });
  try {
    const { context: owner, page } = await open(browser);
    const { context: shopper, page: mobile } = await open(browser, { width: 390, height: 844 });
    await page.goto(`${base}/signup`);
    await page.getByRole("heading", { name: "Start free" }).waitFor();
    await page.screenshot({ path: resolve(evidence, "v3-signup-desktop.png") });
    await page.keyboard.press("Tab");
    // WebKit, like Safari, leaves links out of the Tab order unless the person turns that on.
    assert.equal(await page.evaluate(() => document.activeElement.textContent.trim() || document.activeElement.labels?.[0]?.textContent.trim()),
      engine === "webkit" ? "Brand name" : "← Back to website");
    await page.getByLabel("Brand name").fill("Synthetic auth brand");
    await page.getByLabel("Work email").fill("not-an-email");
    await page.getByLabel("Password", { exact: true }).fill("short");
    const create = page.getByRole("button", { name: "Create account" });
    const before = statuses.length;
    await create.click();
    assert.equal(await page.locator("#email").evaluate((input) => input.validity.valid), false);
    assert.equal(statuses.length, before);
    await page.getByLabel("Work email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Show", exact: true }).focus();
    await page.keyboard.press("Space");
    assert.equal(await page.locator("#password").getAttribute("type"), "text");
    await page.keyboard.press("Space");
    assert.equal(await page.locator("#password").getAttribute("type"), "password");
    await submit(page, "/signup", create, 303);
    await page.waitForURL("**/verify-email");
    await page.getByRole("heading", { name: "Verify your email" }).waitFor();
    assert.equal((await currentSession(owner)).status(), 401);
    assert.equal((await owner.request.get(`${base}/v1/me`)).status(), 401);
    assert.equal((await owner.cookies()).some(({ name }) => name === "d2c_owner"), false);
    assert.equal(fixture("stats").exists, false);
    const pending = (await owner.cookies()).find(({ name }) => name === "d2c_registration");
    assert.ok(pending?.httpOnly);
    assert.equal(new URL(page.url()).search, "");
    await page.reload();
    const resend = page.getByRole("button", { name: /Resend code/ });
    assert.equal(await resend.isDisabled(), true);
    assert.equal(await page.getByText(email, { exact: true }).count(), 0);
    await page.screenshot({ path: resolve(evidence, "v3-verify-email-desktop.png") });
    assert.equal((await owner.request.post(`${base}/v1/auth/verify-email`, {
      headers: { Origin: base }, data: { code: "000000" },
    })).status(), 403);
    assert.equal((await owner.request.post(`${base}/v1/auth/resend-verification`, {
      headers: { Origin: "https://foreign.invalid" }, data: {},
    })).status(), 403);

    const code = page.getByLabel("Verification code");
    const verify = page.getByRole("button", { name: "Verify email", exact: true });
    const originalCode = fixture("verification").code;
    assert.ok(/^[0-9]{6}$/.test(originalCode));
    await code.fill(originalCode === "000000" ? "000001" : "000000");
    await submit(page, "/v1/auth/verify-email", verify, 400);
    await page.getByRole("alert").waitFor();
    assert.equal((await currentSession(owner)).status(), 401);
    fixture("expire-verification");
    await code.fill(originalCode);
    await submit(page, "/v1/auth/verify-email", verify, 400);
    await page.getByRole("alert").waitFor();
    assert.equal((await currentSession(owner)).status(), 401);
    fixture("allow-verification-resend");
    await page.goto(`${base}/verify-email`);
    await submit(page, "/v1/auth/resend-verification", resend, 303);
    await page.waitForURL((url) => url.pathname === "/verify-email");
    const replacementCode = fixture("verification").code;
    assert.ok(/^[0-9]{6}$/.test(replacementCode));
    if (originalCode !== replacementCode) {
      await code.fill(originalCode);
      await submit(page, "/v1/auth/verify-email", verify, 400);
      await page.getByRole("alert").waitFor();
    }
    await page.waitForLoadState("load");
    await code.focus();
    assert.ok(await code.evaluate((field, value) => {
      const clipboard = new DataTransfer();
      clipboard.setData("text/plain", `${value.slice(0, 3)} ${value.slice(3)}`);
      field.dispatchEvent(new ClipboardEvent("paste", { clipboardData: clipboard, data: clipboard.getData("text/plain"), dataType: "text/plain", bubbles: true, cancelable: true }));
      return field.value === value;
    }, replacementCode));
    await submit(page, "/v1/auth/verify-email", verify, 303);
    await page.waitForURL("**/app/brand?setup=1");
    await page.getByRole("status").getByText("Account created", { exact: true }).waitFor();
    const session = await currentSession(owner);
    assert.equal(session.status(), 200);
    assert.match(session.headers()["cache-control"], /no-store/);
    const merchant = await session.json();
    const original = await sessionToken(owner);
    assert.equal(fixture("stats").exists, true);
    await page.goto(base);
    await page.getByRole("link", { name: "Console", exact: true }).first().waitFor();
    assert.equal(await page.getByRole("link", { name: "Log in", exact: true }).count(), 0);
    await page.goto(`${base}/app/account`);
    await page.getByRole("heading", { name: "Settings" }).waitFor();
    await page.getByText("Verified", { exact: true }).waitFor();
    await page.reload();
    assert.equal((await currentSession(owner)).status(), 200);
    assert.equal((await owner.request.post(`${base}/v1/auth/password`, { headers: { Origin: base }, data: {
      current_password: password, new_password: randomUUID(),
    } })).status(), 403);
    assert.equal((await owner.request.post(`${base}/logout`, { headers: { Origin: "https://foreign.invalid", "X-CSRF-Token": merchant.csrf_token } })).status(), 403);
    assert.equal((await owner.request.post(`${base}/logout`, { headers: { Origin: base } })).status(), 403);
    assert.equal((await currentSession(owner)).status(), 200);

    await mobile.goto(`${base}/signup`);
    await assertNoOverflow(mobile);
    await mobile.getByLabel("Brand name").fill("Duplicate brand");
    await mobile.getByLabel("Work email").fill(email);
    await mobile.getByLabel("Password", { exact: true }).fill(password);
    await submit(mobile, "/signup", mobile.getByRole("button", { name: "Create account" }), 303);
    await mobile.waitForURL("**/verify-email");
    await mobile.getByRole("heading", { name: "Verify your email" }).waitFor();
    await assertNoOverflow(mobile);
    assert.equal((await currentSession(shopper)).status(), 401);
    assert.equal((await shopper.request.post(`${base}/w/${merchant.tenant_id}/session`, { data: { customer_ref: "synthetic-shopper" } })).status(), 200);
    assert.equal((await shopper.request.get(`${base}/v1/customer/session`)).status(), 200);
    assert.equal((await currentSession(shopper)).status(), 401);
    assert.equal((await owner.request.get(`${base}/v1/customer/session`)).status(), 401);
    assert.equal((await shopper.request.post(`${base}/v1/auth/forgot-password`, { headers: { Origin: "https://foreign.invalid" }, data: { email } })).status(), 403);

    await page.locator(".section").getByRole("button", { name: "Log out", exact: true }).click();
    const logout = page.getByRole("dialog", { name: "Are you sure you want to log out?" });
    await logout.waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await logout.isVisible(), false);
    await page.locator(".section").getByRole("button", { name: "Log out", exact: true }).click();
    await submit(page, "/logout", logout.getByRole("button", { name: "Log out", exact: true }), 303);
    const replay = await browser.newContext();
    await replay.addCookies([{ name: "d2c_owner", value: original, url: base }]);
    assert.equal((await currentSession(replay)).status(), 401);
    await replay.close();

    for (let i = 0; i < 5; i += 1) await login(page, randomUUID(), { status: 401 });
    await page.locator("button[data-lock-seconds]:disabled").waitFor();
    assert.equal(await page.locator("button[data-lock-seconds]").isDisabled(), true);
    assert.equal((await owner.request.post(`${base}/login`, { data: { email, password } })).status(), 401);
    assert.equal(fixture("expire-lock").changed, 1);
    await login(page, password, { next: "//foreign.invalid/app/account" });
    await page.waitForURL("**/app/brand?setup=1");
    const expiring = await sessionToken(owner);
    assert.equal(fixture("expire-session", { token: expiring }).changed, 1);
    assert.equal((await currentSession(owner)).status(), 401);
    await page.goto(`${base}/app/account`);
    await page.getByRole("heading", { name: "You've been logged out for security." }).waitFor();
    await page.getByRole("link", { name: "Log in again" }).click();
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await submit(page, "/login", page.getByRole("button", { name: "Log in", exact: true }), 303);
    await page.waitForURL("**/app/account");
    const preResetSession = await sessionToken(owner);

    // Recovery uses separate anonymous contexts. The outbox helper reads the encrypted delivery only.
    await shopper.clearCookies();
    const unknown = `${randomUUID()}@example.test`;
    const missing = await recover(mobile, unknown);
    assert.deepEqual(fixture("stats", {}, unknown), { exists: false });
    assert.equal(await recover(mobile, email), missing);
    assert.deepEqual(fixture("stats"), { exists: true, resets: 1, used: 0, pending: 1 });
    const expired = fixture("expire-reset").url;
    const expiredButton = await fillReset(mobile, expired, randomUUID());
    await submit(mobile, "/v1/auth/reset-password", expiredButton, 400);
    await mobile.getByRole("heading", { name: "This reset link is invalid or expired." }).waitFor();
    const invalid = await fillReset(mobile, `${base}/reset-password#token=${randomUUID()}`, randomUUID());
    await submit(mobile, "/v1/auth/reset-password", invalid, 400);
    await recover(mobile, email);
    const valid = fixture("mail").url;
    const replacement = randomUUID();
    const other = await open(browser);
    // A fresh tab accepts the complete captured link. Refreshing the scrubbed URL
    // leaves no token. Pasting the original link into that tab can be a hash-only
    // navigation, so the existing document must accept the new fragment too.
    await openResetLink(other.page, valid);
    const resetForm = other.page.locator("#reset");
    await resetForm.getByRole("button", { name: "Save new password" }).waitFor({ timeout: 5000 });
    assert.ok(other.page.url() === `${base}/reset-password`, "Reset URL should contain no query or fragment");
    assert.equal(await resetForm.evaluate((form) => Boolean(form.elements.token.value)), true);
    await other.page.reload();
    await other.page.locator("#reset-link-error").waitFor();
    assert.equal(await resetForm.isHidden(), true);
    assert.equal(await resetForm.evaluate((form) => Boolean(form.elements.token.value)), false);
    const sameDocument = await other.page.evaluateHandle(() => document);
    await openResetLink(other.page, valid);
    await resetForm.getByRole("button", { name: "Save new password" }).waitFor({ timeout: 5000 });
    assert.equal(await other.page.evaluate((before) => before === document, sameDocument), true);
    await sameDocument.dispose();
    assert.ok(other.page.url() === `${base}/reset-password`, "Reset URL should contain no query or fragment");
    assert.equal(await resetForm.evaluate((form) => Boolean(form.elements.token.value)), true);
    await resetForm.getByLabel("New password", { exact: true }).fill(replacement);
    await resetForm.getByLabel("Confirm password", { exact: true }).fill(replacement);
    const buttons = [await fillReset(mobile, valid, replacement), resetForm.getByRole("button", { name: "Save new password" })];
    const winners = await Promise.all([submit(mobile, "/v1/auth/reset-password", buttons[0]), submit(other.page, "/v1/auth/reset-password", buttons[1])]);
    assert.deepEqual(winners.sort(), [303, 400]);
    assert.equal((await currentSession(owner)).status(), 401);
    assert.deepEqual(fixture("stats"), { exists: true, resets: 2, used: 2, pending: 0 });
    await submit(mobile, "/v1/auth/reset-password", await fillReset(mobile, valid, replacement), 400);

    await login(page, password, { status: 401 });
    await login(page, replacement, { next: "/app/account" });
    await page.waitForURL("**/app/account");
    await page.getByRole("button", { name: "Change password" }).click();
    const dialog = page.getByRole("dialog", { name: "Change password" });
    await dialog.waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await dialog.isVisible(), false);
    await page.getByRole("button", { name: "Change password" }).click();
    await dialog.getByLabel("Current password").fill(randomUUID());
    const finalPassword = randomUUID();
    await dialog.getByLabel("New password").fill(finalPassword);
    await submit(page, "/v1/auth/password", dialog.getByRole("button", { name: "Update password" }), 400);
    await page.getByRole("alert").getByText("Current password is incorrect").waitFor();
    const preChangeSession = await sessionToken(owner);
    await dialog.getByLabel("Current password").fill(replacement);
    await dialog.getByLabel("New password").fill(finalPassword);
    await submit(page, "/v1/auth/password", dialog.getByRole("button", { name: "Update password" }), 303);
    assert.equal((await currentSession(owner)).status(), 401);
    const old = await browser.newContext();
    for (const value of [preResetSession, preChangeSession]) {
      await old.addCookies([{ name: "d2c_owner", value, url: base }]);
      assert.equal((await currentSession(old)).status(), 401);
    }
    await old.close();
    await login(page, finalPassword, { next: "/app/account" });
    await page.waitForURL("**/app/account");
    await other.page.goto(`${base}/login?google=unavailable`);
    await other.page.getByRole("alert").getByText(/Google sign-in could not be completed/).waitFor();
    const google = other.page.getByRole("button", { name: "Continue with Google" });
    assert.equal(await google.isDisabled(), true);
    await other.page.getByText("Google sign-in is currently unavailable.").waitFor();
    assert.equal(await other.page.locator(".cf-turnstile").count(), 0);
    await mobile.goto(`${base}/login`);
    await assertNoOverflow(mobile);
    await mobile.screenshot({ path: resolve(evidence, "v3-login-mobile.png") });

    for (let i = 0; i < 2; i += 1) assert.equal(await recover(mobile, unknown), missing);
    await mobile.goto(`${base}/forgot-password`);
    await mobile.getByLabel("Email", { exact: true }).fill(unknown);
    await submit(mobile, "/v1/auth/forgot-password", mobile.getByRole("button", { name: "Send reset link" }), 429);
    await mobile.getByRole("alert").getByText("Please try again later").waitFor();

    // Exercise the real fixed-window source limit after all interactive logins.
    const limited = await open(browser);
    const limitedStatuses = [];
    for (let i = 0; i < 61; i += 1) {
      const response = await limited.context.request.post(`${base}/login`, { data: { email: "bad", password: "a" } });
      limitedStatuses.push(response.status());
      if (response.status() === 429) break;
    }
    assert.ok(limitedStatuses.includes(429), "login source limit must reject surplus traffic");
    assert.deepEqual(errors, []);
    assert.deepEqual(external, []);
  } finally {
    writeFileSync(resolve(evidence, "auth-network.json"), JSON.stringify({ statuses, errors }, null, 2));
    await browser.close();
  }
});
