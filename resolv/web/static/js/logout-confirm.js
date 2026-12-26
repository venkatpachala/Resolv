// Ask before logging out. Works on any form that posts to /logout, and carries its own styles
// because the older console pages don't load the new stylesheets. Without it, logout still works.
(function () {
  "use strict";
  var style = document.createElement("style");
  style.textContent =
    ".logout-ask{margin:auto;border:0;border-radius:16px;padding:24px;width:min(400px,calc(100vw - 32px));box-shadow:0 20px 60px rgba(0,0,0,.22);color:#0F0F0F;background:#fff;font-family:Inter,system-ui,sans-serif}" +
    ".logout-ask::backdrop{background:rgba(15,15,15,.45)}" +
    ".logout-ask h3{margin:0 0 8px;font-size:20px;line-height:1.3}" +
    ".logout-ask p{margin:0 0 20px;font-size:14px;color:#55585E}" +
    ".logout-ask div{display:flex;justify-content:flex-end;gap:8px}" +
    ".logout-ask button{font:600 14px/1 inherit;font-family:inherit;padding:11px 18px;border-radius:999px;cursor:pointer;border:1px solid #D9DBDF;background:#fff;color:#0F0F0F}" +
    ".logout-ask button[data-yes]{background:#0F0F0F;border-color:#0F0F0F;color:#fff}";
  document.head.appendChild(style);

  var dialog = document.createElement("dialog");
  dialog.className = "logout-ask";
  dialog.setAttribute("aria-labelledby", "logout-ask-title");
  dialog.innerHTML = '<h3 id="logout-ask-title">Are you sure you want to log out?</h3>' +
    '<p>You’ll need to log in again to get back to your console.</p>' +
    '<div><button type="button" data-no autofocus>Cancel</button><button type="button" data-yes>Log out</button></div>';
  document.body.appendChild(dialog);

  var waiting = null;
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (form.getAttribute("action") !== "/logout") return;
    event.preventDefault();
    waiting = form;
    dialog.showModal();
  });
  dialog.querySelector("[data-no]").addEventListener("click", function () { dialog.close(); });
  dialog.querySelector("[data-yes]").addEventListener("click", function () {
    dialog.close();
    if (window.resolvClearDrafts) window.resolvClearDrafts();
    if (waiting) waiting.submit();  // submit() skips the listener above
  });
})();
