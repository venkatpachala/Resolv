// Catch a mismatch before sending, so both passwords stay typed. The server checks it too.
(function () {
  "use strict";
  var form = document.getElementById("reset");
  if (!form) return;
  var password = form.elements.password, confirm = form.elements.confirm;
  if (form.elements._csrf && !readLinkToken()) return;

  function readLinkToken() {
    var token = new URLSearchParams(window.location.hash.slice(1)).get("token");
    if (window.location.hash) window.history.replaceState(null, "", window.location.pathname);
    var lost = document.getElementById("reset-link-error");
    if (!token || !/^[A-Za-z0-9_-]{32,128}$/.test(token)) { form.hidden = true; lost.hidden = false; return false; }
    form.elements.token.value = token;
    form.querySelector('button[type="submit"]').disabled = false;
    // Never leave the reset token in a restored page after submission.
    window.addEventListener("pagehide", function () { form.elements.token.value = ""; });
    window.addEventListener("pageshow", function (event) {
      if (event.persisted) { form.hidden = true; lost.hidden = false; }
    });
    return true;
  }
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
