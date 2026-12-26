/* Knowledge pages: wait for an import, stop double submits, ask before deleting. */
(function () {
  var reading = document.querySelector("[data-import]");
  if (reading) {
    var id = reading.dataset.import;
    var ask = function () {
      fetch("/app/knowledge/import/" + id, { headers: { accept: "application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (d) { if (d.status === "reading") setTimeout(ask, 1500); else location.replace("/app/knowledge/review/" + id); })
        .catch(function () { setTimeout(ask, 4000); });
    };
    setTimeout(ask, 1200);
  }
  document.querySelectorAll("form[data-once]").forEach(function (form) {
    form.addEventListener("submit", function () {
      var b = form.querySelector("button[type=submit]");
      setTimeout(function () { b.disabled = true; }, 0);
    });
  });
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("form[data-once] button[type=submit]").forEach(function (b) { b.disabled = false; });
  });
  document.querySelectorAll("[data-confirm]").forEach(function (b) {
    b.addEventListener("click", function (e) { if (!confirm(b.dataset.confirm)) e.preventDefault(); });
  });
  /* Picking an answer clears the typed one, and typing clears the pick, so only one is ever sent. */
  document.querySelectorAll(".k-rule.is-conflict").forEach(function (rule) {
    var typed = rule.querySelector("input.control"), picks = rule.querySelectorAll("input[type=radio]");
    picks.forEach(function (p) { p.addEventListener("change", function () { typed.value = ""; }); });
    typed.addEventListener("input", function () { picks.forEach(function (p) { p.checked = false; }); });
  });
})();
