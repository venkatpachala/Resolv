import { continueRender, delayRender, staticFile } from 'remotion';
import json from './brand.json';

/** Everything the film shows. scripts/brand.mjs writes it from the website, then the words are edited by hand. */
export type Brand = {
  name: string; domain: string; accent: string; dark: boolean; // dark: the site has a dark background
  palette?: { paper: string; ink: string; accents: string[] } | null; // more of the site's colours. null: the accent, black and white
  logo: { from: string; kind: 'flat' | 'detailed' | 'badge'; light: boolean; ratio: number };
  phoneLogo: { x: number; y: number } | null; // the logo's centre on the phone screenshot, in points
  fonts: { display: string; body: string; weight: number; wordmark: string; faces: { family: string; file: string; weight: string }[] };
  headline: string; shout: string; footer: string;
  intro: string[]; prompt: string; chips: string[]; keys: string[]; words: string[]; topics: string[]; ends: string; command: string;
  rows: { title: string; text: string; icon: string }[];
  icons: string[]; // lucide icon names, or picture files in public/brand
  shots: string[]; screen: string; closeup: string; // the screenshots in the strips, on the laptop and in the close-up
  sound: string | null; // a file in public/brand
};
export const brand = json as unknown as Brand;
export const file = (name: string) => staticFile(`brand/${name}`);
const counts: [keyof Brand, number][] = [['intro', 3], ['chips', 3], ['keys', 2], ['words', 4], ['topics', 8], ['rows', 4], ['icons', 9]];
for (const [key, n] of counts) if ((brand[key] as unknown[]).length !== n) throw new Error(`brand.json: "${key}" needs exactly ${n} entries`);

const parse = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
for (const hex of [brand.accent, ...(brand.palette ? [brand.palette.paper, brand.palette.ink, ...brand.palette.accents] : [])]) if (!/^#[0-9a-f]{6}$/i.test(hex)) throw new Error(`brand.json: "${hex}" must look like #e7124d`);
/** a moved towards b by t. */
export const mix = (a: string, b: string, t: number) => `#${parse(a).map((v, i) => Math.round(v + (parse(b)[i] - v) * t).toString(16).padStart(2, '0')).join('')}`;
const luminance = (hex: string) => parse(hex).map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((n, v, i) => n + v * [0.2126, 0.7152, 0.0722][i], 0);

const site = brand.palette;
if (site && luminance(site.paper) <= luminance(site.ink)) throw new Error('brand.json: "palette" needs a light "paper" and a dark "ink"');
const white = site?.paper ?? '#ffffff';
export const black = site?.ink ?? '#000000';
const contrast = (a: string, b: string) => { const [x, y] = [luminance(a), luminance(b)]; return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
/** Without a palette white wins early, as it looks better on a strong colour. With one, the more readable of paper and ink. */
const isWhiteOn = (a: string) => (site ? contrast(a, white) > contrast(a, black) : contrast(a, white) > 2.4);
const on = (a: string) => (isWhiteOn(a) ? white : site?.ink ?? '#0a0a0b');
/** An accent with its tints and shades. */
const shades = (a: string) => ({
  accent: a, on: on(a), onIsWhite: isWhiteOn(a),
  darkest: mix(a, black, 0.9), deep: mix(a, black, 0.68), dark: mix(a, black, 0.38),
  bright: mix(a, white, 0.32), soft: mix(a, white, 0.6), pale: mix(a, white, 0.86),
});
/** The current scene's accent, its tints and shades, black and white. With a palette, the site's own ink and paper stand in for black and white. */
export const color = {
  ...shades(brand.accent), white,
  night: site?.ink ?? '#0a0a0b', panel: site ? mix(site.ink, site.paper, 0.07) : '#1c1c1e', canvas: site?.paper ?? '#fafafa',
  ink: site?.ink ?? '#1b1b1d', muted: '#666666', faint: '#8a8a8f', line: '#e5e5e5',
};
const accents = [brand.accent, ...(site?.accents ?? [])];
/** Hook calls this before each scene draws, so read `color` while drawing, never when a file loads. */
export const setAccent = (i: number) => { Object.assign(color, shades(accents[i % accents.length])); };
/** Colours for a row of tiles: they take turns with a palette, and follow the scene without one. */
export const tile = (i: number) => { const bg = site ? accents[i % accents.length] : color.accent; return { bg, ink: on(bg) }; };
export const stack = (family: string) => `"${family}", Inter, -apple-system, "Helvetica Neue", Arial, sans-serif`;
export const mono = 'ui-monospace, Menlo, Consolas, monospace';

const wait = delayRender('Loading the fonts');
export const fontsReady = Promise.all(brand.fonts.faces.map(async (f) => document.fonts.add(await new FontFace(f.family, `url(${file(f.file)})`, { weight: f.weight }).load()))).then(() => continueRender(wait));

const pen = document.createElement('canvas').getContext('2d')!;
/** The largest size up to `size` at which the text fits in `room` pixels. */
export function fit(text: string, size: number, room: number, family = brand.fonts.display, weight = brand.fonts.weight) {
  pen.font = `${weight} 100px ${stack(family)}`;
  return Math.min(size, (room / pen.measureText(text).width) * 100);
}
/** The product's name is always set like the wordmark on the site: bold, in its own font. */
export const fitName = (size: number, room: number) => fit(brand.name, size, room, brand.fonts.wordmark, 700);
export const nameWidth = (size: number) => { const text = brand.name; pen.font = `700 ${size}px ${stack(brand.fonts.wordmark)}`; return pen.measureText(text).width; };
