// A1 sign up: button off until the three fields are good, Show password, "Creating account…",
// and errors placed under their field without losing what was typed. Without this script the
// form still posts normally and the server renders the same errors.
(function () {
  "use strict";
  var form = document.getElementById("signup");
  if (!form) return;
  var brand = form.elements.brand, email = form.elements.email, password = form.elements.password;
  var submit = form.querySelector('button[type="submit"]');
  var show = form.querySelector(".show");
  var banner = document.getElementById("form-error");
  var label = submit.textContent, busy = false;
  form.noValidate = true;

  function ready() {
    return brand.value.trim() !== "" && email.value.trim() !== "" && email.checkValidity() && password.value.length >= 8;
  }
  function refresh() { submit.disabled = busy || !ready(); }

  function setError(input, message) {
    var field = input.closest(".field");
    var slot = field.querySelector(".field-msg");
    var rules = field.querySelector(".rules-list");
    field.classList.toggle("is-error", !!message);
    slot.hidden = !message;
    slot.textContent = "";
    if (rules) rules.hidden = !!message;
    if (!message) return;
    var text = document.createElement("span");
    text.textContent = message;
    if (message === "This email already has an account.") {
      var link = document.createElement("a");
      link.className = "btn-link";
      link.href = "/login";
      link.textContent = "Log in instead?";
      text.append(" ", link);
    }
    slot.appendChild(text);
  }

  [brand, email, password].forEach(function (input) {
    input.addEventListener("input", function () { setError(input, ""); refresh(); });
    input.addEventListener("change", refresh);
  });
  password.addEventListener("blur", function () {
    if (password.value && password.value.length < 8) setError(password, "Use at least 8 characters");
  });

  show.hidden = false;
  show.addEventListener("click", function () {
    var hidden = password.type === "password";
    password.type = hidden ? "text" : "password";
    show.textContent = hidden ? "Hide" : "Show";
  });

  function setBusy(on) {
    busy = on;
    submit.textContent = on ? submit.dataset.busy : label;
    refresh();
  }
  function fail(message) {
    banner.querySelector(".text").textContent = message;
    banner.hidden = false;
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (busy || !ready()) return;
    banner.hidden = true;
    var data = {};
    new FormData(form).forEach(function (value, key) { data[key] = value; });
    setBusy(true);
    fetch(form.action, {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json" },
      body: JSON.stringify(data),
      credentials: "same-origin"
    }).then(function (response) {
      return response.json().then(function (body) { return { ok: response.ok, body: body }; });
    }).then(function (result) {
      if (result.ok) { window.location.assign(result.body.next); return; }  // stays busy until the page changes
      var fields = result.body.fields;
      if (fields) Object.keys(fields).forEach(function (name) { setError(form.elements[name], fields[name]); });
      else fail(result.body.detail || "We couldn't create your account. Try again.");
      if (window.turnstile) window.turnstile.reset();  // each bot-check token works once
      setBusy(false);
    }).catch(function () {
      fail("We couldn't create your account. Try again.");
      if (window.turnstile) window.turnstile.reset();
      setBusy(false);
    });
  });

  // Coming back with the Back button restores the page from cache: don't leave it "Creating account…".
  window.addEventListener("pageshow", function () { setBusy(false); });
  refresh();
})();
