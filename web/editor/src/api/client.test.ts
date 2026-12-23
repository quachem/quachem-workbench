import { describe, expect, it } from "vitest";
import { EditorClient, type Transport } from "./client";

const SID = "0123456789abcdef0123456789abcdef";
const water = (x: number) => ({
  schema_version: 1, name: "water", elements: ["O"], coordinates_angstrom: [[x, 0, 0]], charge: 0, multiplicity: 1,
  bonds: [], parent_hash: null, name_chosen: false, content_hash: "sha256:" + "0".repeat(64), electrons: 8,
  v1_issues: [], chemistry_problems: [], chemistry_checked: true, has_metal: false, entry_id: "m1",
});
const state = (structures: unknown[], revision: number) => ({
  session_id: SID, revision, structures, entry_ids: ["m1"], active: 0, selection: [], can_undo: false, can_redo: false,
  log_lines: 0, notes: [],
});

function transport(answers: unknown[]): { transport: Transport; paths: string[] } {
  const paths: string[] = [];
  return {
    paths,
    transport: async (path) => {
      paths.push(path);
      return new Response(JSON.stringify(answers.shift()), { status: 200 });
    },
  };
}

describe("EditorClient", () => {
  it("test_a_null_structure_in_an_answer_is_filled_from_the_one_the_client_holds", async () => {
    const t = transport([state([water(1)], 0), { ok: true, line: "select all", kind: "select", message: null, error: null, action: null, state: state([null], 1) }]);
    const client = new EditorClient(t.transport);
    await client.open({ structures: [] });
    const out = await client.command(SID, "select all", "typed");
    expect(out.state.structures[0]?.coordinates_angstrom).toEqual([[1, 0, 0]]);
  });

  it("test_a_null_the_client_cannot_fill_asks_for_the_whole_state", async () => {
    const t = transport([{ ok: true, line: "select all", kind: "select", message: null, error: null, action: null, state: state([null], 1) }, state([water(2)], 1)]);
    const client = new EditorClient(t.transport);
    const out = await client.command(SID, "select all", "typed");
    expect(out.state.structures[0]?.coordinates_angstrom).toEqual([[2, 0, 0]]);
    expect(t.paths[1]).toBe(`/api/v1/editor/sessions/${SID}`);
  });
});
