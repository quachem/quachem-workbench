# Website

This folder holds the website of Quachem Workbench, quachem.org: the landing page (`src/pages/index.astro`) and the guides (`src/content/docs/guides`), built with Astro 7.4.11 and Starlight 0.42.11.

## Work on it

- Install the packages with `npm ci` in this folder (Node 22.23.4 or later; `.node-version` asks for Node 24).
- Preview the site with `npm run dev` and open the address it prints.
- Build it with `npm run build`, which writes the site to `dist/`.
- Check the built site with `npm run check-links`, which checks every internal link, asset reference and `#fragment`, and each page's language, title, ids and image `alt` attributes.
- Continuous integration runs the build and the link check on pull requests and on pushes to `main` that change this folder (`.github/workflows/site.yml`).

## Hosting on Cloudflare Pages

- Framework preset: Astro (or None).
- Root directory: `site`
- Build command: `npm ci && npm run build`
- Build output directory: `dist`
- Production branch: `main`; every pull request gets a preview address.
- Node version: the build reads `.node-version` (24). If the build image ignores it, set the environment variable `NODE_VERSION` to `24`.
- Cloudflare Web Analytics counts visits without cookies, so the site needs no cookie banner. The site collects no personal data.

## Content

- The landing page's sections follow the website design in `docs/superpowers/specs/2026-11-27-website-design.md`.
- The guides are written from the app's current behaviour and the recorded walkthroughs in `docs/walkthroughs`.
- The screenshots in `src/assets/screens` were taken on 27 November 2026 from the demo service (`qcw start --demo`) with the stub target, in the dark theme at 1440 pixels wide, below the app's header, which still shows the working name. `methods-paragraph-recorded.png` is cropped from walkthrough 6's screenshot of a real r2SCAN-3c run of water on the CPU. Retake them after the UX pass lands.
- Every timing on the page names its source in `docs/walkthroughs` or `docs/evidence`.
- The particle mesh (`src/scripts/mesh.ts`) draws with WebGL, or a 2D canvas without WebGL; it draws one still frame when the visitor asks for reduced motion, and it stops while it is off-screen or the tab is hidden.
- The fonts in `public/fonts` are the app's unmodified Inter 4.1 and JetBrains Mono 2.304 files, with their licences.
