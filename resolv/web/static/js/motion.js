// Landing page motion that needs script. Same file in resolv/web/static/js.
(() => {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const menu = document.getElementById("top");
  const frost = () => menu.classList.toggle("is-scrolled", scrollY > 8);
  addEventListener("scroll", frost, { passive: true });
  frost();

  // Dashboard numbers count up once, the first time the panel is on screen. The page already holds the
  // real numbers, so without this script they simply stay put.
  const dash = document.querySelector(".dash");
  if (dash && window.gsap) {
    const numbers = [...dash.querySelectorAll(".kpis b, .funnel .r b")]
      .map(el => ({ el, text: el.textContent, end: Number(el.textContent.replace(/,/g, "")) }));
    const draw = share => numbers.forEach(({ el, text, end }) => {
      el.textContent = share === 1 ? text : Math.round(end * share).toLocaleString("en-US");
    });
    dash.style.fontVariantNumeric = "tabular-nums"; // equal-width digits, so nothing jitters
    draw(0);
    const count = { share: 0 };
    // Not ScrollTrigger: the page is wider than a phone screen, which throws off its scroll positions there.
    new IntersectionObserver((seen, watch) => {
      if (!seen.some(entry => entry.isIntersecting)) return;
      watch.disconnect();
      gsap.to(count, { share: 1, duration: 1.6, ease: "power2.out", onUpdate: () => draw(count.share) });
    }).observe(dash.querySelector(".kpis"));
  }
})();
