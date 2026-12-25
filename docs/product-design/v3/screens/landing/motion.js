// Landing page motion that needs script. Same file in resolv/web/static/js.
(() => {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const menu = document.getElementById("top");
  const frost = () => menu.classList.toggle("is-scrolled", scrollY > 8);
  addEventListener("scroll", frost, { passive: true });
  frost();

  // Wraps every word under a node in <span class="w">, keeping the spaces between them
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

  if (window.gsap && window.ScrollTrigger) gsap.registerPlugin(ScrollTrigger);

  // Chat story: the question and the reply are there on arrival. The order code types itself in, the order opens, then the photo flies onto the team's case.
  const story = document.querySelector(".story");
  if (story && window.gsap && window.ScrollTrigger) {
    const roomy = "(min-width: 1101px) and (min-height: 640px)";
    // Smaller screens: no pinning. Each card plays its own part as it scrolls by.
    gsap.matchMedia().add(`not all and ${roomy}`, () => {
      document.querySelectorAll(".duo .shot").forEach(shot => {
        gsap.timeline({ defaults: { duration: 1, ease: "power2.out" }, scrollTrigger: { trigger: shot, start: "top 80%", end: "bottom 75%", scrub: .4 } })
          .from(shot.children, { opacity: 0, y: 24, stagger: .7 })
          .from(shot.querySelectorAll(".code6 i, .thumbs i"), { opacity: 0, scale: .6, duration: .5, stagger: .3 }, 1.6);
      });
    });
    gsap.matchMedia().add(roomy, () => {
      story.classList.add("is-pinned");
      const all = selector => [...story.querySelectorAll(selector)];
      const [stage, talk, view, run, teamCase, slot, fly, tick] =
        [".story-stage", ".talk", ".talk-view", ".talk-run", ".case", ".slot", ".fly", ".tick"].map(s => story.querySelector(s));
      const [, , order, photo, thanks] = all(".m");
      const picture = photo.querySelector(".ph");
      const [helpStep, photoStep] = all(".st");

      // Layout position inside the stage, before any transform
      const at = el => {
        let x = 0, y = 0;
        for (let e = el; e && e !== stage; e = e.offsetParent) { x += e.offsetLeft + e.clientLeft; y += e.offsetTop + e.clientTop; }
        return { x, y };
      };
      const centred = () => (stage.offsetWidth - talk.offsetWidth) / 2 - talk.offsetLeft;
      const follow = message => () => Math.min(0, view.clientHeight - (message.offsetTop + message.offsetHeight) - 18);

      const tl = gsap.timeline({
        defaults: { duration: 1, ease: "power2.out" },
        scrollTrigger: { trigger: story, start: "top 15%", end: "bottom bottom", scrub: .8, invalidateOnRefresh: true },
      });
      const say = (message, when) => tl
        .fromTo(message, { opacity: 0, y: 24 }, { opacity: 1, y: 0 }, when)
        .to(run, { y: follow(message) }, "<");

      tl.set(talk, { x: centred }, 0);
      all(".code6 i").forEach((cell, i) => {
        const [digit, ring, when] = [cell.querySelector("b"), cell.querySelector("s"), i * .5];
        tl.fromTo(ring, { opacity: 0 }, { opacity: 1, duration: .1 }, when)
          .fromTo(digit, { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: .3 }, when + .2)
          .to(ring, { opacity: 0, duration: .1 }, when + .5);
      });
      tl.fromTo(all(".code6 u"), { opacity: 0 }, { opacity: 1, duration: .4, stagger: .08 }, 3.4);
      say(order, 4.2);
      tl.to(helpStep, { opacity: .35 }, 6).fromTo(photoStep, { opacity: .35 }, { opacity: 1 }, 6);
      say(photo, 6.2);
      tl.to(talk, { x: 0, ease: "power2.inOut", duration: 1.4 }, 7.6)
        .fromTo(teamCase, { opacity: 0, x: 60 }, { opacity: 1, x: 0, duration: 1.4 }, 8)
        .set(fly, { opacity: 1 }, 9.6)
        .fromTo(fly,
          { x: () => at(picture).x, y: () => at(picture).y + follow(photo)(), scale: 1 },
          { x: () => at(slot).x - 1, scale: () => slot.offsetWidth / picture.offsetWidth, duration: 1.8, ease: "power1.inOut", immediateRender: false }, 9.6)
        .to(fly, { y: () => at(slot).y - 1, duration: 1.8, ease: "back.inOut(1.4)" }, 9.6)
        .fromTo(tick, { opacity: 0, y: 8 }, { opacity: 1, y: 0, duration: .6 }, 11.4);
      say(thanks, 11.8);
      tl.to({}, { duration: 1.4 }); // a moment to read it before the page moves on
      const end = tl.duration();
      const fill = (step, from, to) => tl.fromTo(step.querySelector(".bar i"), { scaleX: 0 }, { scaleX: 1, duration: to - from, ease: "none" }, from);
      fill(helpStep, 0, 6);
      fill(photoStep, 6, end);
      gsap.set(fly, { opacity: 0 });
      return () => story.classList.remove("is-pinned");
    });
  }

  // The next three hold still while they play on wide screens. SLOW lets the scene glide after the wheel,
  // so one quick flick cannot rush the ticks.
  const ROOMY = "(min-width: 1101px) and (min-height: 640px)";
  const SLOW = 1.2;

  // Policy sheet: the answer writes itself, and each policy line it relies on lights up as it is used
  const policy = document.querySelector(".policy");
  if (policy && window.gsap && window.ScrollTrigger) {
    const track = policy.closest(".wide-track");
    const answer = track.querySelector(".shot");
    const lines = [...policy.querySelectorAll("li")];
    const used = lines.filter(line => line.classList.contains("is-used"));
    const [, how] = answer.querySelectorAll(".bub-bot > p");
    const steps = [...answer.querySelectorAll(".done li")];
    [how, ...steps.map(step => step.querySelector("span"))].forEach(splitWords);
    const write = (tl, el, when, duration) => {
      const words = el.querySelectorAll(".w");
      gsap.set(words, { opacity: 0 }); // a stagger only hides its first word up front
      tl.fromTo(words, { opacity: 0 }, { opacity: 1, duration: .4, stagger: (duration - .4) / Math.max(1, words.length - 1) }, when);
    };
    const light = (tl, line, when) => tl.fromTo(line, { "--lit": 0 }, { "--lit": 1, duration: 1.2 }, when);
    const tick = (tl, step, when) => tl.from(step.querySelector(".icon"), { opacity: 0, scale: .3, duration: .8, ease: "back.out(1.8)" }, when);
    const offer = (tl, when) => {
      const chips = answer.querySelectorAll(".chip");
      gsap.set(chips, { opacity: 0 });
      tl.fromTo(chips, { opacity: 0, y: 12 }, { opacity: 1, y: 0, duration: .8, stagger: .25 }, when);
    };
    const timeline = scrollTrigger => gsap.timeline({ defaults: { ease: "power1.out" }, scrollTrigger: { scrub: SLOW, invalidateOnRefresh: true, ...scrollTrigger } });

    gsap.matchMedia().add(ROOMY, () => {
      track.classList.add("is-pinned");
      const tl = timeline({ trigger: track, start: "top 20%", end: "bottom bottom" });
      const focus = (line, when) => { // the sheet fades back, and only the lines in use come forward
        light(tl, line, when);
        tl.to(line, { opacity: 1, duration: .8 }, when);
      };
      // The question and the first answer are there on arrival
      tl.to(lines.filter(line => line !== used[0]), { opacity: .45, duration: 1 }, 0);
      light(tl, used[0], 0);
      write(tl, how, 1.2, .8);
      let when = 2;
      steps.forEach((step, i) => {
        if (i) focus(used[i], when);
        write(tl, step, when + (i ? .6 : 0), 1.2);
        tick(tl, step, when + (i ? 1.8 : 1.2));
        when += i ? 3.4 : 2.6; // rest on every tick before the next line starts
      });
      offer(tl, when - .6);
      tl.to({}, { duration: 1.2 }); // a moment to read it before the page moves on
      return () => track.classList.remove("is-pinned");
    });
    gsap.matchMedia().add(`not all and ${ROOMY}`, () => { // stacked: the sheet first, then the answer
      const sheet = timeline({ trigger: policy, start: "top 70%", end: "bottom 45%" });
      used.forEach((line, i) => light(sheet, line, i * 1.6));
      const tl = timeline({ trigger: answer, start: "top 72%", end: "bottom 52%" });
      write(tl, how, 0, .8);
      steps.forEach((step, i) => { write(tl, step, 1.2 + i * 3, 1.4); tick(tl, step, 2.6 + i * 3); });
      offer(tl, 10);
    });
  }

  // Guardrails: each check takes the stage, passes, and ticks off on the rail
  const guards = document.querySelector(".gr");
  if (guards && window.gsap && window.ScrollTrigger) {
    gsap.matchMedia().add(`not all and ${ROOMY}`, () => { // smaller screens: the four cards rise in turn
      document.querySelectorAll(".guards li").forEach(card => gsap.from(card, {
        opacity: 0, y: 28, ease: "power2.out", scrollTrigger: { trigger: card, start: "top 92%", end: "top 58%", scrub: SLOW },
      }));
    });
    gsap.matchMedia().add(ROOMY, () => {
      guards.classList.add("is-pinned");
      const cards = [...guards.querySelectorAll(".gr-card")];
      const steps = [...guards.querySelectorAll(".gr-rail li:not(.line)")];
      const tl = gsap.timeline({
        defaults: { duration: .9, ease: "power2.out" },
        scrollTrigger: { trigger: guards, start: "top top", end: "bottom bottom", scrub: SLOW, invalidateOnRefresh: true },
      });
      const each = 5; // arrive, read, highlight, pass, rest, leave
      const passes = 2.4;
      cards.forEach((card, i) => {
        const start = i * each, passed = start + passes;
        const step = steps[i];
        if (i) {
          tl.fromTo(card, { opacity: 0, y: 64, scale: .95 }, { opacity: 1, y: 0, scale: 1 }, start)
            .fromTo(step.children, { opacity: .3 }, { opacity: 1 }, start);
        }
        tl.fromTo(card.querySelector("mark"), { "--sweep": 0 }, { "--sweep": 1, duration: 1.2 }, start + 1)
          .fromTo(card.querySelector(".gr-pass"), { opacity: 0, y: 14 }, { opacity: 1, y: 0 }, passed)
          .fromTo(step.querySelector(".dot .icon"), { opacity: 0, scale: .3 }, { opacity: 1, scale: 1, ease: "back.out(1.8)" }, passed + .2);
        if (i < cards.length - 1) tl.to(card, { opacity: 0, y: -64, scale: .95, duration: .8, ease: "power2.in" }, start + each - .8);
      });
      const last = (cards.length - 1) * each + passes;
      tl.fromTo(guards.querySelector(".line i"), { scaleY: 0 }, { scaleY: 1, duration: last - passes, ease: "none" }, passes)
        .to({}, { duration: 1.5 }, last + 1.2); // a moment to read it before the page moves on
      return () => guards.classList.remove("is-pinned");
    });
  }

  // Brand details: the settings card and the chat change together
  const minis = document.querySelector(".minis");
  if (minis && window.gsap && window.ScrollTrigger) {
    const track = minis.closest(".wear-track");
    const names = [...track.querySelectorAll(".wear-list li")];
    const logo = minis.querySelector(".wmini .hd use");
    const values = [...minis.querySelectorAll("[data-k]")];
    const first = Object.fromEntries(values.map(el => [el.dataset.k, el.textContent]));
    const looks = [
      { look: "", logo: "#mark", ...first },
      { look: "ink", logo: "#i-store", name: "Fern & Field", email: "hello@fernfield.example", hours: "Every day, 9:00–17:00", colour: "0F0F0F",
        ask: "Do plants come with a guarantee?", reply: "Yes. If yours arrives damaged, send a photo within 7 days." },
    ];
    const fading = [minis.querySelector(".av"), minis.querySelector(".swatch"), ...values];
    const wear = next => {
      minis.dataset.look = next.look;
      logo.setAttribute("href", next.logo);
      values.forEach(el => { el.textContent = next[el.dataset.k]; });
    };
    let current = 0;
    const change = next => {
      names.forEach((name, i) => name.classList.toggle("is-on", i === next));
      if (next === current) return;
      current = next;
      gsap.killTweensOf(fading);
      gsap.timeline()
        .to(fading, { opacity: 0, y: -8, duration: .35, ease: "power1.in" })
        .add(() => wear(looks[current]))
        .set(fading, { y: 12 })
        .to(fading, { opacity: 1, y: 0, duration: .7, stagger: .07, ease: "power2.out" });
    };
    change(0);
    const follow = scrollTrigger => ScrollTrigger.create({
      ...scrollTrigger,
      onUpdate: ({ progress }) => change(Math.min(looks.length - 1, Math.floor(progress * looks.length))),
    });
    gsap.matchMedia().add(ROOMY, () => {
      track.classList.add("is-pinned");
      const fit = () => { // blow the two cards up to fill the stage
        const stage = minis.parentElement;
        minis.style.zoom = 1;
        minis.style.zoom = Math.min(stage.clientHeight * .88 / minis.offsetHeight, stage.clientWidth * .92 / minis.offsetWidth);
      };
      fit();
      ScrollTrigger.addEventListener("refreshInit", fit);
      follow({ trigger: track, start: "top top", end: "bottom bottom" });
      return () => {
        ScrollTrigger.removeEventListener("refreshInit", fit);
        minis.style.zoom = "";
        track.classList.remove("is-pinned");
      };
    });
    gsap.matchMedia().add(`not all and ${ROOMY}`, () => { follow({ trigger: minis, start: "top 62%", end: "bottom 38%" }); });
  }
})();
