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
    var session = null, busy = false;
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
    on("[data-skip]", function (b) { run(b, "PUT", "/v1/desk/setup", { skip_installation: true }); });
    on("[data-live]", function (b) { run(b, "POST", "/v1/desk/activation", { enabled: true }); });
    on("[data-off]", function (b) { run(b, "POST", "/v1/desk/activation", { enabled: false }); });
  }
})();
