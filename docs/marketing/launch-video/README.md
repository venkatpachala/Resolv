# Resolv launch video

Source of `../videos/resolv-launch-7s.mp4` (1920x1080, 60 fps, 7 seconds, silent).
Based on [viral-hook-launch](https://github.com/atharvamhaske/viral-hook-launch), MIT licence in `LICENSE`.

The words are in `src/brand.json`. To render again after changing them:

    npm ci
    npm run render
    npm run sheet     # needs ffmpeg; one picture with every scene

`public/brand` (logo, fonts, screenshots) is not in git. On a new machine, `npm run brand -- https://resolv-landing-xi.vercel.app/`
fetches it, but also overwrites `src/brand.json`: restore that file from git, run `node scripts/shots.mjs`,
and copy `docs/product-design/v3/foundations/fonts/manrope.woff2` to `public/brand/wordmark.woff2`.

The first second flashes between light and dark. Warn viewers who are sensitive to flashing.
