/** Offline configuration/fallback checks. Never calls an OAuth service. */
import { readFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";
import vm from "node:vm";
import assert from "node:assert/strict";

const verification = readFileSync(new URL("../src/lib/auth/verify.server.ts", import.meta.url), "utf8");
const verificationJS = stripTypeScriptTypes(verification)
  .replace(/^import .*;\n/gm, "")
  .replace(/^export \{ authConfigured \};/m, "")
  .replace(/\bexport /g, "");

async function checkFallback(env, gate, allowDevelopmentUser) {
  const context = {
    process: { env }, authConfigured: false, gateIdentityEnabled: () => gate,
    auth: { api: { getSession: async () => null } },
    getRequest: () => ({ headers: new Headers() }), Headers,
    console: { error() {} },
  };
  vm.runInNewContext(verificationJS + "\nglobalThis.run = requireUserId;", context);
  if (allowDevelopmentUser) assert.equal(await context.run(), "dev-user");
  else await assert.rejects(context.run());
}

await checkFallback({ VITE_AUTH_ENABLED: "true" }, false, false);
await checkFallback({ VITE_AUTH_ENABLED: "false" }, false, true);
await checkFallback({ VITE_AUTH_ENABLED: "false", DATABASE_URL: "synthetic-db" }, false, false);
await checkFallback({ VITE_AUTH_ENABLED: "true" }, true, false);

const server = readFileSync(new URL("../src/lib/auth/server.ts", import.meta.url), "utf8");
const block = server.slice(server.indexOf("const env ="), server.indexOf("// This app's own"));
const configJS = stripTypeScriptTypes(block).replace(/\bexport /g, "") + "\nglobalThis.configured = authConfigured;";
for (const env of [{ GROK_AUTH_CLIENT_ID: "synthetic-id" }, { GROK_AUTH_CLIENT_SECRET: "synthetic-offline-marker" }]) {
  assert.throws(() => vm.runInNewContext(configJS, { process: { env }, GROK_ISSUER_DEFAULT: "https://issuer.invalid" }));
}
for (const [env, expected] of [
  [{}, false],
  [{ GROK_AUTH_CLIENT_ID: "synthetic-id", GROK_AUTH_CLIENT_SECRET: "synthetic-offline-marker" }, true],
]) {
  const context = { process: { env }, GROK_ISSUER_DEFAULT: "https://issuer.invalid" };
  vm.runInNewContext(configJS, context);
  assert.equal(context.configured, expected);
}
console.log("OAuth remediation: 8 offline configuration/fallback checks PASS; no live requests");
