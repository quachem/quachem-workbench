"""The 3D editor's routes (api/editor.py) over the api_env service."""

WATER_XYZ = "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"
WATER_HASH = "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac"


def open_water(api_env, client=None, headers=None) -> dict:
    client = client or api_env.client
    r = client.post("/api/v1/editor/sessions",
                    json={"file": {"name": "water.xyz", "text": WATER_XYZ}},
                    headers=api_env.auth() if headers is None else headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_an_editor_session_opens_a_structure_file_and_reports_its_state(api_env):
    state = open_water(api_env)
    [water] = state["structures"]
    assert (water["name"], water["elements"], water["content_hash"]) == (
        "water", ["O", "H", "H"], WATER_HASH)
    assert water["bonds"] == [[0, 1, 1.0], [0, 2, 1.0]]
    assert (state["active"], state["selection"], state["can_undo"]) == (0, [], False)


def test_a_session_without_a_file_opens_one_empty_structure_and_reports_why_it_cannot_run(
        api_env):
    r = api_env.client.post("/api/v1/editor/sessions", json={}, headers=api_env.auth())
    [empty] = r.json()["structures"]
    assert empty["v1_issues"] == ["a molecule needs at least one atom"]


def test_a_session_opens_on_structure_records_and_perceives_their_bonds(api_env):
    record = {"name": "h2", "elements": ["H", "H"],
              "coordinates_angstrom": [[0, 0, 0], [0, 0, 0.74]]}
    r = api_env.client.post("/api/v1/editor/sessions", json={"structures": [record]},
                            headers=api_env.auth())
    assert (r.status_code, r.json()["structures"][0]["bonds"]) == (201, [[0, 1, 1.0]])


def test_a_file_that_cannot_be_read_is_refused_with_422_and_the_reason(api_env):
    r = api_env.client.post("/api/v1/editor/sessions",
                            json={"file": {"name": "bad.xyz", "text": "4\n\nH 0 0 0\n"}},
                            headers=api_env.auth())
    assert (r.status_code, r.json()["detail"]) == (422, "XYZ header says 4 atoms but 1 were found")


def test_a_record_with_a_bond_to_a_missing_atom_is_refused_with_422_and_the_editor_reason(
        api_env):
    record = {"elements": ["H", "H"], "coordinates_angstrom": [[0, 0, 0], [0, 0, 0.74]],
              "bonds": [[0, 5, 1]]}
    r = api_env.client.post("/api/v1/editor/sessions", json={"structures": [record]},
                            headers=api_env.auth())
    assert (r.status_code, r.json()["detail"]) == (
        422, "a bond names atom 6, but the structure has 2 atoms")


def test_a_record_with_more_coordinate_rows_than_elements_is_refused_with_422(api_env):
    record = {"elements": ["H"], "coordinates_angstrom": [[0, 0, 0], [0, 0, 0.74]]}
    r = api_env.client.post("/api/v1/editor/sessions", json={"structures": [record]},
                            headers=api_env.auth())
    assert (r.status_code, r.json()["detail"]) == (422, "1 elements but 2 coordinate rows")


def test_a_command_changes_the_structure_and_the_answer_carries_the_new_state(api_env):
    sid = open_water(api_env)["session_id"]
    r = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                            json={"line": "del 3", "source": "hotkey"}, headers=api_env.auth())
    body = r.json()
    assert (body["ok"], body["line"], body["kind"], body["message"]) == (
        True, "delete 3", "edit", "1 atom deleted")
    assert body["state"]["structures"][0]["elements"] == ["O", "H"]
    assert body["state"]["can_undo"] is True


def test_a_failed_command_is_answered_with_its_reason_and_changes_nothing(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                               json={"line": "unbond 2, 3"}, headers=api_env.auth()).json()
    assert (body["ok"], body["error"], body["state"]["revision"]) == (
        False, "atoms 2 and 3 are not bonded", 0)


