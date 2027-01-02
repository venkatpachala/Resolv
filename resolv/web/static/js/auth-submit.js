// Keep the native form's validation and CSRF proof while showing a pending request.
(function () {
  "use strict";
  // Without cookies a sign-in succeeds and drops the person straight back here, so say why.
  const first = document.querySelector("form");
  if (first && !navigator.cookieEnabled) {
    const notice = document.createElement("div");
    notice.className = "form-error";
    notice.setAttribute("role", "alert");
    notice.textContent = "Your browser is blocking cookies. Allow cookies for this site to sign in.";
    first.before(notice);
  }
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
