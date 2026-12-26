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
  var active = false;
  var session = window.resolvSession(tenant);
  var teamState = null;  // null: the assistant; "waiting" or "joined": the team
  var supportEmail = "";
  var chat = window.resolvChat(tenant, {
    expired: function () { showProblem("expired"); },
    unavailable: function () {
      settings().then(fill, function () {}).then(function () {
        if (active) return showProblem("unavailable");
        problemBox.hidden = true;
        panel.classList.remove("has-problem");
        restart.hidden = true;
      });
    },
    email: function () { return supportEmail; },
    team: function (state) { teamState = state; showStatus(); }
  });
  function showStatus() {
    text("[data-status]", !active ? "Offline"
      : teamState === "joined" ? "With the team"
      : teamState === "waiting" ? "Waiting for the team" : "Answers from our policies");
    document.getElementById("head").classList.toggle("is-person", !active || !!teamState);
  }
  var problemBox = document.getElementById("problem");
  var problemAction = document.getElementById("problem-action");
  var restart = document.getElementById("restart");
  var confirmBox = document.getElementById("confirm");

  // What the shopper is told when there is no session, and what the button does about it.
  var PROBLEMS = {
    expired: ["Your chat timed out", "Chats close after 12 hours. Start a new one to carry on.", "Start new chat", "start"],
    unavailable: ["Chat isn't available right now", "Please try again later.", "Try again", "ensure"],
    busy: ["Too many new chats from here", "Wait a few minutes, then try again.", "Try again", "ensure"],
    blocked: ["Your browser is blocking the chat", "Allow cookies for this chat, then try again.", "Try again", "start"],
    network: ["We couldn't connect", "Check your internet connection and try again.", "Try again", "ensure"],
    server: ["We couldn't connect", "Something went wrong on our side. Try again.", "Try again", "ensure"]
  };
  var fix = "ensure";

  function showProblem(kind) {
    var message = PROBLEMS[kind] || PROBLEMS.server;
    text("#problem-title", message[0]);
    text("#problem-text", message[1]);
    problemAction.textContent = message[2];
    fix = message[3];
    problemBox.hidden = false;
    panel.classList.add("has-problem");
    restart.hidden = true;
  }

  function connect(how, keepDraft) {
    problemAction.disabled = true;
    session[how || "ensure"]().then(function () {
      problemAction.disabled = false;
      problemBox.hidden = true;
      panel.classList.remove("has-problem");
      restart.hidden = false;
      if (how === "start") chat.reset(keepDraft);
      chat.load();
    }, function (error) {
      problemAction.disabled = false;
      showProblem(error.kind);
    });
  }

  function askToRestart(asking) {
    confirmBox.hidden = !asking;
    if (asking) document.getElementById("confirm-no").focus();
  }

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
    if (!open) confirmBox.hidden = true;

    function settle() {
      moving = false;
      panel.hidden = !open;
      root.classList.toggle("is-open", open);
      launcher.setAttribute("aria-expanded", String(open));
      label();
      tellHost();
      if (byUser) (open ? panel : launcher).focus();
      if (!open) return;
      // The shop may have paused since the page loaded, so a shopper opening the chat asks again.
      if (byUser) refresh();
      else if (active) connect();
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

  function settings() {
    return fetch("/w/" + encodeURIComponent(tenant) + "/config", { credentials: "omit" }).then(function (response) {
      if (!response.ok) throw new Error("unavailable");
      return response.json();
    });
  }
  function refresh() {
    settings().then(fill, function () { /* keep what we already have */ }).then(function () {
      if (active) return connect();  // only a shopper who opens the chat gets a session
      problemBox.hidden = true;
      panel.classList.remove("has-problem");
      restart.hidden = true;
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

    active = brand.state === "active";
    showStatus();
    each("[data-when-active]", function (node) { node.hidden = !active; });
    each("[data-when-offline]", function (node) { node.hidden = active; });

    var zone = shortZone(brand.timezone);
    var hours = brand.support_hours ? brand.support_hours + (zone ? " " + zone : "") : "";
    each("[data-hours-row]", function (node) { node.hidden = !hours; });
    text("[data-hours]", hours);
    var email = supportEmail = brand.support_email;
    each("[data-email-row]", function (node) { node.hidden = !email; });
    text("[data-email]", email);
    each("a[data-mailto]", function (link) { link.href = "mailto:" + email; });
  }

  launcher.addEventListener("click", function () { show(panel.hidden ? "open" : "closed", true); });
  launcher.addEventListener("animationend", function () { launcher.classList.remove("bounce"); });
  nudge.addEventListener("click", function () { show("open", true); });
  document.getElementById("minimise").addEventListener("click", function () { show("minimised", true); });
  document.getElementById("close").addEventListener("click", function () { show("closed", true); });
  problemAction.addEventListener("click", function () { connect(fix, true); panel.focus(); });
  restart.addEventListener("click", function () { askToRestart(true); });
  document.getElementById("confirm-no").addEventListener("click", function () {
    askToRestart(false);
    restart.focus();
  });
  document.getElementById("confirm-yes").addEventListener("click", function () {
    askToRestart(false);
    connect("start");
    panel.focus();
  });
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape" || panel.hidden) return;
    if (confirmBox.hidden) return show("closed", true);
    askToRestart(false);
    restart.focus();
  });
  window.addEventListener("message", function (event) {
    var data = event.data || {};
    if (event.source === window.parent && data.source === "resolv-host") {
      document.body.classList.toggle("is-phone", !!data.phone);
    }
  });

  settings()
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
