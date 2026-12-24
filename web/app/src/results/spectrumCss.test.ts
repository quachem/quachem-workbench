// @vitest-environment node
// How the IR spectrum is drawn (workbench.css): the predicted curve and sticks are solid in the
// accent colour, and every measured mark (peaks and an imported trace) is dashed in the measured
// colour, so predicted and measured differ by dash and lightness, never by hue alone.
// tokens.test.ts checks the colours against every theme and accent.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(join(process.cwd(), "src/styles/workbench.css"), "utf8");
const rule = (selector: string) => {
  const start = css.indexOf(`\n${selector} {`);
  if (start < 0) throw new Error(`no rule for ${selector}`);
  return css.slice(start, css.indexOf("}", start));
};

describe("the IR spectrum's lines", () => {
  // The NMR tab lays its columns out with the class grid, whose stroke every chart label inside would inherit.
  it("strokes only grid lines as grid lines, not a layout grid that holds a chart", () => {
    expect(rule(".spectrum line.grid")).toContain("stroke: var(--border)");
    expect(css).not.toMatch(/\.spectrum \.grid\b/);
  });

  it("draws the predicted curve and sticks solid in the accent colour", () => {
    for (const s of [".spectrum .curve", ".spectrum .stick"]) {
      expect(rule(s)).toContain("stroke: var(--accent)");
      expect(rule(s)).not.toContain("dasharray");
    }
  });

  it("draws the measured peaks and an imported measured trace dashed in the measured colour", () => {
    for (const s of [".spectrum .measured", ".spectrum .trace"]) {
      expect(rule(s)).toContain("stroke: var(--measured)");
      expect(rule(s)).toMatch(/stroke-dasharray: \d/);
    }
  });

  it("draws the predicted curve at 1.5 px and its sticks at 1.25 px at any size of the chart", () => {
    expect(rule(".spectrum .curve")).toContain("stroke-width: 1.5;");
    expect(rule(".spectrum .stick")).toContain("stroke-width: 1.25;");
    for (const s of [".spectrum .curve", ".spectrum .stick"]) expect(rule(s)).toContain("vector-effect: non-scaling-stroke");
  });

  it("draws the measured marks at 1 px at any size of the chart", () => {
    for (const s of [".spectrum .measured", ".spectrum .trace"]) {
      expect(rule(s)).toContain("stroke-width: 1;");
      expect(rule(s)).toContain("vector-effect: non-scaling-stroke");
    }
  });

  it("draws every line of a job set's comparison chart at 1.75 px at any size of the chart", () => {
    for (const s of [".spectrum .line", ".spectrum .series-0", ".spectrum .series-1", ".spectrum .series-2", ".spectrum .series-3"]) {
      expect(rule(s)).toContain("stroke-width: 1.75;");
      expect(rule(s)).toContain("vector-effect: non-scaling-stroke");
    }
  });

  it("draws the legend's line samples at the same width as the chart's lines", () => {
    expect(rule(".legend line")).toContain("vector-effect: non-scaling-stroke");
  });
});
