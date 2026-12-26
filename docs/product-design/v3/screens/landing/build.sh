#!/bin/sh
# Collects the landing page and everything it loads into public/ for Vercel.
set -e
mkdir -p public/fonts public/img
cp ../../foundations/fonts/* public/fonts/
cp img/* public/img/
cp index.html landing.css motion.css motion.js gsap.min.js ScrollTrigger.min.js ../../foundations/tokens.css ../../components/base.css public/
sed -i 's#../../foundations/##g; s#../../components/##' public/index.html
