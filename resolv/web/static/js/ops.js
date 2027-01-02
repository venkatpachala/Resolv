/* The operations page. It talks to the ops endpoints with the ops cookie and that session's CSRF
   proof, keeps nothing in the browser, never retries by itself, and shows server text as text only. */
(function () {
  "use strict";
  var REASONS = [["merchant_request", "Merchant asked"], ["security_review", "Security review"],
    ["support_request", "Support request"], ["provider_pending", "Provider pending"],
    ["policy_review", "Policy review"], ["other", "Other"]];
  var proof = "";
  function el(id) { return document.getElementById(id); }

  function say(id, text, isError) {
    var node = el(id);
    node.textContent = text;
    if (node.getAttribute("role") === "status") node.classList.toggle("is-error", !!isError);
  }

  function call(method, url, body, headers) {
    var options = { method: method, cache: "no-store", credentials: "same-origin",
      headers: Object.assign({ Accept: "application/json" }, headers) };
    if (method !== "GET" && proof) options.headers["X-CSRF-Token"] = proof;
    if (body) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return window.fetch(url, options).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        if (response.ok) return data;
        var error = new Error(explain(response, data));
        error.status = response.status;
        throw error;
      });
    }, function () {
      var error = new Error("We couldn't reach the server. Check your connection. " +
        (method === "GET" ? "Try again." : "The action may or may not have been recorded."));
      error.status = 0;
      throw error;
    });
  }

  function explain(response, data) {
    var error = data.error || {};
    var wait = Number(response.headers.get("Retry-After")) || 0;
    if (error.code === "CSRF_FAILED") return "This page is out of date. Reload it and try again.";
    if (response.status === 429) return "Too many requests. Try again " + (wait ? "in " + wait + " seconds." : "later.");
    var message = typeof data.detail === "string" && data.detail
      ? data.detail.charAt(0).toUpperCase() + data.detail.slice(1) + "."
      : response.status === 422 ? "Check what you entered and try again."
      : "Something went wrong on our side. Try again.";
    if (wait) message += " Try again in " + wait + " seconds.";
    if ((response.status === 403 || response.status >= 500) && error.request_id) message += " Reference: " + error.request_id;
    return message;
  }

  /* ---------- session ---------- */
  function clearWork() {
    ["pause-msg", "decision-msg", "refund-msg"].forEach(function (id) { say(id, ""); });
    el("refunds").hidden = true;
    el("rows").textContent = "";
    el("timeline").textContent = "";
  }

  function signedOut(message) {
    proof = "";
    if (el("confirm").open) el("confirm").close();
    clearWork();
    ["pause", "decision"].forEach(function (id) { el(id).reset(); });
    el("brand").value = el("note").value = el("password").value = "";
    el("signed-in").hidden = el("who").hidden = true;
    el("signed-out").hidden = false;
    say("page-msg", message || "");
    el("user").focus();
  }

  function signedIn(session) {
    proof = session.csrf_token;
    el("actor").textContent = "Signed in as " + session.actor_id;
    el("signed-out").hidden = true;
    el("signed-in").hidden = el("who").hidden = false;
    say("page-msg", "");
  }

  function readSession() {
    return call("GET", "/v1/ops/session").then(signedIn);
  }

  // A 401 means the ops session ended; anything else stays beside the control that caused it.
  function failed(messageId) {
    return function (error) {
      if (error.status === 401) return signedOut("Your session ended. Log in again.");
      say(messageId, error.message, true);
    };
  }

  function busy(form, on) {
    Array.prototype.forEach.call(form.querySelectorAll("button"), function (button) { button.disabled = on; });
  }

  el("login").addEventListener("submit", function (event) {
    event.preventDefault();
    var form = event.target;
    say("login-msg", "");
    busy(form, true);
    call("POST", "/v1/ops/login", { username: el("user").value, password: el("password").value })
      .then(function () {
        el("password").value = "";
        return readSession().then(function () { el("brand").focus(); });
      })
      .catch(function (error) {
        el("password").value = "";
        say("login-msg", error.message, true);
      })
      .then(function () { busy(form, false); });
  });

  el("logout").addEventListener("click", function () {
    el("logout").disabled = true;
    call("POST", "/v1/ops/logout")
      .then(function () { signedOut("You're logged out."); })
      .catch(function (error) {
        if (error.status === 401) return signedOut("You're logged out.");
        say("page-msg", "You are still logged in. " + error.message, true);
      })
      .then(function () { el("logout").disabled = false; });
  });

  /* ---------- actions ---------- */
  function brand(messageId) {
    var value = el("brand").value.trim();
    if (!value) {
      say(messageId, "Enter a brand ID first.", true);
      el("brand").focus();
    }
    return value;
  }

  // Resolves true only when the person presses the named button. Escape and Cancel mean no.
  function ask(title, text, action) {
    var dialog = el("confirm");
    el("confirm-title").textContent = title;
    el("confirm-text").textContent = text;
    el("confirm-yes").textContent = action;
    return new Promise(function (done) {
      dialog.returnValue = "";
      dialog.addEventListener("close", function () { done(dialog.returnValue === "yes"); }, { once: true });
      dialog.showModal();
    });
  }
  el("confirm-no").addEventListener("click", function () { el("confirm").close(); });
  el("confirm-yes").addEventListener("click", function () { el("confirm").close("yes"); });

  ["pause-reason", "decision-reason"].forEach(function (id) {
    el(id).add(new Option("Choose…", ""));
    REASONS.forEach(function (reason) { el(id).add(new Option(reason[1], reason[0])); });
  });

  el("brand").addEventListener("input", clearWork);

  el("pause").addEventListener("submit", function (event) {
    event.preventDefault();
    var form = event.target;
    var pausing = !event.submitter || event.submitter.value === "pause";
    var id = brand("pause-msg");
    if (!id) return;
    var reason = el("pause-reason").value;
    say("pause-msg", "");
    ask((pausing ? "Pause " : "Resume ") + id + "?",
      pausing ? "The assistant stops for this brand until operations resumes it."
        : "This lifts the operations pause. A pause set by the merchant stays.",
      pausing ? "Pause brand" : "Resume brand").then(function (yes) {
      if (!yes) return;
      busy(form, true);
      call("POST", "/v1/ops/brands/" + encodeURIComponent(id) + "/pause", { paused: pausing, reason: reason })
        .then(function (result) {
          if (el("brand").value.trim() !== id) return;
          say("pause-msg", pausing ? id + " is paused."
            : result.paused ? "Operations pause lifted. " + id + " is still paused by the merchant."
            : id + " is no longer paused.");
        })
        .catch(failed("pause-msg"))
        .then(function () { busy(form, false); });
    });
  });

  el("decision").addEventListener("submit", function (event) {
    event.preventDefault();
    var form = event.target;
    var id = brand("decision-msg");
    if (!id) return;
    var request = el("request").value.trim();
    var status = el("decision-status").value;
    var reason = el("decision-reason").value;
    var checklist = {};
    var complete = true;
    Array.prototype.forEach.call(el("checklist").querySelectorAll("input"), function (box) {
      checklist[box.name] = box.checked;
      complete = complete && box.checked;
    });
    if (!request) return say("decision-msg", "Enter the request ID.", true);
    if (status === "APPROVED" && !complete) return say("decision-msg", "Tick all three checks to approve.", true);
    say("decision-msg", "");
    var word = { APPROVED: "Approve", DECLINED: "Decline", CANCELLED: "Cancel" }[status];
    ask(word + " this request?", "Brand " + id + ". A recorded decision can't be changed.", "Record decision").then(function (yes) {
      if (!yes) return;
      busy(form, true);
      call("POST", "/v1/ops/order-check-requests/" + encodeURIComponent(request) + "/decision",
        { status: status, reason: reason, checklist: checklist }, { "X-Ops-Tenant": id })
        .then(function (result) {
          if (el("brand").value.trim() !== id) return;
          say("decision-msg", "Recorded: " + result.status.toLowerCase() +
            ". Order checks stay off until the provider is qualified.");
        })
        .catch(failed("decision-msg"))
        .then(function () { busy(form, false); });
    });
  });

  /* ---------- refunds ---------- */
  // These are staff endpoints. A server that refuses the ops session there has not ended it.
  function refundFailed(error) {
    if (error.status !== 401 && error.status !== 403) return say("refund-msg", error.message, true);
    return readSession().then(function () {
      el("refunds").hidden = true;
      say("refund-msg", "This server doesn't let an operations session handle refunds. A merchant supervisor can.", true);
    }).catch(failed("refund-msg"));
  }

  function cell(row, value) {
    var node = row.insertCell();
    node.textContent = value === null || value === undefined ? "" : String(value);
    return node;
  }

  function loadRefunds() {
    var id = brand("refund-msg");
    if (!id) return Promise.resolve();
    return call("GET", "/v1/approvals?status=pending", null, { "X-Tenant-Id": id }).then(function (data) {
      if (el("brand").value.trim() !== id) return;
      var rows = el("rows");
      rows.textContent = "";
      el("timeline").textContent = "";
      (data.approvals || []).forEach(function (item) {
        var row = rows.insertRow();
        [item.amount, item.order_id, item.reason, item.policy_version, item.photos_received ? "yes" : "no"]
          .forEach(function (value) { cell(row, value); });
        var actions = document.createElement("div");
        actions.className = "actions";
        [["Approve", "approve"], ["Reject", "reject"], ["History", ""]].forEach(function (pair) {
          var button = document.createElement("button");
          button.type = "button";
          button.className = "btn btn-outline btn-sm";
          button.textContent = pair[0];
          button.addEventListener("click", function () {
            if (pair[1]) decide(id, item, pair[1]);
            else history(id, item.case_id);
          });
          actions.appendChild(button);
        });
        row.insertCell().appendChild(actions);
      });
      el("refunds").hidden = !rows.rows.length;
      if (!rows.rows.length) say("refund-msg", "No pending refunds for " + id + ".");
    }).catch(refundFailed);
  }

  function decide(id, item, action) {
    var note = el("note").value.trim();
    if (action === "reject" && !note) {
      el("note").focus();
      return say("refund-msg", "Write a note before rejecting.", true);
    }
    var word = action === "approve" ? "Approve" : "Reject";
    ask(word + " this refund?", "Brand " + id + ", order " + item.order_id + ", amount " + item.amount + ".", word + " refund")
      .then(function (yes) {
        if (!yes) return;
        var buttons = el("rows").querySelectorAll("button");
        Array.prototype.forEach.call(buttons, function (button) { button.disabled = true; });
        call("POST", "/v1/approvals/" + encodeURIComponent(item.task_id || item.id) + "/" + action,
          { note: note }, { "X-Tenant-Id": id })
          .then(function (result) {
            return loadRefunds().then(function () { say("refund-msg", "Result: " + (result.workflow_status || "updated") + "."); });
          })
          .catch(refundFailed)
          .then(function () {
            Array.prototype.forEach.call(buttons, function (button) { button.disabled = false; });
          });
      });
  }

  function history(id, caseId) {
    call("GET", "/v1/cases/" + encodeURIComponent(caseId) + "/timeline", null, { "X-Tenant-Id": id }).then(function (data) {
      el("timeline").textContent = (data.items || []).map(function (entry) {
        var detail = entry.data || {};
        if (entry.kind === "message") return "message " + (detail.role || "") + " " + (detail.text || "");
        if (entry.kind === "step") return "step " + (detail.step_name || entry.title) + " " + (detail.status || "") + " attempt " + (detail.attempt != null ? detail.attempt : "");
        return entry.kind + " " + (entry.title || "");
      }).join("\n");
    }).catch(refundFailed);
  }

  el("load-refunds").addEventListener("click", function () {
    say("refund-msg", "");
    el("load-refunds").disabled = true;
    loadRefunds().then(function () { el("load-refunds").disabled = false; });
  });

  readSession().catch(function (error) {
    signedOut(error.status === 401 ? "" : error.message);
  });
})();
