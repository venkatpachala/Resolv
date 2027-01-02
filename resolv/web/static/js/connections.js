/* Connections: ask for order checks. The server keeps one request per brand, so asking twice is safe. */
(function () {
  "use strict";
  var button = document.querySelector("[data-request-checks]");
  if (!button) return;
  var problem = document.querySelector("[data-order-checks] [data-problem]");
  button.addEventListener("click", function () {
    button.disabled = true;
    problem.hidden = true;
    window.resolvApi("POST", "/v1/desk/order-check-requests")
      .then(function () { window.location.reload(); })
      .catch(function (error) {
        button.disabled = false;
        problem.textContent = error.message;
        problem.hidden = false;
      });
  });
})();