def test_a_command_line_with_a_control_character_is_answered_with_the_editor_reason(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                               json={"line": "delete 3\x07"}, headers=api_env.auth()).json()
    assert (body["ok"], body["state"]["revision"]) == (False, 0)
    assert "control character" in body["error"]


def test_a_command_line_longer_than_4096_characters_is_refused_with_422(api_env):
    sid = open_water(api_env)["session_id"]
    r = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                            json={"line": "x" * 4097}, headers=api_env.auth())
    assert r.status_code == 422 and r.json()["detail"].startswith("body.line:")


def test_a_command_missing_an_argument_on_the_input_route_prompts_for_it(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/input",
                               json={"text": "distance"}, headers=api_env.auth()).json()
    assert body["prompt"] == "distance: pick the first atom or type its index"
    assert (body["expects"]["kind"], body["command"]) == ("atom", "distance")


def test_the_value_prompt_carries_the_drag_preview_and_the_answer_sets_the_value(api_env):
    sid = open_water(api_env)["session_id"]
    for text in ("distance", "1"):
        api_env.client.post(f"/api/v1/editor/sessions/{sid}/input", json={"text": text},
                            headers=api_env.auth())
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/input", json={"text": "2"},
                               headers=api_env.auth()).json()
    preview = body["preview"]
    assert (preview["kind"], preview["atoms"], preview["sign"]) == ("distance", [1], 1.0)
    assert round(preview["current"], 4) == 0.9578
    done = api_env.client.post(f"/api/v1/editor/sessions/{sid}/input", json={"text": "1.0"},
                               headers=api_env.auth()).json()
    assert [f["text"] for f in done["feedback"]] == ["distance 1, 2, 1.0",
                                                     "distance 1-2 set to 1.0000 Å"]


def test_escape_on_the_cancel_route_ends_the_command_being_collected(api_env):
    sid = open_water(api_env)["session_id"]
    api_env.client.post(f"/api/v1/editor/sessions/{sid}/input", json={"text": "angle"},
                        headers=api_env.auth())
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/cancel",
                               headers=api_env.auth()).json()
    assert (body["prompt"], body["feedback"][0]["text"]) == ("Command", "angle cancelled")


def test_tab_on_the_complete_route_lists_whole_replacement_lines(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/complete",
                               json={"text": "select hyd"}, headers=api_env.auth()).json()
    assert body == {"completions": ["select hydrogens", "select hydrogen"]}


def test_a_window_command_from_the_browser_answers_with_an_action(api_env):
    browser = api_env.browser()
    sid = open_water(api_env, browser, headers={})["session_id"]
    body = browser.post(f"/api/v1/editor/sessions/{sid}/commands",
                        json={"line": "tool draw"}).json()
    assert body["action"] == {"name": "tool", "args": {"tool": "draw"}}


def test_a_window_command_from_the_command_line_token_is_refused(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                               json={"line": "tool draw"}, headers=api_env.auth()).json()
    assert body["error"] == "tool acts on the editor window, which the command line does not have"


def test_the_log_records_the_route_and_actor_of_the_credential(api_env):
    sid = open_water(api_env)["session_id"]
    state = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                                json={"line": "charge 2", "source": "script"},
                                headers=api_env.auth("agent-1")).json()["state"]
    browser = api_env.browser()
    browser.post(f"/api/v1/editor/sessions/{sid}/commands", json={"line": "select 1"})
    log = api_env.client.get(f"/api/v1/editor/sessions/{sid}/export",
                             headers=api_env.auth()).json()["log"]
    assert log == (f"# qcw editor log 1\n# start {WATER_HASH}\n"
                   "charge 2  # script cli actor agent-1\nselect 1  # typed interface\n"
                   f"# end {state['structures'][0]['content_hash']}\n")


def test_an_actor_header_longer_than_100_characters_is_refused_with_400(api_env):
    sid = open_water(api_env)["session_id"]
    r = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands", json={"line": "charge 2"},
                            headers=api_env.auth("x" * 101))
    assert r.status_code == 400


