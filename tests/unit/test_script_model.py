import hashlib

import pytest

from qchem_workbench.core.errors import InputError
from qchem_workbench.core.script import ScriptJob, ScriptRequest, resolve_script

HELLO = "print('hello')\n"
HELLO_SHA = hashlib.sha256(HELLO.encode()).hexdigest()


def test_a_script_resolves_with_its_hash_the_cpu_and_the_provisional_one_day_limit():
    job = resolve_script(ScriptRequest(file="run.py"), HELLO, {})
    assert (job.name, job.sha256, job.device, job.time_limit_minutes.value,
            job.time_limit_minutes.provisional) == ("run.py", HELLO_SHA, "cpu", 1440, True)


def test_each_input_is_recorded_with_its_size_and_hash():
    job = resolve_script(ScriptRequest(file="run.py", inputs=["a.csv"]), HELLO, {"a.csv": b"1,2\n"})
    assert job.inputs[0].model_dump() == {
        "name": "a.csv", "bytes": 4, "sha256": hashlib.sha256(b"1,2\n").hexdigest()}


def test_a_time_limit_from_the_job_file_is_marked_as_the_researchers():
    job = resolve_script(ScriptRequest(file="run.py", time_limit_minutes=60), HELLO, {})
    assert (job.time_limit_minutes.value, job.time_limit_minutes.origin) == (60, "user")


@pytest.mark.parametrize("name", ["../x.py", "a/b.py", ".hidden.py", "run.txt", "x" * 101 + ".py"])
def test_a_script_name_outside_the_allowed_form_is_refused(name):
    with pytest.raises(InputError, match="letters, digits"):
        resolve_script(ScriptRequest(file=name), HELLO, {})


@pytest.mark.parametrize("name", ["../a.csv", "a/b.csv", ".env", "a b.csv"])
def test_an_input_name_outside_the_allowed_form_is_refused(name):
    with pytest.raises(InputError, match="letters, digits"):
        resolve_script(ScriptRequest(file="run.py", inputs=[name]), HELLO, {name: b""})


def test_a_script_over_256_kib_is_refused_with_the_limit_named():
    with pytest.raises(InputError, match="256 KiB"):
        resolve_script(ScriptRequest(file="run.py"), "#" * (256 * 1024 + 1), {})


def test_a_script_of_exactly_256_kib_is_accepted():
    job = resolve_script(ScriptRequest(file="run.py"), "#" * (256 * 1024), {})
    assert len(job.text) == 262144


def test_inputs_over_10_mib_together_are_refused():
    big = {f"f{i}.bin": b"0" * (3 * 1024 * 1024) for i in range(4)}
    with pytest.raises(InputError, match="10 MiB"):
        resolve_script(ScriptRequest(file="run.py", inputs=list(big)), HELLO, big)


def test_more_than_20_inputs_are_refused_with_the_limit_named():
    names = [f"f{i}.txt" for i in range(21)]
    with pytest.raises(InputError, match="20 input files"):
        resolve_script(ScriptRequest.model_construct(file="run.py", inputs=names, device="cpu",
                                                     time_limit_minutes=None),
                       HELLO, dict.fromkeys(names, b""))


def test_an_input_named_like_the_structure_file_is_refused():
    with pytest.raises(InputError, match="structure.xyz"):
        resolve_script(ScriptRequest(file="run.py", inputs=["structure.xyz"]), HELLO,
                       {"structure.xyz": b""})


def test_an_input_named_twice_is_refused():
    with pytest.raises(InputError, match="a.csv is named twice"):
        resolve_script(ScriptRequest(file="run.py", inputs=["a.csv", "a.csv"]), HELLO,
                       {"a.csv": b""})


def test_an_input_named_in_the_table_but_not_sent_is_refused():
    with pytest.raises(InputError, match="a.csv"):
        resolve_script(ScriptRequest(file="run.py", inputs=["a.csv"]), HELLO, {})


def test_an_input_sent_but_not_named_in_the_table_is_refused():
    with pytest.raises(InputError, match="extra.csv"):
        resolve_script(ScriptRequest(file="run.py"), HELLO, {"extra.csv": b""})


def test_a_script_job_whose_hash_does_not_match_its_text_is_refused():
    job = resolve_script(ScriptRequest(file="run.py"), HELLO, {})
    with pytest.raises(ValueError, match="SHA-256"):
        ScriptJob.model_validate({**job.model_dump(), "text": "print(2)\n"})


def test_a_stored_script_job_with_a_path_as_its_name_is_refused():
    job = resolve_script(ScriptRequest(file="run.py"), HELLO, {})
    with pytest.raises(ValueError, match="letters, digits"):
        ScriptJob.model_validate({**job.model_dump(), "name": "../run.py"})


def test_a_stored_script_job_round_trips_through_json():
    job = resolve_script(ScriptRequest(file="run.py", inputs=["a.csv"]), HELLO, {"a.csv": b"1\n"})
    assert ScriptJob.model_validate_json(job.model_dump_json()) == job
