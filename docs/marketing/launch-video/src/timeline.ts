// The cut list, in frames at 30 fps, shown at 60. Scenes get longer, like a wheel slowing down, until the name lands.
// Light scenes sit together, then dark ones, so the start does not strobe: keep under 3 light/dark flashes a second.
// From the laptop on, every cut is one beat of the 120 BPM music (15 frames).
const at30 = {
  dawn: 0, field: 2, chips: 4, keys: 6, marquee: 8, waveBright: 10, night: 12, wave: 14, lines: 17,
  word1: 20, word2: 23, word3: 27, word4: 31, hills: 35, words: 40, orbit: 45, terminal: 50, ends: 56,
  dock: 63, phone: 70, list: 78, closeup: 89, laptop: 100, tagline: 115, ascii: 130, cards: 145, strips: 160, name: 175,
};
export type SceneId = keyof typeof at30;
const ids = Object.keys(at30) as SceneId[];
export const FPS = 60;
export const total = 211 * 2;
export const cuts = ids.map((id, i) => ({ id, at: at30[id] * 2, end: i + 1 < ids.length ? at30[ids[i + 1]] * 2 : total }));
export const CARDS_DARK = (152 - at30.cards) * 2; // the wall of cards goes dark this far in
