// Catch a mismatch before sending, so both passwords stay typed. The server checks it too.
(function () {
  "use strict";
  var form = document.getElementById("reset");
  if (!form) return;
  // Venkat's app puts the token in the link's #fragment; the old app fills it in on the server.
  if (form.elements._csrf) readsLink();

  function readsLink() {
    var tokenInput = form.elements.token;
    var submit = form.querySelector('button[type="submit"]');
    var linkError = document.getElementById("reset-link-error");

    function setToken(token) {
      tokenInput.value = token;
      form.hidden = !token;
      submit.disabled = !token;
      linkError.hidden = Boolean(token);
    }

    function readLink() {
      var fragment = window.location.hash;
      var token = new URLSearchParams(fragment.slice(1)).get("token");
      if (fragment) window.history.replaceState(null, "", window.location.pathname);
      setToken(token && /^[A-Za-z0-9_-]{32,128}$/.test(token) ? token : "");
    }

    readLink();
    // Pasting an email link into an open reset tab can change only the fragment.
    window.addEventListener("hashchange", function () { if (window.location.hash) readLink(); });
    // A page restored from history must not keep the token.
    window.addEventListener("pagehide", function () { tokenInput.value = ""; });
    window.addEventListener("pageshow", function (event) { if (event.persisted) setToken(""); });
  }

  var password = form.elements.password, confirm = form.elements.confirm;
  var field = confirm.closest(".field"), message = field.querySelector(".field-msg");

  function mismatch(on) {
    field.classList.toggle("is-error", on);
    message.hidden = !on;
    message.textContent = on ? "Passwords don't match" : "";
  }
  [password, confirm].forEach(function (input) {
    input.addEventListener("input", function () { mismatch(false); });
  });
  form.addEventListener("submit", function (event) {
    if (password.value === confirm.value) return;
    event.preventDefault();
    mismatch(true);
    confirm.focus();
  });
})();
