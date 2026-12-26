// Keep the V3 submit feedback while the native form carries the canonical CSRF proof.
(function () {
  "use strict";
  var form = document.getElementById("signup");
  if (!form) return;
  var submit = form.querySelector('button[type="submit"]');
  var label = submit.textContent;
  var busy = false;
  form.addEventListener("submit", function (event) {
    if (busy) { event.preventDefault(); return; }
    busy = true;
    submit.disabled = true;
    submit.textContent = submit.dataset.busy;
  });
  window.addEventListener("pageshow", function () {
    busy = false;
    submit.disabled = false;
    submit.textContent = label;
  });
})();
