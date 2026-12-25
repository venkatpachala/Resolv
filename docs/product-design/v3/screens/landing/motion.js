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

  // Statement: each word darkens as you scroll, then the line draws under "honest when they can't be".
  // Wide screens hold the statement still meanwhile; smaller ones play it as the heading scrolls by.
  const say = document.querySelector(".say");
  if (say && window.gsap && window.ScrollTrigger) {
    gsap.registerPlugin(ScrollTrigger);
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

  // Chat story: the order code types itself in, the order opens, then the photo flies onto the team's case.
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
      const [asked, code, order, photo, thanks] = all(".m");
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
        scrollTrigger: { trigger: story, start: "top 35%", end: "bottom bottom", scrub: .4, invalidateOnRefresh: true },
      });
      const say = (message, when) => tl
        .fromTo(message, { opacity: 0, y: 24 }, { opacity: 1, y: 0 }, when)
        .to(run, { y: follow(message) }, "<");

      tl.set(talk, { x: centred }, 0);
      say(asked, .2);
      say(code, 1.8);
      all(".code6 i").forEach((cell, i) => {
        const [digit, ring, when] = [cell.querySelector("b"), cell.querySelector("s"), 3.2 + i * .6];
        tl.fromTo(ring, { opacity: 0 }, { opacity: 1, duration: .1 }, when)
          .fromTo(digit, { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: .3 }, when + .2)
          .to(ring, { opacity: 0, duration: .1 }, when + .6);
      });
      tl.fromTo(all(".code6 u"), { opacity: 0 }, { opacity: 1, duration: .4, stagger: .08 }, 7);
      say(order, 7.8);
      tl.to(helpStep, { opacity: .35 }, 10).fromTo(photoStep, { opacity: .35 }, { opacity: 1 }, 10);
      say(photo, 10.2);
      tl.to(talk, { x: 0, ease: "power2.inOut", duration: 1.4 }, 11.6)
        .fromTo(teamCase, { opacity: 0, x: 60 }, { opacity: 1, x: 0, duration: 1.4 }, 12)
        .set(fly, { opacity: 1 }, 13.6)
        .fromTo(fly,
          { x: () => at(picture).x, y: () => at(picture).y + follow(photo)(), scale: 1 },
          { x: () => at(slot).x - 1, scale: () => slot.offsetWidth / picture.offsetWidth, duration: 1.8, ease: "power1.inOut", immediateRender: false }, 13.6)
        .to(fly, { y: () => at(slot).y - 1, duration: 1.8, ease: "back.inOut(1.4)" }, 13.6)
        .fromTo(tick, { opacity: 0, y: 8 }, { opacity: 1, y: 0, duration: .6 }, 15.4);
      say(thanks, 15.8);
      tl.to({}, { duration: 1.4 }); // a moment to read it before the page moves on
      const end = tl.duration();
      const fill = (step, from, to) => tl.fromTo(step.querySelector(".bar i"), { scaleX: 0 }, { scaleX: 1, duration: to - from, ease: "none" }, from);
      fill(helpStep, 0, 10);
      fill(photoStep, 10, end);
      gsap.set(fly, { opacity: 0 });
      return () => story.classList.remove("is-pinned");
    });
  }

  // Policy sheet: the answer writes itself, and each policy line it relies on lights up as it is used
  const sheet = document.querySelector(".policy");
  if (sheet && window.gsap && window.ScrollTrigger) {
    const answer = sheet.closest(".wide").querySelector(".shot");
    const used = sheet.querySelectorAll(".is-used");
    const [yes, how] = answer.querySelectorAll(".bub-bot > p");
    const steps = [...answer.querySelectorAll(".done li")];
    [yes, how, ...steps.map(step => step.querySelector("span"))].forEach(splitWords);
    const write = (tl, el, when) => tl.fromTo(el.querySelectorAll(".w"), { opacity: 0 }, { opacity: 1, duration: .3, stagger: .08 }, when);
    const light = (tl, line, when) => tl.fromTo(line, { "--lit": 0 }, { "--lit": 1, duration: 1 }, when);
    const writeAll = (tl, lit) => {
      tl.from(answer.querySelector(".bub-me"), { opacity: 0, y: 20, duration: .8 }, 0);
      if (lit) light(tl, used[0], .8);
      write(tl, yes, 1.2);
      write(tl, how, 3.2);
      steps.forEach((step, i) => {
        const when = 3.8 + i * 1.5;
        if (lit && i) light(tl, used[i], when - .3);
        write(tl, step, when);
        tl.from(step.querySelector(".icon"), { scale: 0, duration: .5, ease: "back.out(2)" }, when + .7);
      });
      tl.from(answer.querySelectorAll(".chip"), { opacity: 0, y: 10, duration: .5, stagger: .2 }, 8.4);
    };
    const timeline = scrollTrigger => gsap.timeline({ defaults: { ease: "power1.out" }, scrollTrigger: { scrub: .4, ...scrollTrigger } });
    const sideBySide = "(min-width: 1101px)";
    gsap.matchMedia().add(sideBySide, () => {
      writeAll(timeline({ trigger: answer, start: "top 58%", end: "top 11%" }), true);
    });
    gsap.matchMedia().add(`not all and ${sideBySide}`, () => { // stacked: the sheet first, then the answer
      const tl = timeline({ trigger: sheet, start: "top 75%", end: "bottom 60%" });
      used.forEach((line, i) => light(tl, line, i));
      writeAll(timeline({ trigger: answer, start: "top 78%", end: "bottom 78%" }), false);
    });
  }

  // Guardrails: each check takes the stage, passes, and ticks off on the rail
  const guards = document.querySelector(".gr");
  if (guards && window.gsap && window.ScrollTrigger) {
    const roomy = "(min-width: 1101px) and (min-height: 640px)";
    gsap.matchMedia().add(`not all and ${roomy}`, () => { // smaller screens: the five cards rise in turn
      document.querySelectorAll(".guards li").forEach(card => gsap.from(card, {
        opacity: 0, y: 28, ease: "power2.out", scrollTrigger: { trigger: card, start: "top 94%", end: "top 72%", scrub: .4 },
      }));
    });
    gsap.matchMedia().add(roomy, () => {
      guards.classList.add("is-pinned");
      const cards = [...guards.querySelectorAll(".gr-card")];
      const steps = [...guards.querySelectorAll(".gr-rail li:not(.line)")];
      const tl = gsap.timeline({
        defaults: { duration: .5, ease: "power2.out" },
        scrollTrigger: { trigger: guards, start: "top top", end: "bottom bottom", scrub: .4 },
      });
      const each = 3.4;
      cards.forEach((card, i) => {
        const start = i * each, passed = start + 1.7;
        const step = steps[i];
        if (i) {
          tl.fromTo(card, { opacity: 0, y: 48, scale: .96 }, { opacity: 1, y: 0, scale: 1 }, start)
            .fromTo(step.children, { opacity: .35 }, { opacity: 1 }, start);
        }
        const knob = card.querySelector(".gr-switch s");
        if (knob) {
          tl.fromTo(knob, { x: 18 }, { x: 0 }, start + .6)
            .fromTo(knob.parentElement, { "--on": 1 }, { "--on": 0 }, start + .6);
        }
        tl.fromTo(card.querySelector("mark"), { "--sweep": 0 }, { "--sweep": 1, duration: .7 }, start + .9)
          .fromTo(card.querySelector(".gr-pass"), { opacity: 0, y: 10 }, { opacity: 1, y: 0 }, passed)
          .fromTo(step.querySelector(".dot .icon"), { opacity: 0, scale: .4 }, { opacity: 1, scale: 1, ease: "back.out(2)" }, passed);
        if (i < cards.length - 1) tl.to(card, { opacity: 0, y: -48, scale: .96, ease: "power2.in" }, start + each - .5);
      });
      const last = (cards.length - 1) * each + 1.7;
      tl.fromTo(guards.querySelector(".line i"), { scaleY: 0 }, { scaleY: 1, duration: last - 1.7, ease: "none" }, 1.7)
        .to({}, { duration: 1 }, last + .8); // a moment to read it before the page moves on
      return () => guards.classList.remove("is-pinned");
    });
  }

  // Brand controls: logo, colour, greeting and quick replies change together, in the settings and the chat
  const minis = document.querySelector(".minis");
  if (minis && window.gsap && window.ScrollTrigger) {
    const [settings, widget] = [minis.querySelector(".setcard"), minis.querySelector(".wmini")];
    const brandRow = settings.querySelector(".row");
    const brandName = brandRow.lastChild;
    const parts = {
      logo: widget.querySelector(".hd use"),
      name: widget.querySelector(".hd b"),
      greeting: widget.querySelector("h4"),
      settingsReplies: [...settings.querySelectorAll(".chip")],
      chatReplies: [...widget.querySelectorAll(".chip")],
    };
    const looks = [
      { look: "", logo: "#mark", name: parts.name.textContent, greeting: parts.greeting.textContent, replies: parts.chatReplies.map(chip => chip.textContent) },
      { look: "ink", logo: "#i-store", name: "Fern & Field", greeting: "Hello from Fern & Field. How can we help?", replies: ["Delivery days", "Exchange a pot", "Damaged plant"] },
      { look: "olive", logo: "#i-spark", name: "Oat Supply", greeting: "Hey, Oat Supply here. Ask us anything.", replies: ["Refund status", "Change a size", "Track my order"] },
    ];
    const fading = [brandRow, ...parts.settingsReplies, widget.querySelector(".av"), parts.name, parts.greeting, ...parts.chatReplies];
    settings.style.minHeight = `${settings.offsetHeight}px`;
    const wear = ({ look, logo, name, greeting, replies }) => {
      minis.dataset.look = look;
      parts.logo.setAttribute("href", logo);
      brandName.textContent = parts.name.textContent = name;
      parts.greeting.textContent = greeting;
      replies.forEach((reply, i) => { parts.settingsReplies[i].textContent = parts.chatReplies[i].textContent = reply; });
    };
    let current = 0;
    const change = next => {
      if (next === current) return;
      current = next;
      gsap.killTweensOf(fading);
      gsap.timeline()
        .to(fading, { opacity: 0, y: -6, duration: .18, ease: "power1.in" })
        .add(() => wear(looks[current]))
        .set(fading, { y: 8 })
        .to(fading, { opacity: 1, y: 0, duration: .35, stagger: .03, ease: "power2.out" });
    };
    ScrollTrigger.create({
      trigger: minis, start: "top 62%", end: "bottom 38%",
      onUpdate: ({ progress }) => change(Math.min(looks.length - 1, Math.floor(progress * looks.length))),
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
