/* The message box and the conversation. Messages from anyone are only ever set as text.

   Retrying follows the server's receipts: every message carries a key, and sending the same text with
   the same key returns the first answer instead of doing the work twice. So a retry keeps its key. */
window.resolvChat = function (tenant, host) {
  var LIMIT = 1000, WAITS = 5, POLL = 10000;
  var PATIENCE = 60000;  // how long to wait for an answer
  var WINDOW = 60;       // the server counts messages over this many seconds and sends no wait time with a 429
  var DAILY = "daily request cap reached";
  var panel = document.getElementById("panel");
  var talk = document.getElementById("talk");
  var log = document.getElementById("log");
  var box = document.getElementById("question");
  var send = document.getElementById("send");
  var count = document.getElementById("count");
  var caseKey = "resolv:" + tenant + ":case";
  var draftKey = "resolv:" + tenant + ":draft";
  var pendingKey = "resolv:" + tenant + ":pending";
  var teamKey = "resolv:" + tenant + ":team";  // set while the team has this conversation
  // History carries no disposition, so remember which conversation's last answer was an abstention.
  var abstainedKey = "resolv:" + tenant + ":abstained";
  var withTeam = false;
  var told = false, joined = false;  // the notice and the divider are shown once
  var seen = {};                     // team replies already on screen
  var next = null;                   // the buttons under the latest answer
  var held = null;                   // the Retry button of an unconfirmed message
  var ready = false;    // there is a session and any earlier messages are on screen
  var busy = false;     // a message is on its way
  var failed = null;    // {text, key} of a message the server has not confirmed
  var turn = 0;         // moves on when the conversation is replaced, so late replies are dropped

  var steps = window.resolvSteps(tenant, {
    add: add, toEnd: toEnd, toTeam: toTeam,
    expired: function () { host.expired(); },
    caseId: function () { return read("localStorage", caseKey); }
  });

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
    var person = !shopper && role !== "assistant";
    var row = element("div", "msg " + (shopper ? "from-shopper" : person ? "from-person" : "from-bot"));
    var bubble = element("div", "bubble", text);
    if (shopper) {
      row.appendChild(bubble);
      return add(row);
    }
    // The server doesn't say who on the team wrote a reply, so no name is made up.
    var face = person ? element("span", "avatar person", "T") : panel.querySelector(".w-head .avatar").cloneNode(true);
    face.classList.add("sm");
    face.setAttribute("aria-hidden", "true");
    row.appendChild(face);
    if (person) {
      var stack = element("div", "stack");
      stack.appendChild(element("span", "name", "Team"));
      stack.appendChild(bubble);
      row.appendChild(stack);
    } else row.appendChild(bubble);
    return add(row);
  }

  // The team has the conversation: say so once, and watch for their replies.
  function toTeam() {
    withTeam = true;
    write("localStorage", teamKey, "1");
    if (!told) {
      told = true;
      var notice = element("div", "notice is-done");
      notice.appendChild(element("span", "", "Sent to the team. Their replies will show here."));
      add(notice);
    }
    host.team(joined ? "joined" : "waiting");
  }
  function toBot() {
    withTeam = false;
    write("localStorage", teamKey, null);
    host.team(null);
  }
  function teamReply(row) {
    seen[row.id] = true;
    if (!joined) {
      joined = true;
      var divider = element("div", "divider");
      divider.appendChild(element("span", "", "The team joined the chat"));
      add(divider);
    }
    message("operator", row.text);
  }

  // After "the policy doesn't cover this": what the shopper can do instead.
  function dropNext() {
    if (next) next.remove();
    next = null;
  }
  function offerNext() {
    dropNext();
    next = element("div", "followups");
    var here = element("button", "chip is-strong", "Send to the team");
    here.type = "button";
    here.addEventListener("click", function () {
      dropNext();
      steps.handoff();
    });
    next.appendChild(here);
    var email = host.email();
    if (email) {
      var link = element("a", "chip", "Email the team");
      link.href = "mailto:" + email;
      link.target = "_top";
      next.appendChild(link);
    }
    var other = element("button", "chip is-else", "Something else");
    other.type = "button";
    other.addEventListener("click", function () {
      dropNext();
      box.focus();
    });
    next.appendChild(other);
    add(next);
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
    told = joined = false;
    seen = {};
    next = null;
    steps.reset();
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
    // A tap on a suggested question before the chat is ready would otherwise be silently lost.
    Array.prototype.forEach.call(panel.querySelectorAll(".chip[data-say]"), function (chip) { chip.disabled = !ready; });
  }
  function draft(text) {
    box.value = text;
    write("sessionStorage", draftKey, text || null);
    refresh();
  }

  // Retry waits out a countdown, and waits for a connection.
  function showRetry() {
    if (!held) return;
    var left = Math.ceil((held.until - Date.now()) / 1000);
    var offline = window.navigator.onLine === false;
    held.button.disabled = left > 0 || offline;
    held.button.textContent = left > 0 ? "Retry in " + left + "s" : "Retry";
  }
  window.setInterval(showRetry, 1000);
  window.addEventListener("online", showRetry);
  window.addEventListener("offline", showRetry);

  // A message that did not get an answer: keep it on screen with a way to send it again or change it.
  // item.why says what happened, so a refresh shows the same thing.
  function unconfirmed(item, row, more) {
    failed = item;
    write("sessionStorage", pendingKey, JSON.stringify(item));
    row.classList.add("is-failed");
    var bar = add(element("div", "failed-row", item.why || "We couldn't confirm it was sent."));
    ["Retry", "Edit"].forEach(function (label) {
      var button = element("button", "linkish", label);
      button.type = "button";
      if (label === "Retry") held = { button: button, until: Date.now() + ((more && more.wait) || 0) * 1000 };
      button.addEventListener("click", function () {
        if (busy) return;
        bar.remove();
        row.remove();
        failed = null;
        held = null;
        delete item.why;
        delete item.mail;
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
    var email = item.mail && host.email();
    if (email) {
      var link = element("a", "linkish", "Email us");
      link.href = "mailto:" + email;
      link.target = "_top";
      bar.appendChild(link);
    }
    showRetry();
    toEnd();
    refresh();
  }

  // The server's answer to a message it would not or could not handle.
  function turnedDown(item, row, response, data) {
    var wait = Number(response.headers.get("Retry-After")) || 0;
    var more = { wait: wait };
    if (response.status === 429 && data.detail === DAILY) {
      item.why = "This chat can't take more messages today.";
      item.mail = true;
    } else if (response.status === 429) {
      item.why = "Too many messages.";
      more.wait = wait || WINDOW;
    } else if (response.status === 503) {
      item.why = "No answer right now.";
      item.mail = true;
    } else if (response.status === 504) item.why = "That took too long to answer.";
    else if (response.status === 409) item.why = "Still working on your message.";
    else item.why = "We couldn't confirm it was sent.";
    unconfirmed(item, row, more);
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
    dropNext();
    steps.close();
    var asked = message("user", item.text);
    if (window.navigator.onLine === false) {
      item.why = "You're offline. It hasn't been sent.";
      return unconfirmed(item, asked);
    }
    var writing = withTeam ? element("div") : typing();  // the team isn't typing just because we sent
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
      if (window.AbortSignal && window.AbortSignal.timeout) options.signal = window.AbortSignal.timeout(PATIENCE);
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
            var kind = data.disposition;
            write("localStorage", abstainedKey, kind === "abstained" ? data.case_id : null);
            // With a person, the server's reply is only a receipt: it isn't the bot speaking.
            if (kind !== "human_owned") message("assistant", data.response);
            if (kind === "human_owned" || kind === "handoff") {
              toTeam();
              if (kind === "handoff") steps.handoff();
              else steps.offer();
            }
            else {
              if (withTeam) toBot();
              if (kind === "abstained") offerNext();
            }
            talk.scrollTop = asked.offsetTop - talk.offsetTop - 8;
            return refresh();
          }
          if (response.status === 401) { refused(item, [asked]); return host.expired(); }
          if (response.status === 403 || response.status === 404) { refused(item, [asked]); return host.unavailable(); }
          if (response.status === 400 || response.status === 413 || response.status === 422) {
            return refused(item, [asked], "That message couldn't be sent. Check it and try again.");
          }
          turnedDown(item, asked, response, data);
        });
      }).catch(function (error) {
        if (mine !== turn) return;
        done();
        // Nothing came back, so the server may or may not have it.
        item.why = error && error.name === "TimeoutError" ? "That took too long. We can't confirm it was sent."
          : window.navigator.onLine === false ? "You're offline, so we can't confirm it was sent."
          : "We couldn't confirm it was sent.";
        unconfirmed(item, asked);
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

  // Stored answers end with the sources they came from, which the live answer leaves out: shoppers don't see them.
  function shown(text) {
    return text.replace(/\n\nSources: [^\n]*$/, "");
  }

  // The server saves a question before it answers, so a failed try and its retry are two rows.
  // Show it once when the later one got the bot's answer.
  function retried(items, at) {
    var row = items[at], after = at + 1;
    if (row.role !== "user") return false;
    while (after < items.length && items[after].role === "user" && items[after].text === row.text) after++;
    return after > at + 1 && !!items[after] && items[after].role === "assistant";
  }

  // While the team has the conversation and the window is open, look for their replies.
  function poll() {
    var id = read("localStorage", caseKey);
    if (!withTeam || !ready || busy || panel.hidden || !id) return;
    var mine = turn;
    window.fetch("/v1/customer/cases/" + encodeURIComponent(id) + "/messages", { cache: "no-store" })
      .then(function (response) {
        if (response.status === 401) { if (mine === turn) { toBot(); host.expired(); } return null; }
        return response.ok ? response.json() : null;
      })
      .then(function (data) {
        if (!data || mine !== turn || busy) return;
        data.items.forEach(function (row) {
          if (row.role !== "operator" || seen[row.id]) return;
          teamReply(row);
          host.team("joined");
          toEnd();
        });
      })
      .catch(function () { /* the next look will try again */ });
  }
  window.setInterval(poll, POLL);

  // Earlier messages of this conversation, then anything that was still unconfirmed.
  function load() {
    if (busy || failed) return;
    var mine = ++turn;
    var id = read("localStorage", caseKey);
    ready = false;
    refresh();

    function finish(items, lastRow) {
      var item = waiting();
      ready = true;
      if (item && item.text) {
        var last = items.slice(-2);
        var answered = last.length === 2 && last[0].role === "user" && last[0].text === item.text && last[1].role !== "user";
        var saved = items.length && items[items.length - 1].role === "user" && items[items.length - 1].text === item.text;
        if (answered) write("sessionStorage", pendingKey, null);
        else unconfirmed(item, saved && lastRow ? lastRow : message("user", item.text));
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
        var last = "", lastRow = null;
        data.items.forEach(function (row, at) {
          if (row.role === "operator") {
            if (!told) toTeam();
            teamReply(row);
          } else if (!retried(data.items, at)) {
            var drawn = message(row.role, row.role === "assistant" ? shown(row.text) : row.text);
            lastRow = row.role === "user" ? drawn : lastRow;
          }
          if (row.role !== "user") {
            last = row.role;
          }
        });
        var team = last === "operator" || read("localStorage", teamKey);
        if (team) toTeam();
        else {
          host.team(null);
          var end = data.items[data.items.length - 1];
          if (end && end.role === "assistant" && read("localStorage", abstainedKey) === id) offerNext();
        }
        finish(data.items, lastRow);
        if (team) steps.offer();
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
    held = null;
    lastUnsent = null;
    ready = false;
    clear();
    toBot();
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
