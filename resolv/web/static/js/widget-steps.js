/* The contact form for a conversation that goes to the team. It only says what the server said.
   Set every value as text. */
window.resolvSteps = function (tenant, host) {
  var handoffKey = "resolv:" + tenant + ":handoff";  // the case whose contact was sent
  var open = null;  // the form now on screen
  var turn = 0;     // moves on with the conversation, so late replies are dropped
  var saved = null;    // the case whose contact was sent, kept here too in case storage is blocked
  var sending = null;  // the submission still out: {id} of its case. Only that submission clears it.
  var verified = null; // the case whose order was verified in this window

  function read(name) {
    try { return window.localStorage.getItem(name); } catch (e) { return null; }
  }
  function write(name, value) {
    try { window.localStorage.setItem(name, value); } catch (e) { /* storage blocked */ }
  }
  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function button(label, className, run) {
    var node = element("button", className, label);
    node.type = "button";
    if (run) node.addEventListener("click", run);
    return node;
  }
  function close() {
    if (open) open.remove();
    open = null;
  }
  function show(node) {
    close();
    open = host.add(node);
    host.toEnd();
    return node;
  }
  function notice(text) {
    var row = element("div", "notice");
    row.setAttribute("role", "status");
    row.appendChild(element("span", "", text));
    host.add(row);
    host.toEnd();
    return row;
  }
  function post(url, body) {
    return window.fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Resolv-Widget": "1" },
      body: JSON.stringify(body)
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        return { status: response.status, ok: response.ok, data: data };
      });
    });
  }

  function field(label, input, hint) {
    var wrap = element("label", "field");
    wrap.appendChild(element("span", "field-label", label));
    input.classList.add("control");
    wrap.appendChild(input);
    var message = element("span", "field-msg", hint || "");
    message.setAttribute("aria-live", "polite");
    wrap.appendChild(message);
    return {
      node: wrap,
      input: input,
      error: function (text) {
        wrap.classList.toggle("is-error", !!text);
        input.setAttribute("aria-invalid", String(!!text));
        message.textContent = text || hint || "";
      }
    };
  }
  function input(type, attributes) {
    var node = document.createElement("input");
    node.type = type;
    Object.keys(attributes || {}).forEach(function (name) { node.setAttribute(name, attributes[name]); });
    return node;
  }
  // A small form in the conversation. submit() gets the send button, which it disables while waiting.
  function form(fields, send, submit, extra) {
    var node = element("form", "inline-form");
    node.noValidate = true;
    fields.forEach(function (part) { node.appendChild(part.node); });
    var row = element("div", "btn-row");
    var go = element("button", "btn btn-primary btn-sm", send);
    go.type = "submit";
    row.appendChild(go);
    (extra || []).forEach(function (other) { row.appendChild(other); });
    node.appendChild(row);
    node.addEventListener("submit", function (event) {
      event.preventDefault();
      if (!go.disabled) submit(go);
    });
    return show(node);
  }
  function busy(go, label) {
    go.disabled = !!label;
    if (label) {
      go.dataset.label = go.textContent;
      go.textContent = label;
    } else go.textContent = go.dataset.label || go.textContent;
  }

  function done(id) {
    return saved === id || read(handoffKey) === id;
  }
  function record(id) {
    saved = id;
    write(handoffKey, id);
  }
  function chips(list) {
    var row = element("div", "followups");
    list.forEach(function (item) { row.appendChild(button(item[0], "chip is-strong", item[1])); });
    show(row);
  }
  // After the contact details: a photo, and order verification where the server offers it.
  function extras(id, photoLabel) {
    var list = [[photoLabel, photo]];
    var done = verified === id || read("resolv:" + tenant + ":verified") === id;
    if (document.body.getAttribute("data-verify") === "on" && !done) list.push(["Verify your order", verify]);
    chips(list);
  }
  // A way back to the form for a conversation with the team: contact details first, then a photo.
  function offer() {
    var id = host.caseId();
    if (!id || open || (sending && sending.id === id)) return;
    if (done(id)) extras(id, "Add a photo");
    else chips([["Leave your contact details", handoff]]);
  }

  // One PNG or JPEG for the conversation with the team. The server checks the file again.
  function photo() {
    var id = host.caseId();
    if (!id) return;
    var picked = field("Photo", input("file", { accept: "image/png,image/jpeg" }), "PNG or JPEG, up to 5 MB.");
    var mine = turn;
    var node = form([picked], "Send photo", function (go) {
      var file = picked.input.files[0];
      picked.error(!file ? "Choose a photo first."
        : file.type !== "image/png" && file.type !== "image/jpeg" ? "Only PNG and JPEG photos can be sent."
        : file.size > 5 * 1024 * 1024 ? "That photo is over 5 MB. Choose a smaller one." : "");
      if (picked.input.getAttribute("aria-invalid") === "true") return picked.input.focus();
      busy(go, "Sending…");
      var body = new window.FormData();
      body.append("file", file);
      window.fetch("/v1/customer/cases/" + encodeURIComponent(id) + "/evidence",
        { method: "POST", headers: { "X-Resolv-Widget": "1" }, body: body })
        .then(function (response) {
          return response.json().catch(function () { return {}; }).then(function (data) {
            if (mine !== turn) return;
            if (response.status === 401) return host.expired();
            if (response.ok) {
              if (open === node) close();
              // No screen in the team's inbox shows photos yet, so don't let the shopper rely on one.
              notice("Photo saved with this conversation. The team can't see it in their inbox yet, so describe the problem in a message too.");
              return extras(id, "Add another photo");
            }
            busy(go);
            if (response.status === 403 || response.status === 404) {
              if (open === node) close();
              return notice("This conversation isn't available any more. Send a new message to start again.");
            }
            picked.error(/five attachments/.test(data.detail || "") ? "This conversation already has five photos."
              : "That photo didn't send. Try another one.");
          });
        }).catch(function () {
          if (mine !== turn) return;
          busy(go);
          picked.error("That photo didn't send. Check your connection and try again.");
        });
    }, [button("Not now", "btn btn-ghost btn-sm", function () { close(); offer(); })]);
  }

  // A code sent to the order's own email. The server never says whether the order exists.
  function verify() {
    var id = host.caseId();
    if (!id) return;
    var mine = turn;
    var later = function () { return button("Not now", "btn btn-ghost btn-sm", function () { close(); offer(); }); };
    function gone(node) {
      if (open === node) close();
      notice("This conversation isn't available any more. Send a new message to start again.");
    }
    // Refusals the shopper can't fix here: say so once and leave the other choices.
    function closed(node, status) {
      if (open === node) close();
      notice(status === 429 ? "Too many codes were requested. Try again in an hour."
        : "Order verification isn't available right now. The team can still help you here.");
      offer();
    }
    function ask() {
      var order = field("Order number", input("text", { maxlength: 64, autocomplete: "off" }),
                        "We send a code to the email on that order.");
      var node = form([order], "Send code", function (go) {
        var number = order.input.value.trim();
        order.error(!number ? "Enter the order number." : "");
        if (!number) return order.input.focus();
        busy(go, "Sending…");
        post("/v1/customer/verification", { case_id: id, order_id: number }).then(function (result) {
          if (mine !== turn) return;
          if (result.status === 401) return host.expired();
          if (result.ok) {
            if (open !== node) return;
            return code(result.data.challenge_id, result.data.message);
          }
          busy(go);
          if (result.status === 403 || result.status === 404) return gone(node);
          if (result.status === 409 || result.status === 429 || result.status === 503) return closed(node, result.status);
          order.error("That didn't send. Check the order number and try again.");
        }).catch(function () {
          if (mine !== turn) return;
          busy(go);
          order.error("That didn't send. Check your connection and try again.");
        });
      }, [later()]);
    }
    function code(challenge, message) {
      var digits = field("6-digit code", input("text", { maxlength: 6, inputmode: "numeric", autocomplete: "one-time-code" }),
                         String(message || "") + " It expires in 10 minutes.");
      var node = form([digits], "Confirm", function (go) {
        var value = digits.input.value.trim();
        digits.error(/^\d{6}$/.test(value) ? "" : "Enter the 6 digits from the email.");
        if (!/^\d{6}$/.test(value)) return digits.input.focus();
        busy(go, "Checking…");
        post("/v1/customer/verification/" + encodeURIComponent(challenge), { code: value }).then(function (result) {
          if (mine !== turn) return;
          if (result.status === 401) return host.expired();
          if (result.ok) {
            verified = id;
            write("resolv:" + tenant + ":verified", id);
            if (open === node) close();
            notice("Your order is verified for this conversation.");
            return offer();
          }
          busy(go);
          if (result.status === 403 || result.status === 404) return gone(node);
          if (result.status === 429 || result.status === 503) return closed(node, result.status);
          digits.error("That code is wrong or has expired.");
        }).catch(function () {
          if (mine !== turn) return;
          busy(go);
          digits.error("That didn't go through. Check your connection and try again.");
        });
      }, [button("Use another order", "btn btn-ghost btn-sm", ask), later()]);
    }
    ask();
  }

  // Where the team can reply. This is a way to reach the shopper, not proof of who they are.
  function handoff() {
    var id = host.caseId();
    if (!id || done(id) || (sending && sending.id === id) || (open && open.dataset.contact === id)) return;
    var email = field("Your email", input("email", { autocomplete: "email", maxlength: 256 }),
                      "So the team can reach you. This doesn't verify an order.");
    var order = field("Order number (optional)", input("text", { maxlength: 64 }));
    var mine = turn;
    var node = form([email, order], "Send to the team", function (go) {
      var address = email.input.value.trim(), number = order.input.value.trim();
      email.error(/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(address) ? "" : "Enter an email like name@example.com.");
      order.error(!number || /^[\w #./-]+$/.test(number) ? "" : "Use letters, numbers, spaces and # . / - only.");
      if (email.input.getAttribute("aria-invalid") === "true") return email.input.focus();
      if (order.input.getAttribute("aria-invalid") === "true") return order.input.focus();
      busy(go, "Sending…");
      var request = sending = { id: id };
      // The shopper may have closed the form or moved on inside this conversation: say so and offer it again.
      function failed(text) {
        if (open === node) {
          busy(go);
          email.error(text);
        } else {
          notice("Your contact details didn't send.");
          offer();
        }
      }
      post("/v1/customer/cases/" + encodeURIComponent(id) + "/handoff",
           { email: address, order_number: number || null }).then(function (result) {
        if (sending === request) sending = null;
        if (mine !== turn) return;
        if (result.status === 401) return host.expired();
        if (result.ok) {
          record(id);
          if (open === node) close();
          host.toTeam();
          notice(result.data.notification_status === "queued"
            ? "Your contact details are saved. An alert to the team is queued, not yet delivered. Replies show here."
            : "Your contact details are saved. We couldn't email the team, but this chat is in their inbox.");
          offer();
        } else if (result.status === 409) {
          var over = /resolved/.test(result.data.detail || "");
          if (!over) record(id);
          if (open === node) close();
          notice(over ? "This conversation is already resolved. Send a new message if you still need help."
            : "Contact details were already sent for this conversation.");
        } else if (result.status === 403 || result.status === 404) {
          if (open === node) close();
          notice("This conversation isn't available any more. Send a new message to start again.");
        } else {
          failed("That didn't send. Check the details and try again.");
        }
      }).catch(function () {
        if (sending === request) sending = null;
        if (mine !== turn) return;
        failed("That didn't send. Check your connection and try again.");
      });
    }, [button("Not now", "btn btn-ghost btn-sm", function () { close(); offer(); })]);
    node.dataset.contact = id;
  }

  function reset() {
    turn++;
    open = null;
  }

  return { handoff: handoff, offer: offer, close: close, reset: reset };
};