def test_export_gives_the_molecule_record_and_xyz_only_for_a_structure_a_calculation_can_use(
        api_env):
    sid = open_water(api_env)["session_id"]
    ready = api_env.client.get(f"/api/v1/editor/sessions/{sid}/export",
                               headers=api_env.auth()).json()
    assert ready["molecule"]["elements"] == ["O", "H", "H"]
    assert ready["xyz"].startswith("3\nwater\nO 0.000000000 0.000000000 0.117300000\n")
    api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands", json={"line": "charge 1"},
                        headers=api_env.auth())
    odd = api_env.client.get(f"/api/v1/editor/sessions/{sid}/export",
                             headers=api_env.auth()).json()
    assert odd["molecule"] is None
    assert odd["structures"][0]["v1_issues"] == [
        "an odd number of electrons (9) cannot be closed-shell; check the charge"]


def test_a_replayed_log_runs_its_lines_on_the_structure_it_started_from(api_env):
    sid = open_water(api_env)["session_id"]
    log = f"# qcw editor log 1\n# start {WATER_HASH}\ncharge 2  # typed\ndelete 3  # typed\n"
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/replay", json={"log": log},
                               headers=api_env.auth()).json()
    assert (body["ok"], body["ran"], body["state"]["structures"][0]["elements"]) == (
        True, 2, ["O", "H"])


def test_a_replay_that_stops_names_the_line_and_keeps_the_lines_before_it(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/replay",
                               json={"log": "charge 2\nunbond 2, 3\n"},
                               headers=api_env.auth()).json()
    assert (body["ok"], body["ran"]) == (False, 1)
    assert body["error"] == 'line 2, "unbond 2, 3": atoms 2 and 3 are not bonded'


def test_a_closed_session_answers_404(api_env):
    sid = open_water(api_env)["session_id"]
    assert api_env.client.delete(f"/api/v1/editor/sessions/{sid}",
                                 headers=api_env.auth()).status_code == 204
    r = api_env.client.get(f"/api/v1/editor/sessions/{sid}", headers=api_env.auth())
    assert r.status_code == 404 and "there is no editor session" in r.json()["detail"]


def test_a_session_id_of_another_form_answers_404(api_env):
    for method, suffix in (("get", ""), ("delete", ""), ("post", "/cancel"), ("get", "/export")):
        r = api_env.client.request(method, f"/api/v1/editor/sessions/a.b{suffix}",
                                   headers=api_env.auth())
        assert r.status_code == 404, (method, suffix)


def test_the_editor_routes_need_a_credential(api_env):
    sid = open_water(api_env)["session_id"]
    assert api_env.client.get("/api/v1/editor/vocabulary").status_code == 401
    assert api_env.client.get(f"/api/v1/editor/sessions/{sid}/export").status_code == 401


def test_a_browser_change_without_the_origin_header_is_refused_with_403(api_env):
    browser = api_env.browser()
    sid = open_water(api_env, browser, headers={})["session_id"]
    del browser.headers["Origin"]
    r = browser.post(f"/api/v1/editor/sessions/{sid}/commands", json={"line": "charge 2"})
    assert r.status_code == 403


def test_the_editor_routes_answer_503_not_ready_while_the_index_is_rebuilt(api_env):
    sid = open_water(api_env)["session_id"]
    api_env.ctx.rebuilding_index = True
    r = api_env.client.get(f"/api/v1/editor/sessions/{sid}", headers=api_env.auth())
    assert (r.status_code, r.json()["reason"]) == (503, "not_ready")


def test_the_vocabulary_lists_every_command_with_its_prompts_and_the_drawing_colours(api_env):
    body = api_env.client.get("/api/v1/editor/vocabulary", headers=api_env.auth()).json()
    distance = next(c for c in body["commands"] if c["name"] == "distance")
    assert [a["prompt"] for a in distance["args"]] == [
        "pick the first atom or type its index", "pick the second atom or type its index",
        "type a length in Å, or press Enter to measure"]
    nitrogen = next(e for e in body["elements"] if e["symbol"] == "N")
    assert (nitrogen["covalent_radius_angstrom"], nitrogen["colour"]) == (0.71, "#4a4aff")
    assert body["palette"]["background"] == "#14171c"


