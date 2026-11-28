// The starting scale factor against tests/fixtures/starting-factor.json, which the service's tests
// read too (tests/unit/test_scale_factors.py), so the IR tab, the job set page and the download
// for a paper cannot start with different factors.
import { describe, expect, it } from "vitest";
import fixture from "../../../../tests/fixtures/starting-factor.json";
import type { ScaleFactorsOut } from "../api/types";
import { commonFactor, startingFactorFor } from "./startingFactor";

const OFFERS = fixture.offers as unknown as Record<string, ScaleFactorsOut>;
const offers = (name: string | null) => (name === null ? null : OFFERS[name]!);

describe("startingFactorFor", () => {
  it.each(fixture.jobs)("$case", ({ saved, offers: name, expected }) => {
    expect(startingFactorFor(saved, offers(name))).toEqual(expected);
  });
});

describe("commonFactor", () => {
  it.each(fixture.sets)("$case", ({ jobs, expected }) => {
    const starts = (jobs as [number | null, string][]).map(([saved, name]) => startingFactorFor(saved, offers(name)));
    expect(commonFactor(starts)).toBe(expected);
  });
});
