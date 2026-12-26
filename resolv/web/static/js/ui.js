/* Dialogs, menus, tabs, the test chat, the install check and the widget preview. */
(function () {
  var all = function (sel, root) { return (root || document).querySelectorAll(sel); };
  var el = function (tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text) n.textContent = text; return n; };
  var icon = function (name) { var s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), u = document.createElementNS("http://www.w3.org/2000/svg", "use");
    s.setAttribute("class", "icon"); u.setAttribute("href", "#i-" + name); s.appendChild(u); return s; };
  var post = function (url, data) { return fetch(url, { method: "POST", headers: { accept: "application/json", "content-type": "application/json" }, body: JSON.stringify(data || {}) })
    .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.detail || "That didn't work."); return d; }); }); };

  document.addEventListener("click", function (e) {
    var open = e.target.closest("[data-open]");
    if (open) { all("details[open].row-menu").forEach(function (d) { d.open = false; }); document.getElementById(open.dataset.open).showModal(); }
    var close = e.target.closest("[data-close]");
    if (close) close.closest("dialog").close();
    all("details.row-menu[open], details.me-menu[open]").forEach(function (d) { if (!d.contains(e.target)) d.open = false; });
  });
  all("dialog[data-autoopen]").forEach(function (d) { d.showModal(); });

  all("[data-tab]").forEach(function (tab) {
    tab.addEventListener("click", function () {
      var root = tab.closest("dialog") || tab.closest(".stack-4, .card") || document;
      all("[data-tab]", tab.parentElement).forEach(function (t) { t.classList.toggle("is-active", t === tab); });
      all("[data-panel]", root).forEach(function (p) { p.hidden = p.dataset.panel !== tab.dataset.tab; });
    });
  });

  all(".drop").forEach(function (drop) {
    var input = drop.querySelector("input[type=file]"), name = drop.querySelector("[data-drop-name]");
    var show = function () { if (input.files[0]) name.textContent = input.files[0].name; };
    input.addEventListener("change", show);
    ["dragover", "drop"].forEach(function (kind) { drop.addEventListener(kind, function (e) {
      e.preventDefault(); if (kind === "drop" && e.dataTransfer.files.length) { input.files = e.dataTransfer.files; show(); } }); });
  });
  all("[data-filename]").forEach(function (input) { input.addEventListener("change", function () {
    if (input.files[0]) input.parentElement.firstChild.textContent = input.files[0].name + " "; }); });
  all("[data-count]").forEach(function (input) { input.addEventListener("input", function () { input.parentElement.querySelector("[data-counted]").textContent = input.value.length; }); });
  all(".swatch[data-hex]").forEach(function (sw) { sw.addEventListener("click", function () {
    all(".swatch").forEach(function (s) { s.classList.toggle("is-active", s === sw); });
    var f = document.getElementById("colour"); f.value = sw.dataset.hex.slice(1); f.dispatchEvent(new Event("input", { bubbles: true })); }); });

  var cont = document.querySelector("[data-continue]");
  if (cont && cont.dataset.next) cont.addEventListener("click", function (e) {
    var typed = Array.prototype.some.call(all("#paste-form textarea"), function (t) { return t.value.trim(); });
    if (!typed) { e.preventDefault(); location.href = cont.dataset.next; }
  });

  var reading = document.querySelector("[data-import]");
  if (reading && reading.dataset.then && reading.dataset.then.indexOf("/app/setup/") === 0) {
    var ask = function () { fetch("/app/knowledge/import/" + reading.dataset.import, { headers: { accept: "application/json" } })
      .then(function (r) { return r.json(); }).then(function (d) { if (d.status === "reading") setTimeout(ask, 1500); else location.replace(reading.dataset.then); })
      .catch(function () { setTimeout(ask, 4000); }); };
    setTimeout(ask, 1200);
  }
  all("form[data-once]").forEach(function (form) { form.addEventListener("submit", function () {
    var b = form.querySelector("button:not([type=button])"); if (b) setTimeout(function () { b.disabled = true; b.classList.add("is-loading"); }, 0); }); });
  window.addEventListener("pageshow", function () { all("form[data-once] button.is-loading").forEach(function (b) { b.disabled = false; b.classList.remove("is-loading"); }); });

  all("[data-toast]").forEach(function (t) { setTimeout(function () { t.remove(); }, t.querySelector(".act") ? 10000 : 4000); });

  all("[data-copy]").forEach(function (b) { b.addEventListener("click", function () {
    navigator.clipboard.writeText(document.querySelector("[data-snippet]").textContent).then(function () { b.textContent = "Copied"; b.classList.add("is-done"); }); }); });
  var check = document.querySelector("[data-check]");
  if (check) check.addEventListener("click", function () {
    var out = document.querySelector("[data-check-result]"), label = check.textContent;
    check.disabled = true; check.textContent = "Checking…";
    post("/app/install/check").then(function (d) {
      var box = el("div", "result " + (d.found ? "is-ok" : "is-no")), text = el("div", "", d.title);
      text.appendChild(el("small", "", d.detail)); box.appendChild(icon(d.found ? "check" : "alert")); box.appendChild(text);
      out.textContent = ""; out.appendChild(box);
      if (d.found && check.dataset.done) { var go = el("a", "btn btn-primary", "Finish setup"); go.href = check.dataset.done; check.replaceWith(go); }
    }).catch(function (e) { out.textContent = e.message; }).finally(function () { check.disabled = false; check.textContent = label === "Check installation" ? "Check again" : label; });
  });

  var chat = document.querySelector("[data-chat]");
  if (chat) {
    var log = chat.querySelector("[data-chat-body]"), form = chat.querySelector("[data-chat-form]"), box = form.querySelector("textarea");
    var start = log.innerHTML, side = document.querySelector("[data-passages]"), busy = false;
    var say = function (from, text) { var m = el("div", "msg from-" + from), b = el("div", "bubble", text);
      if (from === "bot") { var a = el("span", "avatar sm"); a.appendChild(icon("chat")); m.appendChild(a); }
      m.appendChild(b); log.appendChild(m); log.scrollTop = log.scrollHeight; return b; };
    var passages = function (list) {
      side.textContent = ""; var head = el("div", "head"); head.appendChild(el("span", "label-mono", "Closest passages in your policies · " + list.length)); side.appendChild(head);
      list.forEach(function (p) { var c = el("div", "chunk"), meta = el("span", "meta"); meta.appendChild(el("b", "", p.source)); c.appendChild(meta); c.appendChild(document.createTextNode(p.text)); side.appendChild(c); });
      var fix = el("a", "btn btn-outline btn-sm", "Fix a policy"); fix.href = "/app/knowledge"; side.appendChild(fix);
    };
    var send = function (q) {
      if (busy || !q.trim()) return; busy = true;
      var chips = log.querySelector("[data-chat-suggest]"); if (chips) chips.remove();
      all(".notice", log).forEach(function (n) { n.remove(); });
      say("shopper", q); var wait = say("bot", "…");
      post("/app/test/ask", { question: q }).then(function (d) {
        wait.textContent = d.answer;
        if (d.passages.length && side) { var show = el("button", "btn-link", "Show retrieved text"); show.type = "button";
          show.addEventListener("click", function () { side.hidden = !side.hidden; }); wait.appendChild(show);
          passages(d.passages); side.hidden = !!chat.closest(".wiz"); }
        var good = document.querySelector("[data-looks-good]"); if (good) good.classList.remove("is-disabled");
      }).catch(function (e) {
        wait.closest(".msg").remove(); var n = el("div", "notice"); n.appendChild(el("b", "", e.message + " "));
        var retry = el("button", "btn-link", "Retry"); retry.type = "button"; retry.addEventListener("click", function () { n.remove(); send(q); }); n.appendChild(retry); log.appendChild(n);
      }).finally(function () { busy = false; });
    };
    form.addEventListener("submit", function (e) { e.preventDefault(); send(box.value); box.value = ""; });
    box.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
    log.addEventListener("click", function (e) { var c = e.target.closest("[data-ask]"); if (c) send(c.dataset.ask); });
    all("[data-chat-new]").forEach(function (b) { b.addEventListener("click", function () { log.innerHTML = start; if (side) side.hidden = true; }); });
  }

  all("[data-match]").forEach(function (input) { input.addEventListener("input", function () {
    input.form.querySelector("[data-match-button]").disabled = input.value.trim() !== input.dataset.match; }); });
  all("[data-test]").forEach(function (button) { button.addEventListener("click", function () {
    var out = document.getElementById("test-result"); out.textContent = "Checking…";
    post("/app/connections/" + button.dataset.test + "/test").then(function (d) { out.textContent = (d.ok ? "Working. " : "Not working. ") + (d.detail || ""); })
      .catch(function (e) { out.textContent = e.message; }); }); });

  all("form[data-unsaved]").forEach(function (form) {
    var dirty = false, bar = form.querySelector("[data-bar]");
    form.addEventListener("input", function () { dirty = true; if (bar) bar.hidden = false; });
    form.addEventListener("submit", function () { dirty = false; });
    window.addEventListener("beforeunload", function (e) { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
  });
  var preview = document.querySelector("[data-preview]");
  if (preview) {
    var paint = function () {
      var hex = (document.getElementById("colour").value || "").replace("#", "");
      if (/^[0-9a-f]{6}$/i.test(hex)) preview.style.setProperty("--brand-colour", "#" + hex);
      preview.querySelector("[data-preview-name]").textContent = document.getElementById("name").value;
      preview.querySelector("[data-preview-text]").textContent = document.querySelector("[data-preview-greeting]").value;
      var pos = document.querySelector("input[name=position]:checked"); if (!pos) return;
      preview.classList.toggle("left", pos.value === "left");
      all("input[name=position]").forEach(function (r) { r.parentElement.classList.toggle("is-active", r.checked); });
    };
    preview.closest("form").addEventListener("input", paint);
  }
})();