def test_the_vocabulary_describes_the_default_hotkeys_lines_in_plain_words(api_env):
    body = api_env.client.get("/api/v1/editor/vocabulary", headers=api_env.auth()).json()
    assert body["key_descriptions"] == {
        ":keys": "Show the keys", ":focus-command-line": "Go to the command line",
        ":cancel": "Cancel the current command", "delete sele": "Delete the selected atoms",
        "select all": "Select every atom", "select none": "Clear the selection"}


def test_every_default_hotkey_line_has_plain_words_in_the_vocabulary():
    import re
    from pathlib import Path

    from qchem_workbench.editor.vocabulary import KEY_DESCRIPTIONS, default_registry

    keymap = (Path(__file__).parents[2] / "web" / "editor" / "src" / "ui" / "keymap.ts").read_text(
        encoding="utf-8")
    start = keymap.index("DEFAULT_BINDINGS")
    block = keymap[start:keymap.index("};", start)]
    lines = re.findall(r':\s*"([^"]+)",', block)
    names = {spec.name for spec in default_registry().all()}
    assert len(lines) == 9
    assert [line for line in lines if line not in KEY_DESCRIPTIONS and line not in names] == []


def test_a_record_whose_element_is_not_an_element_symbol_is_refused_with_422(api_env):
    record = {"elements": ["H", "x1"], "coordinates_angstrom": [[0, 0, 0], [0, 0, 1]]}
    r = api_env.client.post("/api/v1/editor/sessions", json={"structures": [record]},
                            headers=api_env.auth())
    assert r.status_code == 422
    assert r.json()["detail"].startswith("body.structures.0.elements.1: String should match "
                                         "pattern '^[A-Z][a-z]{0,2}$'")
    long = {"elements": ["<b>x</b>\n"], "coordinates_angstrom": [[0, 0, 0]]}
    r = api_env.client.post("/api/v1/editor/sessions", json={"structures": [long]},
                            headers=api_env.auth())
    assert (r.status_code, r.json()["detail"]) == (
        422, "body.structures.0.elements.0: String should have at most 3 characters")


def test_a_33rd_session_while_all_32_were_used_recently_is_refused_with_503(api_env):
    for _ in range(32):
        open_water(api_env)
    r = api_env.client.post("/api/v1/editor/sessions", json={}, headers=api_env.auth())
    assert (r.status_code, r.json()["reason"]) == (503, "editor_sessions_full")
    assert r.json()["detail"].startswith("the service holds 32 editor sessions, each used in "
                                         "the last 30 minutes")
    assert len(api_env.ctx.editor_sessions) == 32


def test_a_replay_too_large_for_one_run_is_answered_with_the_reason_and_runs_nothing(
        api_env, monkeypatch):
    from qchem_workbench.editor import log as log_module

    monkeypatch.setattr(log_module, "MAX_REPLAY_ATOM_LINES", 5)
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/replay",
                               json={"log": "charge 2\ncharge 0\n"}, headers=api_env.auth()).json()
    assert (body["ok"], body["ran"], body["state"]["log_lines"]) == (False, 0, 0)
    assert body["error"].startswith("this log has 2 lines for a scene of 3 atoms")


def test_every_structure_in_the_state_carries_rdkits_chemistry_problems(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                               json={"line": "bond 2, 3"}, headers=api_env.auth()).json()
    problems = body["state"]["structures"][0]["chemistry_problems"]
    assert problems == [
        {"atoms": [1], "message": "atom 2 (H) has a valence of 2, more than H allows", "fix": None},
        {"atoms": [2], "message": "atom 3 (H) has a valence of 2, more than H allows", "fix": None}]


