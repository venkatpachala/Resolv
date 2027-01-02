/* The Test and Install steps of setup. Every state shown comes from the server's answer. */
(function () {
  "use strict";
  var api = window.resolvApi;
  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function say(box, text) {
    box.textContent = text;
    box.hidden = !text;
  }

  var test = document.querySelector("[data-test-step]");
  if (test) {
    var log = test.querySelector("[data-test-log]");
    var form = test.querySelector("[data-test-form]");
    var input = form.querySelector("textarea");
    var send = form.querySelector("button");
    var problem = document.querySelector("[data-problem]");
    var accept = document.querySelector("[data-accept]");
    var session = null, busy = false, shown = {};  // evidence already put under an answer
    // The text the answer was built from, read back from the test session. It never delays the answer.
    var passages = function (id, bubble) {
      return api("GET", "/v1/desk/test/sessions/" + encodeURIComponent(id) + "/evidence").then(function (data) {
        var chunks = [], cited = false, seen = {};
        (data.items || []).forEach(function (item) {
          if (shown[item.interaction_id]) return;
          shown[item.interaction_id] = true;
          cited = true;
          (item.chunks || []).forEach(function (chunk) {
            if (!seen[chunk.excerpt]) chunks.push(chunk);
            seen[chunk.excerpt] = true;
          });
        });
        if (!chunks.length) {
          if (cited) bubble.appendChild(element("small", "field-msg", "The passage behind this answer isn't available."));
          return;
        }
        var box = element("details", "sources");
        box.appendChild(element("summary", "", "Retrieved text (" + chunks.length + ")"));
        chunks.forEach(function (chunk) {
          var where = [chunk.clause && chunk.clause.indexOf("_snap_") < 0 && "Clause " + chunk.clause,
                       chunk.page && "Page " + chunk.page].filter(Boolean).join(" · ");
          box.appendChild(element("p", "field-msg", (where ? where + ". " : "") + chunk.excerpt));
        });
        bubble.appendChild(box);
      }).catch(function () {
        bubble.appendChild(element("small", "field-msg", "Couldn't load the retrieved text."));
      });
    };
    var message = function (from, text) {
      var row = element("div", "msg from-" + from);
      row.appendChild(element("div", "bubble", text));
      log.appendChild(row);
      log.scrollTop = log.scrollHeight;
      return row;
    };
    var start = function () {
      return session ? Promise.resolve(session)
        : api("POST", "/v1/desk/test/sessions").then(function (data) { session = data.session_id; return session; });
    };
    var ask = function (text) {
      text = text.trim();
      if (busy || !text) return;
      busy = true;
      send.disabled = true;
      say(problem, "");
      var asked = message("shopper", text), waiting = message("bot", "…");
      start().then(function (id) {
        return api("POST", "/v1/desk/test/sessions/" + encodeURIComponent(id) + "/messages", { message: text });
      }).then(function (data) {
        var bubble = waiting.firstChild;
        bubble.textContent = data.response.replace(/\n\nSources: [^\n]*$/, "");
        // Show policy names, not internal chunk ids or an empty page number.
        var sources = (data.citations || []).map(function (c) {
          return String(c || "").replace(/, Clause [^,\s]*_snap_[^,\s]*/, "").replace(/, Page\s*(?=,|$)/, "");
        }).filter(function (c, i, all) { return c && c !== "N/A" && all.indexOf(c) === i; });
        bubble.appendChild(element("small", "field-msg", sources.length ? "From: " + sources.join(", ") : "No policy was used for this answer."));
        input.value = "";
        if (accept) accept.disabled = false;
        passages(session, bubble);
      }).catch(function (error) {
        asked.remove();
        waiting.remove();
        input.value = text;
        if (error.status === 404) session = null;
        say(problem, error.message);
      }).then(function () {
        busy = false;
        send.disabled = false;
      });
    };
    form.addEventListener("submit", function (event) { event.preventDefault(); ask(input.value); });
    input.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
      event.preventDefault();
      ask(input.value);
    });
    Array.prototype.forEach.call(test.querySelectorAll("[data-ask]"), function (chip) {
      chip.addEventListener("click", function () { ask(chip.getAttribute("data-ask")); });
    });
    // Speech is only another way to type the question. It goes through the same test conversation.
    var voice = test.querySelector("[data-test-voice]");
    var Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (voice && Recognition) {
      voice.hidden = false;
      voice.addEventListener("click", function () {
        var listening = new Recognition();
        voice.disabled = true;
        say(problem, "");
        listening.onresult = function (event) { ask(event.results[0][0].transcript); };
        listening.onerror = function () { say(problem, "Speech recognition failed. Type your question instead."); };
        listening.onend = function () { voice.disabled = false; };
        listening.start();
      });
    }
    // A new conversation ends the old test session on the server. The screen only clears once it has.
    var fresh = document.querySelector("[data-test-new]");
    var clear = function () {
      Array.prototype.forEach.call(log.querySelectorAll(".msg"), function (row) { row.remove(); });
    };
    fresh.addEventListener("click", function () {
      if (busy) return;
      say(problem, "");
      if (!session) return clear();
      busy = fresh.disabled = send.disabled = true;
      api("POST", "/v1/desk/test/sessions/" + encodeURIComponent(session) + "/reset").then(function (data) {
        session = data.session_id;
        clear();
      }).catch(function (error) {
        if (error.status === 404) {
          session = null;
          return clear();
        }
        say(problem, error.message);
      }).then(function () {
        busy = fresh.disabled = send.disabled = false;
      });
    });
    if (accept) accept.addEventListener("click", function () {
      accept.disabled = true;
      say(problem, "");
      api("PUT", "/v1/desk/setup", { accept_test: true }).then(function () {
        window.location.assign("/app/setup/install");
      }).catch(function (error) {
        accept.disabled = false;
        say(problem, error.message);
      });
    });
  }

  var install = document.querySelector("[data-install-step]");
  if (install) {
    var warning = document.querySelector("[data-problem]");
    var run = function (button, method, url, body) {
      button.disabled = true;
      say(warning, "");
      api(method, url, body).then(function () {
        window.location.reload();
      }).catch(function (error) {
        button.disabled = false;
        say(warning, error.message);
      });
    };
    var on = function (selector, fn) {
      var button = document.querySelector(selector);
      if (button) button.addEventListener("click", function () { fn(button); });
    };
    // The same public settings the shopper's chat reads. A failure just leaves the preview out.
    var preview = document.querySelector("[data-preview]");
    if (preview) {
      window.fetch("/w/" + encodeURIComponent(preview.getAttribute("data-preview")) + "/config", { cache: "no-store" })
        .then(function (response) { return response.ok ? response.json() : null; })
        .then(function (brand) {
          if (!brand) return;
          var set = function (name, value) { preview.querySelector("[data-preview-" + name + "]").textContent = value; };
          set("name", brand.display_name);
          set("mark", brand.display_name.charAt(0).toUpperCase());
          set("greeting", brand.greeting);
          set("side", "The chat button sits at the bottom " + (brand.position === "bottom_left" ? "left" : "right") + " of your pages.");
          // The brand colour, with black or white on top, whichever reads better.
          var n = parseInt(brand.accent_colour.slice(1), 16);
          var channel = function (v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
          var light = 0.2126 * channel(n >> 16) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
          var mark = preview.querySelector("[data-preview-mark]");
          mark.style.background = brand.accent_colour;
          mark.style.color = light > 0.179 ? "#0F0F0F" : "#FFFFFF";
          preview.hidden = false;
        }).catch(function () { preview.hidden = true; });
    }
    on("[data-skip]", function (b) { run(b, "PUT", "/v1/desk/setup", { skip_installation: true }); });
    on("[data-live]", function (b) { run(b, "POST", "/v1/desk/activation", { enabled: true }); });
    on("[data-off]", function (b) { run(b, "POST", "/v1/desk/activation", { enabled: false }); });
  }
})();
