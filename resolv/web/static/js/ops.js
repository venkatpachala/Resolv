/* The operations page. It talks to the ops endpoints with the ops cookie and that session's CSRF
   proof, keeps nothing in the browser, never retries by itself, and shows server text as text only. */
(function () {
  "use strict";
  var REASONS = [["merchant_request", "Merchant asked"], ["security_review", "Security review"],
    ["support_request", "Support request"], ["provider_pending", "Provider pending"],
    ["policy_review", "Policy review"], ["other", "Other"]];
  var proof = "";
  var view = 0;  // moves on when the brand or session changes, so late answers are dropped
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
    view++;
    ["pause-msg", "decision-msg"].forEach(function (id) { say(id, ""); });
  }

  function signedOut(message) {
    proof = "";
    if (el("confirm").open) el("confirm").close();
    clearWork();
    ["pause", "decision"].forEach(function (id) { el(id).reset(); });
    el("brand").value = el("password").value = "";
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
  // An answer for a brand that is no longer on screen says nothing.
  function failed(messageId, asked) {
    return function (error) {
      if (error.status === 401) return signedOut("Your session ended. Log in again.");
      if (asked === view) say(messageId, error.message, true);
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
    var asked = view;
    say("pause-msg", "");
    ask((pausing ? "Pause " : "Resume ") + id + "?",
      pausing ? "The assistant stops for this brand until operations resumes it."
        : "This lifts the operations pause. A pause set by the merchant stays.",
      pausing ? "Pause brand" : "Resume brand").then(function (yes) {
      if (!yes) return;
      busy(form, true);
      call("POST", "/v1/ops/brands/" + encodeURIComponent(id) + "/pause", { paused: pausing, reason: reason })
        .then(function (result) {
          if (asked !== view) return;
          say("pause-msg", pausing ? id + " is paused."
            : result.paused ? "Operations pause lifted. " + id + " is still paused by the merchant."
            : id + " is no longer paused.");
        })
        .catch(failed("pause-msg", asked))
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
    var asked = view;
    say("decision-msg", "");
    var word = { APPROVED: "Approve", DECLINED: "Decline", CANCELLED: "Cancel" }[status];
    ask(word + " this request?", "Brand " + id + ". A recorded decision can't be changed.", "Record decision").then(function (yes) {
      if (!yes) return;
      busy(form, true);
      call("POST", "/v1/ops/order-check-requests/" + encodeURIComponent(request) + "/decision",
        { status: status, reason: reason, checklist: checklist }, { "X-Ops-Tenant": id })
        .then(function (result) {
          if (asked !== view) return;
          say("decision-msg", "Recorded: " + result.status.toLowerCase() +
            ". Order checks stay off until the provider is qualified.");
        })
        .catch(failed("decision-msg", asked))
        .then(function () { busy(form, false); });
    });
  });

  readSession().catch(function (error) {
    signedOut(error.status === 401 ? "" : error.message);
  });
})();