def _scene_of_neon(count: int, atoms: int):
    from qchem_workbench.editor.state import scene_state
    from qchem_workbench.editor.structure import Structure

    return scene_state([
        Structure(name=f"s{k}", elements=("Ne",) * atoms,
                  coordinates=tuple((4.0 * i, 4.0 * k, 0) for i in range(atoms)))
        for k in range(count)])


def test_a_scenes_chemistry_checks_in_one_answer_stop_at_3000_atoms_besides_the_active_one():
    from qchem_workbench.api import editor as api_editor

    assert api_editor.CHECK_BUDGET_ATOMS == 3000
    state = _scene_of_neon(4, 1500)  # unique structures, so none is cached yet
    first = api_editor.structures_out(state.entries, 0)
    assert [s.chemistry_checked for s in first] == [True, True, True, False]
    assert first[3].chemistry_problems == []
    # The next answer includes what is cached for nothing and spends its budget on the rest.
    second = api_editor.structures_out(state.entries, 0)
    assert [s.chemistry_checked for s in second] == [True, True, True, True]


def test_the_active_structure_is_checked_first_even_when_it_is_the_last_in_the_scene():
    from qchem_workbench.api import editor as api_editor

    state = _scene_of_neon(4, 1501)  # 1501 atoms each, different from the test above
    answer = api_editor.structures_out(state.entries, 3)
    assert [s.chemistry_checked for s in answer] == [True, False, False, True]


def test_a_structure_larger_than_the_budget_is_reported_as_not_checked_unless_it_is_active():
    from qchem_workbench.api import editor as api_editor

    state = _scene_of_neon(2, 3001)
    answer = api_editor.structures_out(state.entries, 0)
    assert [s.chemistry_checked for s in answer] == [True, False]


def test_export_gives_the_structure_the_log_starts_from_as_a_record_with_its_bonds(api_env):
    record = {"name": "water", "elements": ["O", "H", "H"],
              "coordinates_angstrom": [[0, 0, 0.1173], [0, 0.75720000045, -0.4692],
                                       [0, -0.7572, -0.4692]], "charge": 2}
    sid = api_env.client.post("/api/v1/editor/sessions", json={"structures": [record]},
                              headers=api_env.auth()).json()["session_id"]
    api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                        json={"line": "distance 1, 2, 0.96"}, headers=api_env.auth())
    body = api_env.client.get(f"/api/v1/editor/sessions/{sid}/export",
                              headers=api_env.auth()).json()
    assert (body["start"], body["start_charge"]) == ({
        "schema_version": 1, "name": "water", "elements": ["O", "H", "H"],
        "coordinates_angstrom": [[0.0, 0.0, 0.1173], [0.0, 0.75720000045, -0.4692],
                                 [0.0, -0.7572, -0.4692]],
        "charge": 2, "multiplicity": 1, "bonds": [[0, 1, 1.0], [0, 2, 1.0]],
        "parent_hash": None}, 2)


def test_a_file_opens_with_the_charge_given_for_it(api_env):
    r = api_env.client.post("/api/v1/editor/sessions", headers=api_env.auth(), json={
        "file": {"name": "water.xyz", "text": WATER_XYZ, "charge": 2}})
    assert r.json()["structures"][0]["charge"] == 2


def test_a_structure_whose_name_the_researcher_typed_keeps_it_when_its_formula_changes(api_env):
    record = {"name": "my water", "name_chosen": True, "elements": ["O", "H", "H"],
              "coordinates_angstrom": [[0, 0, 0.1173], [0, 0.7572, -0.4692],
                                       [0, -0.7572, -0.4692]]}
    sid = api_env.client.post("/api/v1/editor/sessions", json={"structures": [record]},
                              headers=api_env.auth()).json()["session_id"]
    state = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                                json={"line": "fragment methyl, 3"},
                                headers=api_env.auth()).json()["state"]
    assert state["structures"][0]["name"] == "my water"


# Structure record version 2 ----------------------------------------------------------------

