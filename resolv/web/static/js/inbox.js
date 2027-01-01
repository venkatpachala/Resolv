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
  var loadingNote = find("loading"), evidence = find("evidence");
  var filter = "needs_you", cursor = null;
  var current = null;   // the conversation the merchant picked
  var rendered = null;  // the one on screen; actions and replies only ever use this
  var drafts = {};      // per conversation: the unsent text
  var attempts = {};    // per conversation: {text, key} not yet confirmed, so a retry can't send twice
  var sending = {}, acting = {};  // per conversation
  var listing = 0, fetching = 0, opening = 0, loading = 0, drawn = "";
  var flows = {}, reading = {};  // workflow reads, by conversation
  var changed = find("changed"), known = {};  // the team's side of each conversation as last seen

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
  // One line for problems. "from" says what raised it, so a success only clears its own.
  var problemFrom = "";
  function warn(text, from) {
    problem.textContent = text;
    problem.hidden = !text;
    problemFrom = text ? from || "" : "";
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
    fetching++;
    more.disabled = true;
    return api("GET", url).then(function (data) {
      if (mine !== listing) return;
      if (!append) rows.replaceChildren();
      data.items.forEach(function (item) { rows.appendChild(drawRow(item)); });
      cursor = data.next_cursor;
      more.hidden = !cursor;
      listNote.textContent = rows.children.length ? ""
        : filter === "needs_you" ? "Nothing needs you right now." : "Nothing here yet.";
      if (problemFrom === "list") warn("");
    }).catch(function (error) {
      if (mine !== listing) return;
      listNote.textContent = "";
      warn(error.message, "list");
    }).then(function () {
      if (!--fetching) more.disabled = false;
    });
  }

  // Draws a conversation again only if the merchant is still on it.
  function redraw(id) {
    if (current !== id) return Promise.resolve();
    drawn = "";
    return open(id, true);
  }
  // No answer or a server fault: our change may have gone through. A 4xx definitely did not.
  function unsure(error) { return !error.status || error.status >= 500; }
  function lockActions(locked) {
    Array.prototype.forEach.call(actions.children, function (b) { b.disabled = locked; });
  }
  function act(id, action) {
    if (acting[id]) return;
    acting[id] = true;
    if (rendered === id) lockActions(true);
    api("POST", "/v1/desk/cases/" + encodeURIComponent(id) + "/action", { action: action }).then(function () {
      delete known[id];  // our own change
      if (current === id) changed.hidden = true;
      warn("");
      return "";
    }, function (error) {
      if (unsure(error)) delete known[id];
      return current === id ? error.message : "A change to another conversation didn't go through. " + error.message;
    }).then(function (problemText) {
      delete acting[id];
      return Promise.all([redraw(id), list(false)]).then(function () { if (problemText) warn(problemText); });
    });
  }
  var ask = document.querySelector("[data-confirm-resolve]"), asked = null;  // the conversation being resolved
  ask.querySelector("[data-no]").addEventListener("click", function () { ask.close(); });
  ask.querySelector("[data-yes]").addEventListener("click", function () {
    if (!ask.open) return;
    ask.close();
    act(asked, "resolve");
  });
  function button(label, action, id) {
    var node = element("button", "btn btn-sm btn-outline", label);
    node.type = "button";
    node.disabled = !!acting[id];
    node.addEventListener("click", function () {
      if (action !== "resolve") return act(id, action);
      asked = id;
      ask.showModal();
    });
    return node;
  }
  // A cited name is not a passage: the two are counted separately.
  function drawEvidence(items) {
    var lines = find("evidence-list"), sources = [], quoted = [], bare = [], seen = {}, passages = 0;
    lines.replaceChildren();
    function add(list, name) { if (list.indexOf(name) < 0) list.push(name); }
    (items || []).forEach(function (item) {
      var chunks = item.chunks || [];
      (item.citations || []).forEach(function (source) {
        add(sources, source);
        add(chunks.length ? quoted : bare, source);
      });
      chunks.forEach(function (chunk) {
        var key = JSON.stringify(chunk.chunk_id ? [chunk.snapshot_id, chunk.chunk_id] : [chunk.clause, chunk.page, chunk.excerpt]);
        if (seen[key]) return;
        seen[key] = true;
        passages++;
        var where = [chunk.clause && "Clause " + chunk.clause, chunk.page && "Page " + chunk.page].filter(Boolean).join(" · ");
        var line = element("p", "", chunk.excerpt);
        if (where) line.prepend(element("strong", "", where + ". "));
        lines.appendChild(line);
      });
    });
    bare.forEach(function (source) {
      if (quoted.indexOf(source) < 0) lines.appendChild(element("p", "", source + " (passage not available)"));
    });
    if (quoted.length) lines.appendChild(element("p", "field-msg", "Cited in answers with passages: " + quoted.join(", ") + ". A cited source may have no passage here."));
    evidence.hidden = !sources.length && !passages;
    evidence.querySelector("summary").textContent = "Sources cited: " + sources.length + " · Passages shown: " + passages;
  }
  // undefined is still loading; null couldn't be read, which is said rather than shown as "nothing waiting".
  function drawWorkflow(flow) {
    var block = find("workflow"), state = flow === undefined ? "loading" : JSON.stringify(flow);
    if (block.dataset.state === state) return;  // a quiet refresh leaves a focused link alone
    block.dataset.state = state;
    block.replaceChildren();
    if (flow === undefined) block.appendChild(element("p", "", "Loading workflow status…"));
    else if (flow === null) block.appendChild(element("p", "", "Couldn't load approval and workflow status."));
    else {
      if (flow.workflow_status) block.appendChild(element("p", "", "Workflow: " + flow.workflow_status.replace(/_/g, " ")));
      (flow.pending_tasks || []).forEach(function (task) {
        var parts = [(task.type || "task").replace(/_/g, " "), task.amount != null && "amount " + task.amount, task.order_id && "order " + task.order_id];
        var line = element("p", "", "Waiting for approval: " + parts.filter(Boolean).join(", ") + ". ");
        var link = element("a", "btn-link", "Open approvals");
        link.href = "/app/approvals";
        line.appendChild(link);
        block.appendChild(line);
      });
    }
    block.hidden = !block.children.length;
  }
  // Read on its own, so the conversation and its controls never wait for it.
  function readWorkflow(id) {
    if (reading[id]) return;
    reading[id] = true;
    var tooSlow = new Promise(function (resolve) { window.setTimeout(resolve, 10000, null); });
    Promise.race([api("GET", "/v1/cases/" + encodeURIComponent(id)), tooSlow]).catch(function () { return null; }).then(function (got) {
      delete reading[id];
      flows[id] = got;
      if (rendered === id) drawWorkflow(got);
    });
  }
  // Who has the conversation, and how often the team has written. The bot's own turns don't count.
  function teamSide(data) {
    var status = data.conversation.status;
    var replies = data.messages.filter(function (m) { return m.author === "operator"; }).length;
    return JSON.stringify([status === "resolved" || status === "human_owned" ? status : "bot", data.conversation.assignee, replies]);
  }
  // Says so when that changed without us, in another tab or by a teammate. The draft is left alone.
  function noticeChange(data) {
    var id = data.conversation.id, now = teamSide(data);
    if (acting[id] || sending[id]) return;  // ours, still on its way
    if (known[id] && known[id] !== now) changed.hidden = false;
    known[id] = now;
  }
  function drawCase(data) {
    var c = data.conversation;
    noticeChange(data);
    var state = JSON.stringify([c.status, c.assignee, data.messages.length, data.deliveries, data.handoff, data.evidence]);
    drawWorkflow(flows[c.id]);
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
    if (ask.open && c.status === "resolved") ask.close();  // someone else got there first
    drawEvidence(data.evidence);
    actions.replaceChildren();
    if (c.status === "resolved") actions.appendChild(button("Reopen", "reopen", c.id));
    else {
      actions.appendChild(c.status === "human_owned" ? button("Give back to bot", "release", c.id) : button("Take over", "claim", c.id));
      actions.appendChild(button("Resolve", "resolve", c.id));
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
    send.disabled = closed || !!sending[c.id];
    form.classList.toggle("is-locked", closed);
    box.placeholder = closed ? "Reopen the conversation to reply." : "Reply to the shopper…";
  }
  function open(id, quiet) {
    var mine = ++opening;
    if (current !== id) {
      if (ask.open) ask.close();
      warn("");
      current = id;
      note.textContent = sending[id] ? "Sending…" : "";
      window.history.replaceState(null, "", "?case=" + encodeURIComponent(id));
      Array.prototype.forEach.call(rows.children, function (row) { row.classList.toggle("is-selected", row.dataset.id === id); });
    }
    if (rendered !== id) {  // nothing of the last conversation stays usable while this one loads
      rendered = null;
      drawn = "";
      panel.hidden = true;
      none.hidden = true;
      loadingNote.hidden = false;
      actions.replaceChildren();
      messages.replaceChildren();
      evidence.open = false;
      delete flows[id];
      delete known[id];
      changed.hidden = true;
      box.value = drafts[id] || "";
    }
    loading++;
    return api("GET", "/v1/desk/cases/" + encodeURIComponent(id)).then(function (data) {
      if (mine !== opening || current !== id) return;
      var first = rendered !== id;
      if (problemFrom === "case") warn("");
      rendered = id;
      loadingNote.hidden = true;
      none.hidden = true;
      panel.hidden = false;
      drawCase(data);
      readWorkflow(id);  // only for a conversation the desk route has accepted and that is still open
      if (first || !quiet) messages.scrollTop = messages.scrollHeight;
    }).catch(function (error) {
      if (mine !== opening) return;
      if (error.status === 404) {
        current = rendered = null;
        panel.hidden = true;
        window.history.replaceState(null, "", window.location.pathname);
      }
      loadingNote.hidden = true;
      none.hidden = rendered === id;
      warn(error.status === 404 ? "That conversation wasn't found." : error.message, "case");
    }).then(function () { loading--; });
  }

  box.addEventListener("input", function () {
    if (rendered) drafts[rendered] = box.value;
  });
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var id = rendered, text = box.value.trim();
    if (!id || !text || sending[id]) return;
    var attempt = attempts[id] && attempts[id].text === text ? attempts[id] : { text: text, key: newKey() };
    attempts[id] = attempt;
    drafts[id] = box.value;
    sending[id] = true;
    send.disabled = true;
    note.textContent = "Sending…";
    api("POST", "/v1/desk/cases/" + encodeURIComponent(id) + "/reply", { body: text }, { "Idempotency-Key": attempt.key }).then(function (data) {
      delete attempts[id];
      delete known[id];
      if ((drafts[id] || "").trim() === text) delete drafts[id];  // anything typed since stays
      if (current !== id) return;
      changed.hidden = true;
      box.value = drafts[id] || "";
      note.textContent = data.email_status === "queued" ? "Sent in the chat. An email copy is queued." : "Sent in the chat.";
    }).catch(function (error) {
      if (unsure(error)) delete known[id];
      if (current === id) note.textContent = error.message + " Your reply is still here.";
    }).then(function () {
      delete sending[id];
      if (current === id) send.disabled = box.disabled;
      redraw(id);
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
    if (current && !loading) open(current, true);
    if (!fetching && rows.children.length <= 25) list(false);  // don't collapse pages the merchant has loaded
  }, 10000);
})();
