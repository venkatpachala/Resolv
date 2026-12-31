// Retakes the desktop screenshots one section at a time, so none is cut off or half empty.
// Run after `npm run brand`, which empties public/brand. Usage: node scripts/shots.mjs
import { ensureBrowser } from '@remotion/renderer';
import { chromium } from 'playwright-core';
const SITE = 'https://resolv-landing-xi.vercel.app/';
const browser = await chromium.launch({ executablePath: (await ensureBrowser()).path });
const page = await (await browser.newContext({ viewport: { width: 1200, height: 780 }, deviceScaleFactor: 2, reducedMotion: 'reduce' })).newPage();
await page.goto(SITE, { waitUntil: 'load' });
await page.waitForTimeout(2000);
console.log('wordmark:', await page.evaluate(() => { const e = document.querySelector('header a b, header a span') ?? document.querySelector('header a'); const s = getComputedStyle(e); return `${e.textContent.trim()} | ${s.fontFamily} | ${s.fontWeight} | ${s.letterSpacing} / ${s.fontSize}`; }));
await page.screenshot({ path: 'public/brand/page-0.png' });
await page.addStyleTag({ content: 'header, .skip { visibility: hidden !important }' });
// [file, text that finds the element, pixels to leave above it]
for (const [file, words, above] of [['page-1.png', 'One chat.', 60], ['page-2.png', 'Order checks and', 0], ['page-3.png', 'POLICY IN, ANSWERS OUT', 60], ['screen.png', 'Answers from our policies', 50]]) {
  await page.evaluate(([w, up]) => {
    const e = [...document.querySelectorAll('h2, h3, p, span, div')].filter((n) => n.innerText?.trim().toLowerCase().startsWith(w.toLowerCase()) && n.innerText.length < w.length + 40)[0];
    scrollTo({ top: e.getBoundingClientRect().top + scrollY - up, behavior: 'instant' });
  }, [words, above]);
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `public/brand/${file}` });
}
await browser.close();
