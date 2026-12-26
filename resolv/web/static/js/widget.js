/* The chat window inside the frame: reads the brand's public settings and handles open, minimise and close.
   Brand values are only ever set as text, never as HTML. */
(function () {
  var root = document.getElementById("dock");
  var tenant = document.body.getAttribute("data-tenant");
  var launcher = document.getElementById("launcher");
  var panel = document.getElementById("panel");
  var nudge = document.getElementById("nudge");
  var framed = window.parent !== window;
  var key = "resolv:" + tenant;
  var position = "bottom_right";

  function remember(name, value) {
    try { window.sessionStorage.setItem(key + ":" + name, value); } catch (e) { /* storage blocked */ }
  }
  function recall(name) {
    try { return window.sessionStorage.getItem(key + ":" + name); } catch (e) { return null; }
  }

  var name = "us";
  var moving = false;

  function tellHost() {
    if (!framed) return;
    // The shop's address is not known here, and nothing in this message is private.
    window.parent.postMessage({ source: "resolv-widget", open: !panel.hidden, nudge: !nudge.hidden,
                                position: position }, "*");
  }

  function label() {
    launcher.setAttribute("aria-label", (panel.hidden ? "Open chat with " : "Close chat with ") + name);
  }

  // The frame on the shop's page is resized by the shop's side, a moment after it is asked to.
  function whenSized(then) {
    if (!framed || window.innerHeight > 200) return then();
    var called = false;
    var once = function () {
      if (called) return;
      called = true;
      window.removeEventListener("resize", once);
      then();
    };
    window.addEventListener("resize", once);
    window.setTimeout(once, 250);
  }

  // Opening grows the window out of the button; closing and minimising pour it back in.
  function show(state, byUser) {
    var open = state === "open";
    var changes = open === panel.hidden;
    if (moving) return;
    if (state !== "new") nudge.hidden = true;
    remember("state", state);

    function settle() {
      moving = false;
      panel.hidden = !open;
      root.classList.toggle("is-open", open);
      launcher.setAttribute("aria-expanded", String(open));
      label();
      tellHost();
      if (byUser) (open ? panel : launcher).focus();
    }

    if (!byUser || !changes) return settle();
    moving = true;
    if (!open) return window.resolvGenie(panel, launcher, false, settle);

    panel.style.visibility = "hidden";
    panel.hidden = false;
    root.classList.add("is-open");
    launcher.classList.add("bounce");
    tellHost();
    whenSized(function () {
      window.resolvGenie(panel, launcher, true, function () {
        panel.style.visibility = "";
        settle();
      });
    });
  }

  function each(selector, fn) {
    Array.prototype.forEach.call(document.querySelectorAll(selector), fn);
  }
  function text(selector, value) {
    each(selector, function (node) { node.textContent = value; });
  }

  // Black or white, whichever reads better on the brand's colour.
  function readableOn(hex) {
    var n = parseInt(hex.slice(1), 16);
    var channel = function (v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    var light = 0.2126 * channel(n >> 16) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
    return light > 0.179 ? "#0F0F0F" : "#FFFFFF";
  }

  // "Asia/Kolkata" reads as "IST"; a zone the browser doesn't know is left out.
  function shortZone(zone) {
    if (!zone || zone === "UTC") return "";
    try {
      var parts = new Intl.DateTimeFormat("en-IN", { timeZone: zone, timeZoneName: "short" }).formatToParts(new Date());
      return parts.filter(function (part) { return part.type === "timeZoneName"; })[0].value;
    } catch (e) { return ""; }
  }

  function fill(brand) {
    position = brand.position;
    root.classList.toggle("is-left", position === "bottom_left");
    document.documentElement.style.setProperty("--brand", brand.accent_colour);
    // On the default black the design's lime mark is used; on a brand's own colour, black or white.
    var plain = brand.accent_colour.toUpperCase() === "#0F0F0F";
    document.documentElement.style.setProperty("--on-brand", plain ? "#DCF58F" : readableOn(brand.accent_colour));
    text("[data-name]", brand.display_name);
    text("[data-greeting]", brand.greeting);
    name = brand.display_name;
    label();
    panel.setAttribute("aria-label", "Chat with " + brand.display_name);
    if (brand.logo_url) {
      each("[data-logo]", function (box) {
        var image = document.createElement("img");
        image.alt = "";
        image.src = brand.logo_url;
        box.classList.add("has-logo");
        box.replaceChildren(image);
      });
    }

    var active = brand.state === "active";
    text("[data-status]", active ? "Answers from our policies" : "Offline");
    document.getElementById("head").classList.toggle("is-person", !active);
    each("[data-when-active]", function (node) { node.hidden = !active; });
    each("[data-when-offline]", function (node) { node.hidden = active; });

    var zone = shortZone(brand.timezone);
    var hours = brand.support_hours ? brand.support_hours + (zone ? " " + zone : "") : "";
    each("[data-hours-row]", function (node) { node.hidden = !hours; });
    text("[data-hours]", hours);
    var email = brand.support_email;
    each("[data-email-row]", function (node) { node.hidden = !email; });
    text("[data-email]", email);
    each("a[data-mailto]", function (link) { link.href = "mailto:" + email; });
  }

  launcher.addEventListener("click", function () { show(panel.hidden ? "open" : "closed", true); });
  launcher.addEventListener("animationend", function () { launcher.classList.remove("bounce"); });
  nudge.addEventListener("click", function () { show("open", true); });
  document.getElementById("minimise").addEventListener("click", function () { show("minimised", true); });
  document.getElementById("close").addEventListener("click", function () { show("closed", true); });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !panel.hidden) show("closed", true);
  });
  window.addEventListener("message", function (event) {
    var data = event.data || {};
    if (event.source === window.parent && data.source === "resolv-host") {
      document.body.classList.toggle("is-phone", !!data.phone);
    }
  });

  fetch("/w/" + encodeURIComponent(tenant) + "/config", { credentials: "omit" })
    .then(function (response) {
      if (!response.ok) throw new Error("unavailable");
      return response.json();
    })
    .then(function (brand) {
      fill(brand);
      root.hidden = false;
      var was = recall("state");
      nudge.hidden = !!was && was !== "new";
      // Opened directly, with no shop around it, the window starts open.
      show(was === "open" || (!framed && !was) ? "open" : was || "new", false);
    })
    .catch(function () { /* no settings, no button: nothing broken appears on the shop's page */ });
})();
