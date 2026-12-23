import { describe, expect, it } from "vitest";
import { recordJson, repeatFiles } from "./startFile";

const RECORD = { schema_version: 1 as const, name: "acrolein", elements: ["C", "O"],
  coordinates_angstrom: [[0, 0, 0.00001], [0, 0.75720000045, 1.2]] as [number, number, number][],
  charge: -1, multiplicity: 1, bonds: [[0, 1, 2]] as [number, number, number][], parent_hash: null };

describe("the starting structure's file", () => {
  it("writes a molecule record with one atom and one bond to a line and the exact coordinates", () => {
    expect(recordJson(RECORD)).toBe('{\n  "schema_version": 1,\n  "name": "acrolein",\n  "elements": ["C","O"],\n'
      + '  "coordinates_angstrom": [\n    [0,0,0.00001],\n    [0,0.75720000045,1.2]\n  ],\n  "charge": -1,\n'
      + '  "multiplicity": 1,\n  "bonds": [\n    [0,1,2]\n  ],\n  "parent_hash": null\n}\n');
  });

  it("reads back to the same record", () => {
    expect(JSON.parse(recordJson(RECORD))).toEqual(RECORD);
  });

  it("repeats the edits on a record start without a charge option, since the record has the charge", () => {
    expect(repeatFiles({ start: RECORD, start_xyz: null, start_charge: -1 })).toMatchObject({
      name: "start.json", command: "qcw edit run start.json --replay edits.log", hasBondOrders: true });
  });

  it("repeats the edits on an XYZ start of an older job with its charge", () => {
    expect(repeatFiles({ start: null, start_xyz: "1\n\nO 0 0 0\n", start_charge: 2 })).toEqual({
      name: "start.xyz", text: "1\n\nO 0 0 0\n", command: "qcw edit run start.xyz --charge 2 --replay edits.log", hasBondOrders: false });
  });
});

describe("record version 2", () => {
  it("writes groups and a lattice when the record has them, and nothing more for version 1", async () => {
    const { recordJson } = await import("./startFile");
    const base = { schema_version: 1 as const, name: "x", elements: ["He"], coordinates_angstrom: [[0, 0, 0]] as [number, number, number][],
      charge: 0, multiplicity: 1, bonds: null, parent_hash: null };
    expect(recordJson(base)).not.toContain("lattice");
    const v2 = JSON.parse(recordJson({ ...base, schema_version: 2, groups: { fixed: [0] }, lattice: [[3, 0, 0], [0, 3, 0], [0, 0, 3]] }));
    expect([v2.groups, v2.lattice]).toEqual([{ fixed: [0] }, [[3, 0, 0], [0, 3, 0], [0, 0, 3]]]);
  });
});
