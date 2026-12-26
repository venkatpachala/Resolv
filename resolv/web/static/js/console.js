// Front page, logged-in owners: the Console button shows the Resolv tick drawing over and over
// for a moment, then opens the console.
(function () {
  "use strict";
  var links = document.querySelectorAll("[data-console]");  // header and phone menu
  if (!links.length) return;
  var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var style = document.createElement("style");
  style.textContent =
    ".opening{position:fixed;inset:0;z-index:999;display:grid;place-content:center;justify-items:center;gap:18px;background:radial-gradient(50% 50% at 50% 45%,#EAF9BF,transparent 75%),#fff;color:#0F0F0F}" +
    ".opening svg{width:112px;height:112px}" +
    ".opening b{font:500 22px/1.3 Lora,Georgia,serif}" +
    ".opening .bubble{fill:#DCF58F}" +
    ".opening .tick{fill:none;stroke:#0F0F0F;stroke-width:3;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:18;stroke-dashoffset:18;animation:opening-tick .75s ease-out infinite}" +
    "@keyframes opening-tick{0%{stroke-dashoffset:18;opacity:1}60%,85%{stroke-dashoffset:0;opacity:1}100%{stroke-dashoffset:0;opacity:0}}" +
    "@media (prefers-reduced-motion:reduce){.opening .tick{animation:none;stroke-dashoffset:0}}";
  document.head.appendChild(style);

  var timer, screen;
  links.forEach(function (link) { link.addEventListener("click", function (event) {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;  // new tab
    event.preventDefault();
    if (screen) return;
    screen = document.createElement("div");
    screen.className = "opening";
    screen.setAttribute("role", "status");
    screen.innerHTML =
      '<svg viewBox="0 0 32 32" aria-hidden="true">' +
      '<path class="bubble" d="M16 3C8.8 3 3 8.4 3 15c0 3.4 1.5 6.4 4 8.6V29.5l5.9-3.4c1 .2 2 .3 3.1.3 7.2 0 13-5.4 13-12S23.2 3 16 3Z"/>' +
      '<path class="tick" d="M11 15.4l3.6 3.6 7-7"/></svg><b>Opening your console</b>';
    document.body.appendChild(screen);
    timer = setTimeout(function () { window.location.assign(link.href); }, calm ? 600 : 1500);
  }); });
  // Coming back with the browser's Back button must not leave the loading screen up.
  window.addEventListener("pageshow", function () {
    clearTimeout(timer);
    if (screen) { screen.remove(); screen = null; }
  });
})();