def _fixture(name: str) -> str:
    from pathlib import Path

    return (Path(__file__).parent.parent / "fixtures" / "structures" / name).read_text(
        encoding="utf-8")


def test_state_round_trips_residues_and_lattice(api_env):
    record = {"name": "nacl", "elements": ["Na", "Cl"],
              "coordinates_angstrom": [[0, 0, 0], [2.82, 0, 0]],
              "atom_names": ["NA", "CL"], "residue_index": [0, 1],
              "residues": [{"name": "NA", "number": 1, "hetero": True},
                           {"name": "CL", "number": 2, "hetero": True}],
              "groups": {"ions": [0, 1]},
              "lattice": [[5.64, 0, 0], [0, 5.64, 0], [0, 0, 5.64]], "pbc": [True, True, False]}
    r = api_env.client.post("/api/v1/editor/sessions", json={"structures": [record]},
                            headers=api_env.auth())
    assert r.status_code == 201, r.text
    [s] = r.json()["structures"]
    assert s["schema_version"] == 2
    assert s["atom_names"] == ["NA", "CL"]
    assert s["residues"][1]["name"] == "CL"
    assert s["groups"] == {"ions": [0, 1]}
    assert s["lattice"] == [[5.64, 0, 0], [0, 5.64, 0], [0, 0, 5.64]]
    assert s["pbc"] == [True, True, False]
    assert s["v1_issues"][-1].startswith("the structure has a lattice")


def test_state_reports_has_metal_after_adding_zinc(api_env):
    state = open_water(api_env)
    assert state["structures"][0]["has_metal"] is False
    r = api_env.client.post(f"/api/v1/editor/sessions/{state['session_id']}/commands",
                            json={"line": "add Zn, 5 5 5"}, headers=api_env.auth())
    assert r.json()["state"]["structures"][0]["has_metal"] is True


def test_a_pdb_file_opens_with_residues_and_the_readers_notes(api_env):
    r = api_env.client.post("/api/v1/editor/sessions",
                            json={"file": {"name": "1abc.pdb", "text": _fixture("altloc.pdb")}},
                            headers=api_env.auth())
    assert r.status_code == 201, r.text
    state = r.json()
    assert state["structures"][0]["atom_names"] == ["N", "CA", "C", "O", "CB"]
    assert "1 alternate location dropped; the editor keeps the location with the highest " \
           "occupancy" in state["notes"]


def test_a_poscar_named_file_opens_as_a_crystal(api_env):
    r = api_env.client.post("/api/v1/editor/sessions",
                            json={"file": {"name": "POSCAR", "text": _fixture("si.poscar")}},
                            headers=api_env.auth())
    assert r.status_code == 201, r.text
    assert r.json()["structures"][0]["lattice"][0] == [5.431, 0, 0]


def test_the_file_route_writes_the_active_structure_as_pdb(api_env):
    state = open_water(api_env)
    r = api_env.client.get(f"/api/v1/editor/sessions/{state['session_id']}/file",
                           params={"format": "pdb"}, headers=api_env.auth())
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["format"], body["file_name"]) == ("pdb", "water.pdb")
    assert "HETATM" in body["text"] and "UNL" in body["text"]


def test_the_file_route_refuses_poscar_without_a_lattice(api_env):
    state = open_water(api_env)
    r = api_env.client.get(f"/api/v1/editor/sessions/{state['session_id']}/file",
                           params={"format": "poscar"}, headers=api_env.auth())
    assert (r.status_code, r.json()["detail"]) == (
        422, "a POSCAR file needs a lattice; set one with cell first")


def test_fetch_is_refused_with_409_while_lookups_are_turned_off(api_env):
    r = api_env.client.patch("/api/v1/settings", json={"name_lookup": False},
                             headers=api_env.auth())
    assert r.status_code == 200, r.text
    r = api_env.client.get("/api/v1/editor/fetch", params={"pdb_id": "1L2Y"},
                           headers=api_env.auth())
    assert r.status_code == 409
    assert r.json()["detail"].startswith("lookups are turned off in the settings")


