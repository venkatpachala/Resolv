// A small bar under a new password: it fills and changes shade as the password gets stronger, and
// ticks the 8-character rule once it passes. Advice only; the server enforces the 8 characters.
(function () {
  "use strict";
  var WORDS = ["", "Too short", "Weak", "Fair", "Strong"];
  var COMMON = /password|passw0rd|qwerty|letmein|welcome|123456|111111|abc123/i;

  function level(value) {
    if (!value) return 0;
    if (value.length < 8) return 1;
    if (COMMON.test(value) || /^(.)\1+$/.test(value)) return 2;
    var points = (value.length >= 12) + (value.length >= 16) + (/[a-z]/.test(value) && /[A-Z]/.test(value)) +
      /\d/.test(value) + /[^A-Za-z0-9]/.test(value);
    return points >= 3 ? 4 : points === 2 ? 3 : 2;
  }

  document.querySelectorAll("input[data-meter]").forEach(function (input) {
    var meter = document.createElement("div");
    meter.className = "meter";
    meter.innerHTML = '<span class="meter-track"><span class="meter-fill"></span></span>' +
      '<span class="meter-word" aria-live="polite"></span>';
    (input.closest(".pw") || input).insertAdjacentElement("afterend", meter);
    var rule = input.closest(".field").querySelector(".rules-list span");

    function update() {
      var now = level(input.value);
      meter.dataset.level = now;
      meter.querySelector(".meter-word").textContent = WORDS[now];
      if (rule) rule.classList.toggle("ok", input.value.length >= 8);
    }
    input.addEventListener("input", update);
    update();
  });
})();
