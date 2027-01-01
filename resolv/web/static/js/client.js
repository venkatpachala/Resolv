/* The console's one way to call the API: the CSRF proof, an expired session, the server's error
   envelope and Retry-After are handled here. It never retries by itself and stores nothing. */
window.resolvApi = (function () {
  var leaving = false;
  function proof() {
    var meta = document.querySelector('meta[name="csrf"]');
    return meta ? meta.content : "";
  }
  function problem(status, message, retryAfter) {
    var error = new Error(message);
    error.status = status;
    error.retryAfter = retryAfter || 0;
    return error;
  }
  function explain(status, data, wait) {
    var code = data.error && data.error.code;
    if (code === "CSRF_FAILED") return "This page is out of date. Reload it and try again.";
    if (status === 429) return "Too many requests. Try again in " + (wait || 60) + " seconds.";
    if (typeof data.detail === "string") return data.detail.charAt(0).toUpperCase() + data.detail.slice(1) + ".";
    if (data.error && typeof data.error.message === "string") return data.error.message;
    if (status === 422) return "Check what you entered and try again.";
    return "Something went wrong on our side. Try again.";
  }
  return function (method, url, body, headers) {
    var options = { method: method, headers: Object.assign({ Accept: "application/json" }, headers), cache: "no-store" };
    if (method !== "GET") options.headers["X-CSRF-Token"] = proof();
    if (body !== undefined && body !== null) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return window.fetch(url, options).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        if (response.ok) return data;
        if (response.status === 401) {
          if (!leaving) {
            leaving = true;
            window.location.assign("/login?expired=1&next=" + encodeURIComponent(window.location.pathname));
          }
          throw problem(401, "Your session ended. Log in again.");
        }
        var wait = Number(response.headers.get("Retry-After")) || 0;
        var message = explain(response.status, data, wait);
        // For a refusal or a fault on our side, name the server's reference so support can find it.
        var reference = (response.status === 403 || response.status >= 500) && data.error && data.error.request_id;
        throw problem(response.status, reference ? message + " Reference: " + reference : message, wait);
      });
    }, function () {
      throw problem(0, "We couldn't reach the server. Check your connection and try again.");
    });
  };
})();
