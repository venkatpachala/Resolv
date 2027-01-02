import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { createServer } from "node:http";
import { test } from "node:test";
import { engine, fixtureAccess, launch } from "./fixture.mjs";

const base = process.env.E2E_BASE_URL || "http://127.0.0.1:18080";
const phone = { width: 375, height: 812 };
const desktop = { width: 1280, height: 900 };

async function merchant(context) {
  const email = randomUUID() + "@example.test";
  const password = randomUUID();
  const pending = await context.request.post(base + "/signup", { data: { email, password, brand: "Resilience fixture" } });
  const verified = await context.request.post(base + "/v1/auth/verify-email", {
    headers: { "X-CSRF-Token": (await pending.json()).csrf_token },
    data: { code: fixtureAccess("verification", email).code },
  });
  assert.equal(verified.status(), 200);
  return { email, password, tenant: (await verified.json()).tenant_id };
}

// Basic checks a screen-reader or keyboard user depends on. Returns what is wrong, not just that something is.
function problems(page) {
  return page.evaluate(() => {
    const found = [];
    const seen = (node) => node.getClientRects().length > 0 && getComputedStyle(node).visibility !== "hidden"
      && !node.closest("[aria-hidden=true],[inert]");
    const describe = (node) => node.outerHTML.slice(0, 100);
    const named = (node) => {
      const by = (node.getAttribute("aria-labelledby") || "").split(/\s+/)
        .map((id) => document.getElementById(id)?.textContent || "").join("");
      return [node.getAttribute("aria-label"), by, [...(node.labels || [])].map((label) => label.textContent).join(""),
        node.matches("input[type=submit],input[type=button]") ? node.value : node.textContent,
        node.getAttribute("title"), node.querySelector("img[alt]")?.alt].some((value) => value && value.trim());
    };
    if (!document.documentElement.lang) found.push("no page language");
    if (!document.title.trim()) found.push("no page title");
    if (![...document.querySelectorAll("h1")].some(seen)) found.push("no h1");
    for (const node of document.querySelectorAll("a[href],button,input:not([type=hidden]),select,textarea,summary")) {
      if (seen(node) && !named(node)) found.push("no accessible name: " + describe(node));
    }
    for (const image of document.querySelectorAll("img:not([alt])")) found.push("image without alt: " + describe(image));
    const ids = [...document.querySelectorAll("[id]")].map((node) => node.id).filter((id) => !id.startsWith("i-"));
    for (const id of new Set(ids.filter((id, index) => ids.indexOf(id) !== index))) found.push("duplicate id: " + id);
    if (document.documentElement.scrollWidth > innerWidth) found.push("scrolls sideways");
    return found;
  });
}

for (const [label, viewport] of [["desktop", desktop], ["mobile", phone]]) {
  test(`pages are labelled, fit the screen and take the keyboard (${engine}, ${label})`, { timeout: 180_000 }, async () => {
    const browser = await launch();
    const report = [];
    try {
      const context = await browser.newContext({ viewport, reducedMotion: "reduce" });
      const page = await context.newPage();
      const check = async (path) => {
        await page.goto(base + path, { waitUntil: "load" });
        for (const problem of await problems(page)) report.push(`${path}: ${problem}`);
      };
      for (const path of ["/", "/login", "/signup", "/forgot-password", "/privacy", "/terms", "/support", "/status"]) await check(path);

      // The first Tab lands on something the person can see.
      await page.goto(base + "/login");
      await page.locator("body").click({ position: { x: 1, y: 1 } });
      await page.keyboard.press(engine === "webkit" ? "Alt+Tab" : "Tab");
      const focus = await page.evaluate(() => {
        const node = document.activeElement;
        const box = node.getBoundingClientRect();
        const style = getComputedStyle(node);
        return { tag: node.tagName, visible: box.width > 0 && box.height > 0,
          marked: style.outlineStyle !== "none" || style.boxShadow !== "none" };
      });
      assert.ok(focus.tag !== "BODY" && focus.visible && focus.marked, "keyboard focus: " + JSON.stringify(focus));

      await merchant(context);
      for (const path of ["/app/inbox", "/app/knowledge", "/app/sandbox", "/app/install", "/app/brand", "/app/connections", "/app/account", "/app/approvals"]) await check(path);
      assert.deepEqual(report, []);
    } finally {
      await browser.close();
    }
  });
}

test(`a session whose cookies are gone goes back to sign-in (${engine})`, { timeout: 90_000 }, async () => {
  const browser = await launch();
  try {
    const context = await browser.newContext({ viewport: desktop });
    await merchant(context);
    const page = await context.newPage();
    await page.goto(base + "/app/connections");
    await context.clearCookies();
    await page.getByRole("button", { name: "Request order checks" }).click();
    await page.waitForURL("**/login**");
    await page.goto(base + "/app/install");
    assert.equal(new URL(page.url()).pathname, "/login");
  } finally {
    await browser.close();
  }
});

test(`a browser that refuses cookies is told why it cannot sign in (${engine})`, { timeout: 90_000 }, async () => {
  const browser = await launch();
  try {
    // Playwright has no cross-browser switch for blocking cookies; this is what the page sees when it is on.
    const context = await browser.newContext({ viewport: phone });
    await context.addInitScript(() => Object.defineProperty(Navigator.prototype, "cookieEnabled", { get: () => false }));
    const page = await context.newPage();
    for (const path of ["/login", "/signup"]) {
      await page.goto(base + path);
      await page.getByRole("alert").filter({ hasText: "blocking cookies" }).waitFor();
    }
  } finally {
    await browser.close();
  }
});

test(`a shop page is unharmed when the chat cannot be reached (${engine})`, { timeout: 90_000 }, async () => {
  const browser = await launch();
  const server = createServer((request, response) => {
    response.writeHead(200, { "Content-Type": "text/html" });
    response.end(`<!doctype html><title>Shop</title><h1>Pretend shop</h1><button onclick="this.textContent='Bought'">Buy</button>
      <script src="${base}/widget.js?tenant=anyone" async></script>`);
  });
  await new Promise((ready) => server.listen(0, ready));
  try {
    for (const blocked of ["**/widget.js*", "**/w/anyone*"]) {
      const context = await browser.newContext({ viewport: phone });
      const errors = [];
      await context.route(blocked, (route) => route.abort());
      const page = await context.newPage();
      page.on("pageerror", (error) => errors.push(error.message));
      await page.goto(`http://127.0.0.1:${server.address().port}/`);
      await page.getByRole("button", { name: "Buy" }).click();
      await page.getByRole("button", { name: "Bought" }).waitFor();
      const frame = page.locator("iframe[data-resolv-widget]");
      if (await frame.count()) assert.equal(await frame.evaluate((node) => node.style.visibility), "hidden");
      assert.deepEqual(errors, []);
      await context.close();
    }
  } finally {
    server.close();
    await browser.close();
  }
});
