# Website

This folder contains the source of the Quachem Workbench website, quachem.org, which consists of the landing page (`src/pages/index.astro`) and the docs (`src/content/docs/docs`), which hold the guides for researchers and the pages for developers. The site is built with Astro 7.4.11 and Starlight 0.42.11.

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
- Production branch: `main`. Cloudflare Pages builds a preview address for every pull request.
- Node version: the build reads `.node-version` (24). If the build image ignores it, set the environment variable `NODE_VERSION` to `24`.
- Cloudflare Web Analytics counts visits without cookies, so the site needs no cookie banner. The site collects no personal data.

## Content

- The landing page's sections are laid out as described in the website design, `docs/superpowers/specs/2026-11-27-website-design.md`.
- The guides are written from the app's current behaviour and the recorded walkthroughs in `docs/walkthroughs`.
- The screenshots in `src/assets/screens` were taken on 27 November 2026 from the demo service (`qcw start --demo`) with the `stub` target, which returns placeholder results without running a calculation. They were taken in the dark theme at 1440 pixels wide and cropped below the app's header, which still shows the working name. `methods-paragraph-recorded.png` is cropped from walkthrough 6's screenshot of a real r2SCAN-3c run of water on the CPU. Retake them after the UX pass is merged.
- Every timing on the page names its source in `docs/walkthroughs` or `docs/evidence`.
- The script `src/scripts/mesh.ts` draws the particle mesh with WebGL, or on a 2D canvas when WebGL is unavailable. If the visitor's system asks for reduced motion, the script draws one still frame, and it stops animating while the mesh is off-screen or the tab is hidden.
- The fonts in `public/fonts` are the app's unmodified Inter 4.1 and JetBrains Mono 2.304 files, with their licences.
