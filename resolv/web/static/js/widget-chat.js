/* The message box and the conversation. Messages from anyone are only ever set as text.

   Retrying follows the server's receipts: every message carries a key, and sending the same text with
   the same key returns the first answer instead of doing the work twice. So a retry keeps its key. */
window.resolvChat = function (tenant, host) {
  var LIMIT = 1000, WAITS = 5;
  var panel = document.getElementById("panel");
  var talk = document.getElementById("talk");
  var log = document.getElementById("log");
  var box = document.getElementById("question");
  var send = document.getElementById("send");
  var count = document.getElementById("count");
  var caseKey = "resolv:" + tenant + ":case";
  var draftKey = "resolv:" + tenant + ":draft";
  var pendingKey = "resolv:" + tenant + ":pending";
  var ready = false;    // there is a session and any earlier messages are on screen
  var busy = false;     // a message is on its way
  var failed = null;    // {text, key} of a message the server has not confirmed
  var turn = 0;         // moves on when the conversation is replaced, so late replies are dropped

  function read(store, name) {
    try { return window[store].getItem(name); } catch (e) { return null; }
  }
  function write(store, name, value) {
    try {
      if (value === null) window[store].removeItem(name);
      else window[store].setItem(name, value);
    } catch (e) { /* storage blocked */ }
  }

  function newKey() {
    if (window.crypto.randomUUID) return window.crypto.randomUUID();
    return Array.prototype.map.call(window.crypto.getRandomValues(new Uint8Array(16)), function (b) {
      return b.toString(16).padStart(2, "0");
    }).join("");
  }

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function add(node) {
    log.appendChild(node);
    panel.classList.add("has-messages");
    return node;
  }
  function message(role, text) {
    var shopper = role === "user";
    var row = element("div", "msg " + (shopper ? "from-shopper" : role === "assistant" ? "from-bot" : "from-person"));
    if (!shopper) {
      var face = panel.querySelector(".w-head .avatar").cloneNode(true);
      face.classList.add("sm");
      face.setAttribute("aria-hidden", "true");
      row.appendChild(face);
    }
    row.appendChild(element("div", "bubble", text));
    return add(row);
  }
  function typing() {
    var row = message("assistant", "");
    var dots = element("div", "typing");
    dots.setAttribute("aria-label", "Writing a reply");
    for (var i = 0; i < 3; i++) dots.appendChild(document.createElement("i"));
    row.replaceChild(dots, row.lastChild);
    return row;
  }
  function note(text, action, run) {
    var row = element("div", "note", text + " ");
    var button = element("button", "linkish", action);
    button.type = "button";
    button.addEventListener("click", run);
    row.appendChild(button);
    return add(row);
  }
  function clear() {
    log.replaceChildren();
    panel.classList.remove("has-messages");
  }
  function toEnd() {
    talk.scrollTop = talk.scrollHeight;
  }

  // Grows with the text up to four lines; a scrollbar only past that.
  function refresh() {
    var length = box.value.trim().length;
    box.style.height = "auto";
    box.style.height = Math.min(box.scrollHeight, 120) + "px";
    box.style.overflowY = box.scrollHeight > 120 ? "auto" : "hidden";
    count.hidden = !box.value.length;
    count.textContent = box.value.length + "/" + LIMIT;
    send.disabled = !(ready && !busy && !failed && length && length <= LIMIT);
  }
  function draft(text) {
    box.value = text;
    write("sessionStorage", draftKey, text || null);
    refresh();
  }

  // A message the server has not confirmed: keep it on screen with a way to send it again or change it.
  function unconfirmed(item, row, why) {
    failed = item;
    write("sessionStorage", pendingKey, JSON.stringify(item));
    row.classList.add("is-failed");
    var bar = add(element("div", "failed-row", why));
    ["Retry", "Edit"].forEach(function (label) {
      var button = element("button", "linkish", label);
      button.type = "button";
      button.addEventListener("click", function () {
        if (busy) return;
        bar.remove();
        row.remove();
        failed = null;
        if (label === "Retry") return deliver(item);
        if (!log.children.length) panel.classList.remove("has-messages");
        item.edited = true;
        lastUnsent = item;  // sent again unchanged, it keeps its key
        write("sessionStorage", pendingKey, null);
        draft(item.text);
        box.focus();
      });
      bar.appendChild(button);
    });
    toEnd();
    refresh();
  }
  var lastUnsent = null;

  // Not sent at all: the words go back into the box.
  function refused(item, rows, why) {
    rows.forEach(function (row) { row.remove(); });
    write("sessionStorage", pendingKey, null);
    draft(item.text);
    if (why) add(element("div", "note", why));
    else if (!log.children.length) panel.classList.remove("has-messages");
  }

  function deliver(item) {
    var mine = turn;
    var asked = message("user", item.text);
    var writing = typing();
    busy = true;
    write("sessionStorage", pendingKey, JSON.stringify(item));
    toEnd();
    refresh();

    function done() {
      busy = false;
      writing.remove();
    }
    function attempt(tries) {
      var options = {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Resolv-Widget": "1", "Idempotency-Key": item.key },
        body: JSON.stringify({ message: item.text })
      };
      if (window.AbortSignal && window.AbortSignal.timeout) options.signal = window.AbortSignal.timeout(60000);
      window.fetch("/v1/chat", options).then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (data) {
          if (mine !== turn) return;
          // The same message, or the one before it, is still being worked on: wait and ask again.
          if (response.status === 409 && !/different input/.test(data.detail || "") && tries < WAITS) {
            var wait = Number(response.headers.get("Retry-After")) || 2;
            return window.setTimeout(function () { if (mine === turn) attempt(tries + 1); }, wait * 1000);
          }
          done();
          if (response.ok && typeof data.response === "string") {
            write("sessionStorage", pendingKey, null);
            if (data.case_id) write("localStorage", caseKey, data.case_id);
            message("assistant", data.response);
            talk.scrollTop = asked.offsetTop - talk.offsetTop - 8;
            return refresh();
          }
          if (response.status === 401) { refused(item, [asked]); return host.expired(); }
          if (response.status === 403 || response.status === 404) { refused(item, [asked]); return host.unavailable(); }
          if (response.status === 400 || response.status === 413 || response.status === 422) {
            return refused(item, [asked], "That message couldn't be sent. Check it and try again.");
          }
          unconfirmed(item, asked, response.status === 429 ? "Too many messages. Wait a moment." : "We couldn't send that.");
        });
      }).catch(function () {
        if (mine !== turn) return;
        done();
        unconfirmed(item, asked, "We couldn't confirm it was sent.");
      });
    }
    attempt(0);
  }

  function say(text) {
    text = text.trim();
    if (!ready || busy || failed || !text || text.length > LIMIT) return false;
    var same = lastUnsent && lastUnsent.text === text;
    var item = { text: text, key: same ? lastUnsent.key : newKey() };
    lastUnsent = null;
    deliver(item);
    return true;
  }
  function submit() {
    var text = box.value;
    if (!send.disabled) {
      draft("");
      say(text);
    }
  }

  function waiting() {
    try { return JSON.parse(read("sessionStorage", pendingKey)); } catch (e) { return null; }
  }

  // Earlier messages of this conversation, then anything that was still unconfirmed.
  function load() {
    if (busy || failed) return;
    var mine = ++turn;
    var id = read("localStorage", caseKey);
    ready = false;
    refresh();

    function finish(items) {
      var item = waiting();
      ready = true;
      if (item && item.text) {
        var last = items.slice(-2);
        var answered = last.length === 2 && last[0].role === "user" && last[0].text === item.text;
        if (answered) write("sessionStorage", pendingKey, null);
        else unconfirmed(item, message("user", item.text), "We couldn't confirm it was sent.");
      }
      toEnd();
      refresh();
    }

    if (!id) { clear(); return finish([]); }
    window.fetch("/v1/customer/cases/" + encodeURIComponent(id) + "/messages", { cache: "no-store" })
      .then(function (response) {
        if (response.status === 404) { write("localStorage", caseKey, null); return { items: [] }; }
        if (response.status === 401) { if (mine === turn) host.expired(); return null; }
        if (!response.ok) throw new Error("history");
        return response.json();
      })
      .then(function (data) {
        if (!data || mine !== turn) return;
        clear();
        // Stored answers end with the sources they came from, which the live answer leaves out: shoppers don't see them.
        data.items.forEach(function (row) {
          message(row.role, row.role === "assistant" ? row.text.replace(/\n\nSources: [^\n]*$/, "") : row.text);
        });
        finish(data.items);
      })
      .catch(function () {
        if (mine !== turn) return;
        clear();
        note("Couldn't load your earlier messages.", "Try again", load);
        ready = true;
        refresh();
      });
  }

  // A different session: the old messages are not this one's. The unsent draft can be kept.
  function reset(keepDraft) {
    turn++;
    busy = false;
    failed = null;
    lastUnsent = null;
    ready = false;
    clear();
    write("localStorage", caseKey, null);
    write("sessionStorage", pendingKey, null);
    draft(keepDraft ? box.value : "");
  }

  box.addEventListener("input", function () { draft(box.value); });
  box.addEventListener("keydown", function (event) {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    submit();
  });
  send.addEventListener("click", submit);
  Array.prototype.forEach.call(panel.querySelectorAll(".chip[data-say]"), function (chip) {
    chip.addEventListener("click", function () { say(chip.getAttribute("data-say")); });
  });
  box.value = read("sessionStorage", draftKey) || "";
  refresh();

  return { load: load, reset: reset };
};
