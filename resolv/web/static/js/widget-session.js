/* The shopper's session: who this visitor is, for twelve hours.
   The key itself sits in a cookie the server sets, which page scripts cannot read. Nothing here ever
   reads, stores or logs it; all that is remembered is when the session ends. */
window.resolvSession = function (tenant) {
  var opening = "/w/" + encodeURIComponent(tenant) + "/session";
  var flag = "resolv:" + tenant + ":session-until";
  var pending = null;

  function ends() {
    try { return window.localStorage.getItem(flag); } catch (e) { return null; }
  }
  function keep(info) {
    try { window.localStorage.setItem(flag, info.expires_at); } catch (e) { /* storage blocked */ }
    return info;
  }
  function failure(kind) {
    var error = new Error(kind);
    error.kind = kind;
    return error;
  }
  function request(address, options) {
    if (window.AbortSignal && window.AbortSignal.timeout) options.signal = window.AbortSignal.timeout(15000);
    return window.fetch(address, options).catch(function () { throw failure("network"); });
  }

  // The session this browser already has for this shop, or null.
  function current() {
    return request("/v1/customer/session", { cache: "no-store" }).then(function (response) {
      if (response.status === 401) return null;
      if (!response.ok) throw failure("server");
      return response.json().then(function (info) { return info.tenant_id === tenant ? info : null; });
    });
  }

  function create() {
    return request(opening, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Resolv-Widget": "1" },
      body: JSON.stringify({ customer_ref: "widget" })  // asked for by the server, which ignores it
    }).then(function (response) {
      if (response.status === 404) throw failure("unavailable");
      if (response.status === 429) throw failure("busy");
      if (!response.ok) throw failure("server");
      return current().then(function (info) {
        if (!info) throw failure("blocked");  // made, but the browser did not keep the cookie
        return keep(info);
      });
    });
  }

  // One piece of work at a time, here and across tabs, so a shopper never ends up with two sessions.
  function once(work) {
    if (!pending) {
      var locks = window.navigator.locks;
      var run = locks ? locks.request("resolv-session:" + tenant, work) : work();
      pending = run.then(function (info) { pending = null; return info; },
                         function (error) { pending = null; throw error; });
    }
    return pending;
  }

  return {
    // Carry on with the session there is, or open one. Never silently replaces one that has ended.
    ensure: function () {
      return once(function () {
        return current().then(function (info) {
          if (info) return keep(info);
          if (ends()) throw failure("expired");
          return create();
        });
      });
    },
    // A new conversation, only when the shopper asks for it.
    start: function () { return once(create); }
  };
};
