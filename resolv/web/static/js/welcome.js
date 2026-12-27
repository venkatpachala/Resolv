// The success tick after signing in or up. The server leaves a one-off "resolv_welcome" cookie;
// the first page that loads this shows the tick over itself, then fades to reveal the page.
// Carries its own styles so the older console pages can use it.
(function () {
  "use strict";
  var found = document.cookie.match(/(?:^|;\s*)resolv_welcome=(signin|signup)/);
  if (!found) return;
  document.cookie = "resolv_welcome=; Max-Age=0; Path=/; SameSite=Lax";

  var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var title = found[1] === "signup" ? "Account created" : "Sign-in complete";

  var style = document.createElement("style");
  style.textContent =
    ".welcome{position:fixed;inset:0;z-index:999;display:grid;place-content:center;justify-items:center;gap:18px;background:radial-gradient(50% 50% at 50% 45%,#EAF9BF,transparent 75%),#fff;color:#0F0F0F;transition:opacity .25s ease;cursor:pointer}" +
    ".welcome.is-leaving{opacity:0}" +
    ".welcome svg{width:112px;height:112px}" +
    ".welcome b{font:500 24px/1.3 Lora,Georgia,serif}" +
    ".welcome .bubble{fill:#DCF58F;transform-origin:center;animation:welcome-pop .45s cubic-bezier(.2,1.4,.4,1) both}" +
    ".welcome .tick{fill:none;stroke:#0F0F0F;stroke-width:3;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:18;stroke-dashoffset:18;animation:welcome-draw .4s .35s ease-out forwards}" +
    ".welcome b{animation:welcome-rise .35s .55s ease-out both}" +
    "@keyframes welcome-pop{from{transform:scale(.3);opacity:0}to{transform:scale(1);opacity:1}}" +
    "@keyframes welcome-draw{to{stroke-dashoffset:0}}" +
    "@keyframes welcome-rise{from{transform:translateY(8px);opacity:0}to{transform:none;opacity:1}}" +
    "@media (prefers-reduced-motion:reduce){.welcome,.welcome *{animation:none!important;transition:none}.welcome .tick{stroke-dashoffset:0}}";
  document.head.appendChild(style);

  var screen = document.createElement("div");
  screen.className = "welcome";
  screen.setAttribute("role", "status");
  screen.innerHTML =
    '<svg viewBox="0 0 32 32" aria-hidden="true">' +
    '<path class="bubble" d="M16 3C8.8 3 3 8.4 3 15c0 3.4 1.5 6.4 4 8.6V29.5l5.9-3.4c1 .2 2 .3 3.1.3 7.2 0 13-5.4 13-12S23.2 3 16 3Z"/>' +
    '<path class="tick" d="M11 15.4l3.6 3.6 7-7"/></svg><b>' + title + "</b>";
  document.body.appendChild(screen);

  // Two soft notes. Browsers only allow sound after a click on this site, so it may stay silent.
  try {
    var Audio = window.AudioContext || window.webkitAudioContext;
    var audio = new Audio();
    var play = function () {
      [[659.25, 0.3], [987.77, 0.42]].forEach(function (note) {
        var osc = audio.createOscillator(), gain = audio.createGain(), at = audio.currentTime + note[1];
        osc.type = "sine";
        osc.frequency.value = note[0];
        gain.gain.setValueAtTime(0.0001, at);
        gain.gain.exponentialRampToValueAtTime(0.12, at + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.35);
        osc.connect(gain).connect(audio.destination);
        osc.start(at);
        osc.stop(at + 0.4);
      });
    };
    if (audio.state === "running") play();
    else audio.resume().then(function () { if (document.body.contains(screen)) play(); }, function () {});
  } catch (e) { /* no sound available */ }

  function leave() {
    screen.classList.add("is-leaving");
    setTimeout(function () { screen.remove(); }, calm ? 0 : 260);
  }
  screen.addEventListener("click", leave);
  setTimeout(leave, calm ? 900 : 1400);
})();
