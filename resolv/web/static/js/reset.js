// Catch a mismatch before sending, so both passwords stay typed. The server checks it too.
(function () {
  "use strict";
  var form = document.getElementById("reset");
  if (!form) return;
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
