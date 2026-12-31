/* The contact form for a conversation that goes to the team. It only says what the server said.
   Set every value as text. */
window.resolvSteps = function (tenant, host) {
  var handoffKey = "resolv:" + tenant + ":handoff";  // the case whose contact was sent
  var open = null;  // the form now on screen
  var turn = 0;     // moves on with the conversation, so late replies are dropped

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

  // Where the team can reply. This is a way to reach the shopper, not proof of who they are.
  function handoff() {
    var id = host.caseId();
    if (!id || read(handoffKey) === id) return;
    var email = field("Your email", input("email", { autocomplete: "email", maxlength: 256 }),
                      "So the team can reach you. This doesn't verify an order.");
    var order = field("Order number (optional)", input("text", { maxlength: 64 }));
    var mine = turn;
    form([email, order], "Send to the team", function (go) {
      var address = email.input.value.trim(), number = order.input.value.trim();
      email.error(/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(address) ? "" : "Enter an email like name@example.com.");
      order.error(!number || /^[\w #./-]+$/.test(number) ? "" : "Use letters, numbers, spaces and # . / - only.");
      if (email.input.getAttribute("aria-invalid") === "true") return email.input.focus();
      if (order.input.getAttribute("aria-invalid") === "true") return order.input.focus();
      busy(go, "Sending…");
      post("/v1/customer/cases/" + encodeURIComponent(id) + "/handoff",
           { email: address, order_number: number || null }).then(function (result) {
        if (mine !== turn) return;
        if (result.status === 401) return host.expired();
        if (result.ok) {
          write(handoffKey, id);
          close();
          host.toTeam();
          notice(result.data.notification_status === "queued"
            ? "Your contact details are saved and an alert to the team is queued. Replies show here."
            : "Your contact details are saved. We couldn't email the team, but this chat is in their inbox.");
        } else if (result.status === 409) {
          close();
          notice(/resolved/.test(result.data.detail || "")
            ? "This conversation is already resolved. Send a new message if you still need help."
            : "Contact details were already sent for this conversation.");
        } else {
          busy(go);
          email.error("That didn't send. Check the details and try again.");
        }
      }).catch(function () {
        if (mine !== turn) return;
        busy(go);
        email.error("That didn't send. Check your connection and try again.");
      });
    }, [button("Not now", "btn btn-ghost btn-sm", close)]);
  }

  function reset() {
    turn++;
    open = null;
  }

  return { handoff: handoff, close: close, reset: reset };
};
