# Resolv launch video

Source of `../videos/resolv-launch-7s.mp4` (with music) and `../videos/resolv-launch-7s-silent.mp4`.
1920x1080, 60 fps, 7 seconds. The music is CC0, see `audio/CREDITS.md`.
Based on [viral-hook-launch](https://github.com/atharvamhaske/viral-hook-launch), MIT licence in `LICENSE`.

The words are in `src/brand.json`. To render again after changing them:

    npm ci
    npm run render
    npm run music     # needs ffmpeg; adds the music
    npm run sheet     # needs ffmpeg; one picture with every scene

`public/brand` (logo, fonts, screenshots) is not in git. On a new machine, `npm run brand -- https://resolv-landing-xi.vercel.app/`
fetches it, but also overwrites `src/brand.json`: restore that file from git, run `node scripts/shots.mjs`,
and copy `docs/product-design/v3/foundations/fonts/manrope.woff2` to `public/brand/wordmark.woff2`.

The cuts are fast. Light scenes sit together, then dark ones, to stay near or below 3 light/dark flashes a second.
Keep that order in `src/timeline.ts`. It was measured with a simple script, not a certified photosensitivity test.
