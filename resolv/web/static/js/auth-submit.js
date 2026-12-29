// Keep the native form's validation and CSRF proof while showing a pending request.
(function () {
  "use strict";
  document.querySelectorAll("form").forEach((form) => {
    const button = form.querySelector("button[data-busy]");
    if (!button) return;
    let originalLabel = null;
    form.addEventListener("submit", (event) => {
      if (event.defaultPrevented) return;
      if (button.disabled || originalLabel !== null) {
        event.preventDefault();
        return;
      }
      originalLabel = button.textContent;
      form.setAttribute("aria-busy", "true");
      button.disabled = true;
      button.textContent = button.dataset.busy;
    });
    window.addEventListener("pageshow", () => {
      if (originalLabel === null) return;
      form.removeAttribute("aria-busy");
      button.disabled = false;
      button.textContent = originalLabel;
      originalLabel = null;
    });
  });
})();
