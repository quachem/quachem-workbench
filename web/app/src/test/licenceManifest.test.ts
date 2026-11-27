// @vitest-environment node
// The third-party software list keys each package by its name and version, so the manifest
// must list a name and version once, however many folders of node_modules hold it.
import { describe, expect, it } from "vitest";
import { checkLockfile, distinctShipped } from "../../../scripts/licences.ts";

const entry = (version: string, extra: object = {}) => ({ version, license: "MIT", ...extra });

describe("the shipped package list of the licence manifest", () => {
  it("lists a package installed in two folders once", () => {
    const lock = {
      lockfileVersion: 3,
      packages: {
        "node_modules/clsx": entry("2.1.1"),
        "node_modules/a/node_modules/clsx": entry("2.1.1"),
        "node_modules/b/node_modules/clsx": entry("2.1.1"),
      },
    };
    expect(distinctShipped(checkLockfile(lock)).map((f) => `${f.name}@${f.version}`)).toEqual(["clsx@2.1.1"]);
  });

  it("keeps two versions of one package and leaves out development packages", () => {
    const lock = {
      lockfileVersion: 3,
      packages: {
        "node_modules/react-is": entry("19.3.1"),
        "node_modules/a/node_modules/react-is": entry("16.13.1"),
        "node_modules/vitest": entry("4.0.0", { dev: true }),
      },
    };
    expect(distinctShipped(checkLockfile(lock)).map((f) => `${f.name}@${f.version}`).sort()).toEqual(["react-is@16.13.1", "react-is@19.3.1"]);
  });
});
