// While an account is locked, the Log in button counts down and unlocks itself. The server
// enforces the lock; this only shows it. Typing a different email frees the button.
(function () {
  "use strict";
  var button = document.querySelector("button[data-lock-seconds]");
  if (!button) return;
  var label = "Log in";
  var until = Date.now() + Number(button.dataset.lockSeconds) * 1000;
  var message = document.querySelector(".form-error");
  var timer;

  function unlock() {
    clearInterval(timer);
    button.disabled = false;
    button.textContent = label;
    if (message) message.hidden = true;
  }
  function tick() {
    var left = Math.ceil((until - Date.now()) / 1000);
    if (left <= 0) return unlock();
    button.disabled = true;
    button.textContent = label + " · " + Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0");
  }
  tick();
  timer = setInterval(tick, 500);
  document.getElementById("email").addEventListener("input", unlock);
})();
