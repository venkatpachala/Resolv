/* Added to a shop with <script src=".../widget.js?tenant=ID" async></script>.
   It only places and sizes a frame. The chat itself runs inside the frame, on Resolv's own address. */
(function () {
  var script = document.currentScript;
  var source = script && script.src ? script.src : "";
  var url = new URL(source, window.location.href);
  var tenant = url.searchParams.get("tenant");
  if (!tenant || document.querySelector("iframe[data-resolv-widget]")) return;

  var frame = document.createElement("iframe");
  frame.src = url.origin + "/w/" + encodeURIComponent(tenant);
  frame.title = "Support chat";
  frame.setAttribute("data-resolv-widget", tenant);
  frame.style.cssText = "position:fixed;bottom:0;right:0;width:0;height:0;border:0;margin:0;" +
    "max-width:100vw;max-height:100%;background:transparent;color-scheme:normal;z-index:2147483000;visibility:hidden";

  var phone = window.matchMedia("(max-width: 480px)");
  var layout = null;

  function apply() {
    if (!layout) return;
    var full = layout.open && phone.matches;
    var width = layout.open ? "448px" : layout.nudge ? "340px" : "108px";
    var height = layout.open ? "800px" : "108px";
    frame.style.width = full ? "100%" : width;
    frame.style.height = full ? "100%" : height;
    frame.style.left = layout.position === "bottom_left" ? "0" : "auto";
    frame.style.right = layout.position === "bottom_left" ? "auto" : "0";
    frame.style.visibility = "visible";
    frame.contentWindow.postMessage({ source: "resolv-host", phone: phone.matches }, url.origin);
  }

  window.addEventListener("message", function (event) {
    if (event.origin !== url.origin || event.source !== frame.contentWindow) return;
    var data = event.data || {};
    if (data.source !== "resolv-widget") return;
    layout = data;
    apply();
  });
  if (phone.addEventListener) phone.addEventListener("change", apply);

  function add() { document.body.appendChild(frame); }
  if (document.body) add();
  else document.addEventListener("DOMContentLoaded", add);
})();
