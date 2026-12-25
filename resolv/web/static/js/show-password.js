// The Show / Hide button inside a password box. Hidden without JavaScript, since it couldn't work.
(function () {
  "use strict";
  document.querySelectorAll(".pw").forEach(function (box) {
    var input = box.querySelector("input"), button = box.querySelector(".show");
    if (!input || !button) return;
    button.hidden = false;
    button.addEventListener("click", function () {
      var hidden = input.type === "password";
      input.type = hidden ? "text" : "password";
      button.textContent = hidden ? "Hide" : "Show";
    });
  });
})();
