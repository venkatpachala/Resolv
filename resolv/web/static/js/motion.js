// Landing page motion that needs script. Same file in resolv/web/static/js.
(() => {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const menu = document.getElementById("top");
  const frost = () => menu.classList.toggle("is-scrolled", scrollY > 8);
  addEventListener("scroll", frost, { passive: true });
  frost();

  // Statement: each word darkens as you scroll, then the line draws under "honest when they can't be".
  // Wide screens hold the statement still meanwhile; smaller ones play it as the heading scrolls by.
  const say = document.querySelector(".say");
  if (say && window.gsap && window.ScrollTrigger) {
    gsap.registerPlugin(ScrollTrigger);
    const splitWords = node => [...node.childNodes].forEach(child => {
      if (child.nodeType !== Node.TEXT_NODE) return splitWords(child);
      child.replaceWith(...child.textContent.split(/(\s+)/).filter(Boolean).map(part => {
        if (!part.trim()) return part;
        const word = document.createElement("span");
        word.className = "w";
        word.textContent = part;
        return word;
      }));
    });
    const heading = say.querySelector("h2");
    heading.querySelectorAll(":scope > span").forEach(splitWords);
    say.classList.add("is-live");
    const words = heading.querySelectorAll(".w");
    const promise = heading.querySelectorAll("u .w");
    const play = scrollTrigger => gsap.timeline({ defaults: { ease: "none" }, scrollTrigger: { scrub: .4, ...scrollTrigger } })
      .fromTo(words, { opacity: .16 }, { opacity: 1, duration: 1, stagger: .5 })
      .fromTo(promise, { "--draw": 0 }, { "--draw": 1, duration: .5, stagger: .5 });

    const wide = "(min-width: 1101px) and (min-height: 600px)";
    gsap.matchMedia().add({ pinned: wide, passing: `not all and ${wide}` }, ({ conditions }) => {
      if (!conditions.pinned) {
        play({ trigger: heading, start: "top 82%", end: "bottom 42%" });
        return;
      }
      say.classList.add("is-pinned");
      play({ trigger: say, start: "top 15%", end: "bottom bottom" })
        .fromTo(say.querySelector(".split p"), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 1.5 })
        .to({}, { duration: 1.5 }); // a moment to read it before the page moves on
      return () => say.classList.remove("is-pinned");
    });
  }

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
    // Plays once and is not tied to scroll position, so a plain observer is enough.
    new IntersectionObserver((seen, watch) => {
      if (!seen.some(entry => entry.isIntersecting)) return;
      watch.disconnect();
      gsap.to(count, { share: 1, duration: 1.6, ease: "power2.out", onUpdate: () => draw(count.share) });
    }).observe(dash.querySelector(".kpis"));
  }
})();
