// The website of Quachem Workbench (quachem.org). Astro builds the landing page in
// src/pages/index.astro and Starlight builds the docs in src/content/docs/docs.
import { defineConfig } from "astro/config";
import starlight from "@astrojs/starlight";

export default defineConfig({
  site: "https://quachem.org",
  trailingSlash: "ignore",
  telemetry: false,
  integrations: [
    starlight({
      title: "Quachem Workbench",
      description: "Quachem Workbench is a simple, powerful computational chemistry application that is open source and free. You can draw or paste a molecule, choose a method, and run the calculation on your computer or a university cluster.",
      logo: { src: "./src/assets/quacken.svg", alt: "Quacken, the Quachem Workbench mascot" },
      favicon: "/favicon.svg",
      social: [{ icon: "github", label: "Quachem Workbench on GitHub", href: "https://github.com/esot321c/quachem-workbench" }],
      customCss: ["./src/styles/fonts.css", "./src/styles/starlight.css"],
      components: { Footer: "./src/components/StarlightFooter.astro" },
      head: [{ tag: "link", attrs: { rel: "preload", href: "/fonts/InterVariable.woff2", as: "font", type: "font/woff2", crossorigin: "" } }],
      lastUpdated: false,
      pagination: true,
      sidebar: [
        {
          label: "For researchers",
          items: [
            { label: "All docs", link: "/docs/" },
            { label: "Getting started from source", link: "/docs/getting-started/" },
            { label: "Your first calculation", link: "/docs/first-calculation/" },
            { label: "Checking a structure by IR", link: "/docs/check-a-structure-by-ir/" },
            { label: "Ranking isomers by energy", link: "/docs/rank-isomers/" },
            { label: "Writing up results", link: "/docs/writing-up-results/" },
            { label: "Remote workstations and clusters", link: "/docs/remote-targets/" },
            { label: "The command line and AI agents", link: "/docs/command-line-and-agents/" },
            { label: "Check the chemistry", link: "/docs/chemistry-review/" },
          ],
        },
        {
          label: "For developers",
          items: [
            { label: "Architecture", link: "/docs/developers/architecture/" },
            { label: "Validation", link: "/docs/developers/validation/" },
            { label: "Contributing", link: "/docs/developers/contributing/" },
          ],
        },
      ],
    }),
  ],
});
