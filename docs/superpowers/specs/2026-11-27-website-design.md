# Website design: quachem.org

Status: design agreed with the project lead on 27 November 2026; this document records it for review before planning.

Update 2026-11-27: the website moved from `site/` in this repository to its own repository, [esot321c/quachem-website](https://github.com/esot321c/quachem-website), so that it deploys separately from the app and Cloudflare Pages has access to the website repository only. Cloudflare Pages builds that repository from its root. The decision record's "Website dependencies" entry records the move.

## Purpose and readers

quachem.org is the marketing site for Quachem Workbench. It tells a visitor what the workbench is, shows what it looks like, says who uses it and how easy it is, and shows how to start. Behind the landing page sit the guides and the open-source information. The site serves three groups at once: researchers who would use the app, contributors and developers who find it through the open-source project, and collaborators such as a chemist reviewer or a research-computing group. The project lead also links to it from a portfolio and a blog post.

## Stack and hosting

- Astro with the Starlight documentation theme (both MIT licence), in a `site/` folder of the repository, as build tools for the website only. The workbench never depends on them. The project lead approved both on 27 November 2026.
- Cloudflare Pages builds `site/` on every push to `main` (build command `npm ci && npm run build`, output `dist`), gives each pull request a preview address, and serves quachem.org, whose DNS is in the project lead's Cloudflare account. The project lead connects the repository in the Cloudflare dashboard once `site/` exists.
- Cloudflare Web Analytics counts visits without cookies, so the site shows no cookie banner.
- The site collects no personal data. A mailing list is left out until its storage and privacy terms are decided.

## Look

The look follows nolana.com's design language without its font or content:

- A dark hero and a dark closing section bookend the page. Each carries an animated particle mesh whose ridges form an infrared spectrum: sharp peaks rise from a calm baseline and drift slowly, tinted teal with coral highlights.
- The middle sections use a light grey background with thin vertical rules that frame a centred column.
- Headlines are large and tightly set, with one word in a teal-to-coral gradient chip. Small pill badges label sections, monospace counters (`//_01`) number feature columns, dashed rules separate them, and pill buttons carry a small dark box with an arrow.
- Fonts are Inter for headings and text and JetBrains Mono for labels, the same open-licence fonts the app ships, so the site and the app read as one product.
- Colours come from the Quacken logo: teal `#0C7781` and coral `#F97760`, adjusted for contrast on dark and light backgrounds.
- Quacken appears small in the navigation bar and larger in the footer.

The mesh is drawn with plain WebGL (a 2D canvas when WebGL is unavailable), so the site adds no animation library. It stops when the visitor's system asks for reduced motion, when it scrolls out of view, and when the tab is hidden.

## Landing page sections

1. **Navigation:** Quacken and the name; links to Features, How it works, Validation, Guides and Open source; a "View on GitHub" button.
2. **Hero (dark, mesh):** a pill "Open source · Apache-2.0"; a headline built on the gradient-chip word (working text: "Quantum chemistry on **your** GPU"); one paragraph on what the workbench does; buttons "Get started" (the first guide) and "View on GitHub".
3. **The app:** a large framed screenshot of a finished job with its IR spectrum and methods paragraph.
4. **Who it is for (three columns):** experimental chemists checking a structure against a measured IR spectrum; students and teachers learning computational chemistry; computational researchers running batches from the command line or through agents.
5. **What it does (feature rows with screenshots):** getting a molecule in (SMILES, structure files, PubChem lookup, sketcher, 3D editor); methods with plain-language caveats and provisional defaults; IR spectra against measured peaks; ranking isomers by energy; a methods paragraph with citations ready for a paper; exports.
6. **How easy it is (three steps):** draw or paste a molecule, choose a method, read the result. Each timing on the page names its source; the first ones come from the recorded walkthroughs (water optimisation and frequencies on the CPU in 3 min 22 s) and the engine evidence (ethanol on an RTX 3070 in 46 s).
7. **Run it anywhere:** your GPU, your CPU, a workstation over SSH, a Slurm cluster; the command line (`qcw --json`) and agents.
8. **Validation:** the validation suite and what it compares against (GMTKN55, the NIST Shimanouchi tables, CCCBDB), with published results added when the first full run is reported. Until then the section describes the method and claims no accuracy figures. It also mentions the Libxc fix found and contributed upstream.
9. **Open source:** Apache-2.0; built on PySCF, GPU4PySCF, Libxc, RDKit and Ketcher, each linked; how to contribute.
10. **Closing (dark, mesh) and footer:** one large call to action and four link columns (Product, Guides, Project, Community).

The site states the release status plainly: until 0.1.0 ships, "Get started" installs from source, and the page says that an installer comes with the first release.

## Guides

Starlight serves the guides under `/guides`, written for researchers from the repository's docs: getting started (install and first calculation), checking a structure by IR, ranking isomers, writing up results, remote workstations and clusters (from `docs/guides/remote-targets.md`), and the command line and agents. Developer pages cover the architecture, validation and contributing, and link to the specification and the decision record on GitHub.

## Screenshots

The first build uses current screenshots taken against the demo service with stand-in targets. They are retaken after the UX pass lands, because that pass changes most screens.

## Testing

The site's own checks run in CI: the Astro build, a check that every internal link resolves, and an HTML check. The mesh, layout and wording are checked by eye at desktop and phone widths, in both colour schemes and with reduced motion on.

## Open questions for the project lead

- Whether the site credits the project lead by name (the repository itself names no one).
- The final hero wording.
