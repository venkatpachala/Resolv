/* The merchant inbox. The server's state drives every control; nothing is assumed after an action
   until the server has answered. Customer text is only ever set as text. */
(function () {
  "use strict";
  var api = window.resolvApi;
  var root = document.querySelector("[data-inbox]");
  var find = function (name) { return root.querySelector("[data-" + name + "]"); };
  var rows = find("rows"), listNote = find("list-note"), more = find("more");
  var none = find("none"), panel = find("case"), messages = find("messages"), actions = find("actions");
  var form = find("reply"), box = form.querySelector("textarea"), send = form.querySelector("button");
  var note = find("reply-note"), problem = document.querySelector("[data-inbox-problem]");
  var LABELS = { human_owned: ["With your team", "needs"], escalated: ["Needs you", "needs"], resolved: ["Resolved", "resolved"],
                 waiting_approval: ["Waiting for approval", "needs"], waiting_customer: ["Waiting for shopper", "working"] };
  var filter = "needs_you", cursor = null, current = null;
  var drafts = {};   // per conversation: {text, key}; the key stays with the text so a retry can't send twice
  var listing = 0, opening = 0, sending = false, drawn = "";

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function when(iso) {
    var date = new Date(iso);
    return isNaN(date) ? "" : date.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  }
  function warn(text) {
    problem.textContent = text;
    problem.hidden = !text;
  }
  function badge(status) {
    var label = LABELS[status] || ["Bot handled", "bot"];
    return element("span", "badge badge-" + label[1], label[0]);
  }
  function newKey() {
    if (window.crypto.randomUUID) return window.crypto.randomUUID();
    return Array.prototype.map.call(window.crypto.getRandomValues(new Uint8Array(16)), function (b) {
      return b.toString(16).padStart(2, "0");
    }).join("");
  }

  function drawRow(item) {
    var row = element("button", "row" + (item.id === current ? " is-selected" : ""));
    row.type = "button";
    row.dataset.id = item.id;
    var main = element("div", "row-main");
    main.appendChild(element("span", "row-title", item.subject));
    main.appendChild(element("span", "row-sub", item.preview || "No messages yet"));
    var meta = element("div", "row-meta");
    meta.appendChild(element("span", "row-time", when(item.updatedAt)));
    meta.appendChild(badge(item.status));
    if (item.provenance === "LEGACY") meta.appendChild(element("span", "badge badge-working", "Older record"));
    row.appendChild(main);
    row.appendChild(meta);
    row.addEventListener("click", function () { open(item.id); });
    return row;
  }
  function list(append) {
    var mine = ++listing;
    var url = "/v1/desk/cases?limit=25&filter=" + filter + (append && cursor ? "&cursor=" + encodeURIComponent(cursor) : "");
    return api("GET", url).then(function (data) {
      if (mine !== listing) return;
      if (!append) rows.replaceChildren();
      data.items.forEach(function (item) { rows.appendChild(drawRow(item)); });
      cursor = data.next_cursor;
      more.hidden = !cursor;
      listNote.textContent = rows.children.length ? ""
        : filter === "needs_you" ? "Nothing needs you right now." : "Nothing here yet.";
      warn("");
    }).catch(function (error) {
      if (mine !== listing) return;
      listNote.textContent = "";
      warn(error.message);
    });
  }

  function act(id, action) {
    Array.prototype.forEach.call(actions.children, function (b) { b.disabled = true; });
    api("POST", "/v1/desk/cases/" + encodeURIComponent(id) + "/action", { action: action }).then(function () {
      warn("");
      return Promise.all([open(id, true), list(false)]);
    }).catch(function (error) {
      warn(error.message);
      drawn = "";
      return open(id, true);
    });
  }
  var ask = document.querySelector("[data-confirm-resolve]"), asked = null;  // the conversation being resolved
  ask.querySelector("[data-no]").addEventListener("click", function () { ask.close(); });
  ask.querySelector("[data-yes]").addEventListener("click", function () {
    ask.close();
    act(asked, "resolve");
  });
  function button(label, action, primary) {
    var node = element("button", "btn btn-sm " + (primary ? "btn-primary" : "btn-outline"), label);
    node.type = "button";
    node.addEventListener("click", function () {
      if (action !== "resolve") return act(current, action);
      asked = current;
      ask.showModal();
    });
    return node;
  }
  function drawCase(data) {
    var c = data.conversation;
    var state = JSON.stringify([c.status, data.messages.length, data.deliveries, data.handoff]);
    if (state === drawn) return;  // a quiet refresh leaves focus and scrolling alone
    drawn = state;
    find("subject").textContent = c.subject;
    var meta = find("meta");
    meta.replaceChildren(badge(c.status));
    var contact = data.handoff && data.handoff.email;
    meta.appendChild(element("span", "", contact ? "Contact: " + contact + " (not verified)" : "Shopper has left no contact"));
    var order = (data.handoff && data.handoff.order_number) || c.orderRef;
    if (order) meta.appendChild(element("span", "", "Order " + order));
    if (c.handoff_reason) meta.appendChild(element("span", "", "Handed off: " + c.handoff_reason.replace(/_/g, " ")));
    if (data.deliveries.length) {
      var failed = data.deliveries.filter(function (d) { return d.status === "failed"; }).length;
      var waiting = data.deliveries.filter(function (d) { return d.status === "queued"; }).length;
      meta.appendChild(element("span", "", failed ? "Email failed" : waiting ? "Email queued, not yet delivered" : "Email delivered"));
    }
    actions.replaceChildren();
    if (c.status === "resolved") actions.appendChild(button("Reopen", "reopen"));
    else {
      actions.appendChild(c.status === "human_owned" ? button("Give back to bot", "release") : button("Take over", "claim"));
      actions.appendChild(button("Resolve", "resolve"));
    }
    var atEnd = messages.scrollHeight - messages.scrollTop - messages.clientHeight < 40;
    messages.replaceChildren();
    data.messages.forEach(function (m) {
      var kind = m.author === "user" ? "" : m.author === "operator" ? " is-team" : " is-bot";
      var row = element("div", "tmsg" + kind);
      var who = element("span", "who", m.author === "user" ? "Shopper " : m.author === "operator" ? "Team " : "Bot ");
      who.appendChild(element("time", "", when(m.createdAt)));
      row.appendChild(who);
      row.appendChild(element("div", "b", m.body));
      messages.appendChild(row);
    });
    if (atEnd) messages.scrollTop = messages.scrollHeight;
    var closed = c.status === "resolved";
    box.disabled = closed;
    send.disabled = closed || sending;
    form.classList.toggle("is-locked", closed);
    box.placeholder = closed ? "Reopen the conversation to reply." : "Reply to the shopper…";
  }
  function open(id, quiet) {
    var mine = ++opening;
    if (current !== id) {
      current = id;
      drawn = "";
      box.value = (drafts[id] || {}).text || "";
      note.textContent = "";
      window.history.replaceState(null, "", "?case=" + encodeURIComponent(id));
      Array.prototype.forEach.call(rows.children, function (row) { row.classList.toggle("is-selected", row.dataset.id === id); });
    }
    return api("GET", "/v1/desk/cases/" + encodeURIComponent(id)).then(function (data) {
      if (mine !== opening || current !== id) return;
      none.hidden = true;
      panel.hidden = false;
      drawCase(data);
      if (!quiet) messages.scrollTop = messages.scrollHeight;
    }).catch(function (error) {
      if (mine !== opening) return;
      if (error.status === 404) {
        current = null;
        panel.hidden = true;
        none.hidden = false;
      }
      warn(error.message);
    });
  }

  box.addEventListener("input", function () {
    if (current) drafts[current] = { text: box.value, key: null };
  });
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var id = current, text = box.value.trim();
    if (!id || !text || sending) return;
    var draft = drafts[id] && drafts[id].key ? drafts[id] : { text: box.value, key: newKey() };
    drafts[id] = draft;
    sending = true;
    send.disabled = true;
    note.textContent = "Sending…";
    api("POST", "/v1/desk/cases/" + encodeURIComponent(id) + "/reply", { body: text }, { "Idempotency-Key": draft.key }).then(function (data) {
      delete drafts[id];
      if (current !== id) return;
      box.value = "";
      note.textContent = data.email_status === "queued" ? "Sent in the chat. An email copy is queued." : "Sent in the chat.";
    }).catch(function (error) {
      if (current === id) note.textContent = error.message + " Your reply is still here.";
    }).then(function () {
      sending = false;
      send.disabled = box.disabled;
      drawn = "";
      if (current === id) open(id, true);
      list(false);
    });
  });

  var tabs = root.querySelectorAll("[data-filter]");
  function choose(name) {
    filter = name;
    Array.prototype.forEach.call(tabs, function (tab) {
      tab.classList.toggle("is-active", tab.dataset.filter === name);
      tab.setAttribute("aria-pressed", String(tab.dataset.filter === name));
    });
    cursor = null;
    rows.replaceChildren();
    more.hidden = true;
    listNote.textContent = "Loading…";
    list(false);
  }
  Array.prototype.forEach.call(tabs, function (tab) { tab.addEventListener("click", function () { choose(tab.dataset.filter); }); });
  more.addEventListener("click", function () { list(true); });

  choose("needs_you");
  var wanted = new URLSearchParams(window.location.search).get("case");
  if (wanted) open(wanted);
  window.setInterval(function () {
    if (document.hidden) return;
    if (current) open(current, true);
    if (rows.children.length <= 25) list(false);  // don't collapse pages the merchant has loaded
  }, 10000);
})();
