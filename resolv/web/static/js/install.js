/* Install page: pause or resume the chat, and copy a key that is shown once. */
(function () {
  "use strict";
  var problem = document.querySelector("[data-problem]");
  Array.prototype.forEach.call(document.querySelectorAll("[data-pause]"), function (button) {
    button.addEventListener("click", function () {
      button.disabled = true;
      problem.hidden = true;
      // The wanted state is sent, so a page left open can't flip a pause the wrong way.
      window.resolvApi("POST", "/v1/desk/pause", { paused: button.dataset.pause === "true", reason: "merchant_request" })
        .then(function () { window.location.reload(); })
        .catch(function (error) {
          var dialog = button.closest("dialog");
          if (dialog) dialog.close();
          button.disabled = false;
          problem.textContent = error.message;
          problem.hidden = false;
        });
    });
  });
  Array.prototype.forEach.call(document.querySelectorAll("[data-copy-from]"), function (button) {
    button.addEventListener("click", function () {
      var done = function (label) { button.textContent = label; };
      var node = document.getElementById(button.dataset.copyFrom);
      var select = function () { window.getSelection().selectAllChildren(node); done("Press Ctrl+C"); };
      if (!navigator.clipboard) return select();
      navigator.clipboard.writeText(node.textContent).then(function () { done("Copied"); }, select);
    });
  });
})();
