// Writes the docs page /docs/chemistry-review/ from the chemist review packet in
// docs/chemist-review.md, so the website and the packet list the same items. The page keeps the
// packet's items and their five facts, replaces each "Answer:" line with a link that opens a
// chemistry review issue for that item, and gives the page its own introduction for chemists.
// Run it with `npm run chemistry-review`; `npm run build` runs it first.
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const here = (p) => fileURLToPath(new URL(p, import.meta.url));
const SOURCE = here("../../docs/chemist-review.md");
const TARGET = here("../src/content/docs/docs/chemistry-review.md");
const GH = "https://github.com/esot321c/quachem-workbench";
const PACKET = `${GH}/blob/main/docs/chemist-review.md`;
const ISSUE = `${GH}/issues/new?template=chemistry-review.yml`;

const text = readFileSync(SOURCE, "utf8").replace(/\r\n/g, "\n");
const start = text.indexOf("\n## A. ");
if (start < 0) throw new Error("docs/chemist-review.md has no '## A.' section");
const intro = text.slice(0, start);
const paragraph = (prefix) => {
  const found = intro.split("\n\n").find((p) => p.startsWith(prefix));
  if (!found) throw new Error(`docs/chemist-review.md has no paragraph starting "${prefix}"`);
  return found.trim();
};

const LABELS = ["Now", "Set in", "Source recorded", "Why it matters", "Question"];
let item = null;
const body = text.slice(start + 1).split("\n").map((line) => {
  const heading = /^### ([A-Z]\d+\.\s.*)$/.exec(line);
  if (heading) item = heading[1].replace(/`/g, "");
  if (/^- Answer:/.test(line)) {
    if (!item) throw new Error("an Answer line comes before the first item");
    return `- [Answer item ${item.split(".")[0]} in a chemistry review issue](${ISSUE}&item=${encodeURIComponent(item)})`;
  }
  for (const label of LABELS) {
    if (line.startsWith(`- ${label}:`)) return `- **${label}:**${line.slice(label.length + 3)}`;
  }
  if (/^- Update \d{4}-\d{2}-\d{2}:/.test(line)) return line.replace(/^- (Update [^:]+):/, "- **$1:**");
  return line;
}).join("\n").trimEnd();

const page = `---
title: Check the chemistry
description: Every chemistry default in Quachem Workbench 0.1.0, with its value and its recorded source, for chemists who want to check them.
---

<!-- Generated from docs/chemist-review.md by site/scripts/make-chemistry-review.mjs. Edit the packet, then run npm run chemistry-review. -->

Quachem Workbench marks every chemistry default as provisional until a chemist has reviewed it. This page lists each default that version 0.1.0 uses, from the default method to the reference data of the validation suite. For each one you can read its current value, the source the project recorded and one question for a chemist.

You do not need to review every item. The project put the items most likely to change a computed result first in each group, so the first few items in a group you know well are the most useful to check.

## How to send feedback

Each item ends with a link to a chemistry review issue on GitHub, with the item already filled in. Write the value you would choose, or "agree" if the current value is fine, and add a reference where you can, because the project records the reviewer's source next to each value it keeps. You need a GitHub account to open an issue. You can give your field, and you do not need to give your name.

To answer many items at once, download [the review packet](${PACKET}), type your answers after each \`Answer:\` line, and paste the answered items into one [chemistry review issue](${ISSUE}).

## How each item is laid out

${paragraph("Each item gives the same five facts.")}

${paragraph("Two scope notes apply throughout.")}

${body}
`;

writeFileSync(TARGET, page, "utf8");
console.log(`wrote ${TARGET}`);