def test_answer_omits_unchanged_structures(api_env):
    state = open_water(api_env)
    url = f"/api/v1/editor/sessions/{state['session_id']}/commands"
    r = api_env.client.post(url, json={"line": "select index 1"}, headers=api_env.auth())
    assert r.json()["state"]["structures"] == [None]
    r = api_env.client.post(url, json={"line": "move index 1, 0.1 0 0"}, headers=api_env.auth())
    [moved] = r.json()["state"]["structures"]
    assert moved["entry_id"] == "m1" and moved["coordinates_angstrom"][0][0] == 0.1
    full = api_env.client.get(f"/api/v1/editor/sessions/{state['session_id']}",
                              headers=api_env.auth()).json()
    assert full["structures"][0]["entry_id"] == "m1"


def test_checks_skip_standard_residues():
    from pathlib import Path

    from qchem_workbench.chem.editing import chemistry_problems
    from qchem_workbench.structio.pdb import read_pdb

    fixture = Path(__file__).parent.parent / "fixtures" / "structures" / "classes.pdb"
    s = read_pdb(fixture.read_text(encoding="utf-8")).structures[0]
    problems = chemistry_problems(s)
    # Only the ethanol ligand (atoms 13 to 15) and the sodium ion are checked; without hydrogens
    # each of their atoms lacks bonds.
    assert {a for p in problems for a in p.atoms} <= {12, 13, 14, 17}
    assert problems and all(p.atoms for p in problems)


def test_a_sketched_ligand_is_added_with_a_logged_ligand_line(api_env):
    from rdkit import Chem
    from rdkit.Chem import AllChem

    mol = Chem.MolFromSmiles("CO")
    AllChem.Compute2DCoords(mol)
    state = open_water(api_env)
    r = api_env.client.post(f"/api/v1/editor/sessions/{state['session_id']}/ligand",
                            json={"molfile": Chem.MolToMolBlock(mol)}, headers=api_env.auth())
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["ok"], body["line"]) == (True, "ligand CO")
    [s] = body["state"]["structures"]
    assert len(s["elements"]) == 9 and s["groups"] == {"ligand": [3, 4, 5, 6, 7, 8]}


def test_a_sketch_rdkit_cannot_read_is_refused_with_422(api_env):
    state = open_water(api_env)
    r = api_env.client.post(f"/api/v1/editor/sessions/{state['session_id']}/ligand",
                            json={"molfile": "not a molfile"}, headers=api_env.auth())
    assert (r.status_code, r.json()["detail"]) == (
        422, "RDKit cannot read the sketch; draw the molecule again")


def test_the_state_reports_the_marked_reaction_coordinate_with_its_value_after_an_edit(api_env):
    browser = api_env.browser()
    sid = open_water(api_env, browser, headers={})["session_id"]

    def marked(line):
        return browser.post(f"/api/v1/editor/sessions/{sid}/commands",
                            json={"line": line}).json()["state"]["reaction_coordinate"]

    assert marked("select 1") is None
    assert marked("rc 1, 2")["atoms"] == [1, 2]
    assert marked("distance 1, 2, 1.25") == {"kind": "distance", "atoms": [1, 2], "value": 1.25}


def test_a_marked_dihedral_whose_atoms_an_edit_puts_in_line_is_reported_as_no_coordinate(api_env):
    browser = api_env.browser()
    peroxide = "4\n\nH 0 1 0\nO 0 0 0\nO 1.4 0 0\nH 1.4 0 1\n"
    sid = browser.post("/api/v1/editor/sessions",
                       json={"file": {"name": "h2o2.xyz", "text": peroxide}}).json()["session_id"]

    def marked(line):
        return browser.post(f"/api/v1/editor/sessions/{sid}/commands",
                            json={"line": line}).json()["state"]["reaction_coordinate"]

    assert marked("rc 1, 2, 3, 4")["kind"] == "dihedral"
    assert marked("angle 1, 2, 3, 180") is None
