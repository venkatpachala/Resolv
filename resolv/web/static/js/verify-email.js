(function () {
  "use strict";
  const code = document.getElementById("verification-code");
  if (code) {
    code.addEventListener("paste", (event) => {
      const pasted = event.clipboardData?.getData("text/plain").replace(/[\s-]/g, "");
      if (!pasted || !/^[0-9]{6}$/.test(pasted)) return;
      event.preventDefault();
      code.value = pasted;
    });
    window.addEventListener("pagehide", () => { code.value = ""; });
  }

  const resend = document.querySelector("button[data-resend-seconds]");
  const notice = document.getElementById("resend-notice");
  const seconds = Number(resend.dataset.resendSeconds);
  if (!(seconds > 0)) return;
  const readyAt = Date.now() + seconds * 1000;

  function updateCountdown() {
    const remaining = Math.max(0, Math.ceil((readyAt - Date.now()) / 1000));
    resend.disabled = remaining > 0;
    resend.textContent = remaining > 0 ? `Resend code (${remaining}s)` : "Resend code";
    if (remaining > 0) {
      window.setTimeout(updateCountdown, 500);
    } else {
      notice.textContent = "You can request another code now.";
    }
  }
  updateCountdown();
})();
