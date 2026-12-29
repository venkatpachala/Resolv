// Keep what an owner is typing in the console, so a security log-out doesn't lose it. Text is held
// in this tab only (sessionStorage), never passwords, and put back only after that log-out screen.
(function () {
  "use strict";
  // Knowledge drafts live in tenant-scoped SQL; never carry policy text across identities.
  if (location.pathname.startsWith("/app/knowledge") || location.pathname.startsWith("/app/setup/policies")) return;
  var PREFIX = "resolv-draft:", FLAG = "resolv-restore-drafts";
  var store;
  try { store = window.sessionStorage; } catch (e) { return; }

  window.resolvClearDrafts = function () {
    Object.keys(store).forEach(function (key) { if (key.indexOf(PREFIX) === 0) store.removeItem(key); });
    store.removeItem(FLAG);
  };
  if (document.querySelector("[data-restore-drafts]")) { store.setItem(FLAG, "1"); return; }
  if (!document.querySelector('form[action="/logout"]')) return;  // only inside the console

  function fields() {
    return Array.prototype.filter.call(document.querySelectorAll("textarea, input"), function (el) {
      return el.name && !(el.form && el.form.hasAttribute("data-brand-form")) && (el.tagName === "TEXTAREA" || /^(text|email|search|url|tel)$/.test(el.type));
    });
  }
  function keyFor(el) {
    var action = el.form ? el.form.getAttribute("action") || "" : "";
    return PREFIX + location.pathname + "|" + action + "|" + el.name;
  }
  if (store.getItem(FLAG)) {
    fields().forEach(function (el) {
      var saved = store.getItem(keyFor(el));
      if (saved === null || saved === el.value) return;
      el.value = saved;
      el.dispatchEvent(new Event("input", { bubbles: true }));
    });
    store.removeItem(FLAG);
  }
  document.addEventListener("input", function (event) {
    var el = event.target;
    if (fields().indexOf(el) !== -1) store.setItem(keyFor(el), el.value);
  });
})();
