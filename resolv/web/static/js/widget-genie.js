/* The macOS "genie" effect: the chat window pours into its button, and out of it again.
   The window is copied into thin horizontal strips, and each strip is squeezed and moved on its own,
   which is what bends the sides into a funnel. The real window stays hidden while the strips move. */
window.resolvGenie = function (panel, button, opening, done) {
  var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var box = panel.getBoundingClientRect();
  var icon = button.getBoundingClientRect();
  if (still || !window.requestAnimationFrame || !box.height) return done();

  var COUNT = 48, DURATION = 480, NECK = 16;
  var iconX = icon.left + icon.width / 2, iconY = icon.top + icon.height / 2;
  var reach = iconY - box.top;
  var height = box.height / COUNT;
  var scrolled = Array.prototype.map.call(panel.querySelectorAll(".w-body"), function (node) { return node.scrollTop; });
  var typed = Array.prototype.map.call(panel.querySelectorAll("textarea"), function (node) { return node.value; });

  var layer = document.createElement("div");
  layer.setAttribute("aria-hidden", "true");
  layer.setAttribute("inert", "");
  layer.className = "genie";
  var strips = [];
  for (var i = 0; i < COUNT; i++) {
    var strip = document.createElement("div");
    strip.style.cssText = "left:" + box.left + "px;top:" + (box.top + i * height) + "px;width:" + box.width +
      "px;height:" + (height + 2) + "px";
    var copy = panel.cloneNode(true);
    copy.removeAttribute("id");
    Array.prototype.forEach.call(copy.querySelectorAll("[id]"), function (node) { node.removeAttribute("id"); });
    copy.style.cssText = "visibility:visible;position:absolute;left:0;top:" + (-i * height) + "px;margin:0;width:" +
      box.width + "px;max-width:none;height:" + box.height + "px";
    strip.appendChild(copy);
    layer.appendChild(strip);
    strips.push(strip);
  }
  panel.parentNode.appendChild(layer);
  Array.prototype.forEach.call(layer.children, function (strip) {
    Array.prototype.forEach.call(strip.querySelectorAll(".w-body"), function (node, n) { node.scrollTop = scrolled[n]; });
    Array.prototype.forEach.call(strip.querySelectorAll("textarea"), function (node, n) { node.value = typed[n]; });
  });
  panel.style.visibility = "hidden";

  function clamp(v) { return Math.max(0, Math.min(1, v)); }
  function ease(v) { return v * v * (3 - 2 * v); }

  // away: 0 is the whole window, 1 is entirely inside the button.
  function draw(away) {
    var bend = ease(clamp(away / 0.45));
    var slide = clamp((away - 0.2) / 0.8);
    slide *= slide;

    // Where one horizontal line of the window is now, and how wide.
    function line(from) {
      var y = from + slide * reach;
      var k = bend * ease(clamp((y - box.top) / reach));
      return { y: Math.min(y, iconY), left: box.left + (iconX - NECK / 2 - box.left) * k,
               width: box.width + (NECK - box.width) * k };
    }

    strips.forEach(function (strip, i) {
      var from = box.top + i * height, tall = height + 2;
      var top = line(from), bottom = line(from + tall);
      if (bottom.y - top.y < 0.5) { strip.style.opacity = "0"; return; }
      // A slanted-sided shape (not just a squeezed rectangle), so neighbouring strips meet without steps.
      var ratio = top.width / bottom.width;
      var x = top.left - box.left, y = top.y - from;
      var matrix = [top.width / box.width, 0, 0, 0,
                    ((bottom.left - box.left) * ratio - x) / tall, ((bottom.y - from) * ratio - y) / tall, 0, (ratio - 1) / tall,
                    0, 0, 1, 0,
                    x, y, 0, 1];
      strip.style.opacity = "1";
      strip.style.transform = "matrix3d(" + matrix.join(",") + ")";
    });
  }

  var started = null;
  function step(now) {
    if (started === null) started = now;
    var t = clamp((now - started) / DURATION);
    draw(opening ? 1 - t : t);
    if (t < 1) return window.requestAnimationFrame(step);
    layer.remove();
    panel.style.visibility = "";
    done();
  }
  draw(opening ? 1 : 0);
  window.requestAnimationFrame(step);
};
