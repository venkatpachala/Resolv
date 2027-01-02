import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, firefox, webkit } from "playwright";

const root = fileURLToPath(new URL("../../", import.meta.url));
const bundledPython = process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python";

export function fixtureAccess(action, email, details = {}) {
  const python = process.env.E2E_PYTHON || resolve(root, bundledPython);
  return JSON.parse(execFileSync(python, ["tests/browser_fixture_access.py", email, "--stdio"], {
    cwd: root, input: JSON.stringify({ action, ...details }), encoding: "utf8",
  }));
}

// Every suite runs on the engine named by E2E_BROWSER.
export const engine = process.env.E2E_BROWSER || "chromium";
export const launch = () => ({ chromium, firefox, webkit })[engine].launch();
