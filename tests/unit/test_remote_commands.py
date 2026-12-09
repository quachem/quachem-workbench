import pytest

from qchem_workbench.remote.commands import (
    RemoteFacts,
    UnsafeCommand,
    allowed_on_automation,
    job_dir,
    parse_probe,
    probe_command,
    sacct,
    sbatch,
    scancel,
    scontrol_nice,
    scontrol_show,
    scontrol_start_time,
    squeue,
    tar_out,
    to_command,
    untar_into,
    ws,
)

ROOT = "/home/clg_test/qcw"
JOB = "0f8fad5b-d9cb-469f-a165-70867728950e"
JOB_DIR = f"{ROOT}/jobs/{JOB}"


def test_each_command_is_the_documented_word_list():
    assert job_dir(ROOT, JOB) == JOB_DIR
    assert sbatch(ROOT, JOB) == ["sbatch", "--parsable", f"{JOB_DIR}/job.sh"]
    assert sbatch(ROOT, JOB, 3600) == ["sbatch", "--parsable", "--begin=now+3600",
                                       f"{JOB_DIR}/job.sh"]
    assert squeue("clg_test") == ["squeue", "-u", "clg_test", "-h", "-o", "%i:%j:%T:%r"]
    assert sacct(["4242", "4243"]) == ["sacct", "-j", "4242,4243", "-n", "-P", "-o",
                                       "JobID,JobName,State,ExitCode,Reason"]
    assert sacct(["4242"], steps=False) == ["sacct", "-j", "4242", "-X", "-n", "-P", "-o",
                                            "JobID,JobName,State,ExitCode,Reason"]
    assert scontrol_show("4242") == ["scontrol", "-o", "show", "job", "4242"]
    assert scancel("4242") == ["scancel", "4242"]
    assert scontrol_start_time("4242", 7200) == ["scontrol", "update", "JobId=4242",
                                                 "StartTime=now+7200"]
    assert scontrol_start_time("4242", None) == ["scontrol", "update", "JobId=4242",
                                                 "StartTime=now"]
    assert scontrol_nice("4242", 5) == ["scontrol", "update", "JobId=4242", "Nice=5"]
    assert untar_into(JOB_DIR) == ["tar", "-xf", "-", "-C", JOB_DIR]
    assert tar_out(JOB_DIR) == ["tar", "-cf", "-", "-C", JOB_DIR, "output", "qcw-state"]
    assert ws(ROOT, JOB, "status") == ["sh", f"{JOB_DIR}/qcw-ws.sh", "status"]


def test_a_command_is_its_words_joined_by_single_spaces():
    assert to_command(squeue("clg_test")) == "squeue -u clg_test -h -o %i:%j:%T:%r"


@pytest.mark.parametrize("word", ["a b", "$(id)", "a;b", "`x`", "a|b", "a'b", "", "~/x"])
def test_a_word_outside_the_safe_set_is_refused_before_it_is_sent(word):
    with pytest.raises(UnsafeCommand):
        to_command(["scancel", word])


@pytest.mark.parametrize("nice", [-1, 10001, 2.5])
def test_a_nice_value_outside_zero_to_the_limit_is_refused(nice):
    with pytest.raises(UnsafeCommand):
        scontrol_nice("4242", nice)


def test_a_job_folder_needs_a_job_id_in_uuid_form():
    with pytest.raises(UnsafeCommand, match="job ID"):
        job_dir(ROOT, "../../etc")


ALLOWED = [
    ["mkdir", "-p", JOB_DIR],
    ["tar", "-xf", "-", "-C", JOB_DIR],
    ["tar", "-cf", "-", "-C", JOB_DIR, "output", "qcw-state"],
    ["sbatch", "--parsable", f"{JOB_DIR}/job.sh"],
    ["sbatch", "--parsable", "--begin=now+3600", f"{JOB_DIR}/job.sh"],
    ["squeue", "-u", "clg_test", "-h", "-o", "%i:%j:%T:%r"],
    ["sacct", "-j", "4242,4243", "-n", "-P", "-o", "JobID,JobName,State,ExitCode,Reason"],
    ["sacct", "-j", "4242,4243", "-X", "-n", "-P", "-o", "JobID,JobName,State,ExitCode,Reason"],
    ["scancel", "4242"],
    ["scontrol", "-o", "show", "job", "4242"],
    ["scontrol", "update", "JobId=4242", "StartTime=now+7200"],
    ["scontrol", "update", "JobId=4242", "StartTime=now"],
    ["scontrol", "update", "JobId=4242", "Nice=10000"],
    ["tail", "-c", "+1", f"{JOB_DIR}/output/progress.jsonl"],
    ["tail", "-c", "+48211", f"{JOB_DIR}/output/progress.jsonl"],
]
REFUSED = [
    ["mkdir", "-p", f"{ROOT}/jobs"],
    ["mkdir", "-p", "/home/clg_test/other/jobs/" + JOB],
    ["tar", "-xf", "-", "-C", ROOT],
    ["tar", "-cf", "-", "-C", JOB_DIR, "output", "qcw-state", "/etc/passwd"],
    ["sbatch", f"{JOB_DIR}/job.sh"],
    ["sbatch", "--parsable", "/tmp/job.sh"],
    ["sbatch", "--parsable", "--begin=2026-12-01T00:00", f"{JOB_DIR}/job.sh"],
    ["sbatch", "--parsable", "--wrap=id", f"{JOB_DIR}/job.sh"],
    ["squeue", "-u", "someone_else", "-h", "-o", "%i:%j:%T:%r"],
    ["squeue"],
    ["sacct", "-j", "4242;rm", "-X", "-n", "-P", "-o", "JobID,JobName,State,ExitCode,Reason"],
    ["sacct", "-a", "-X", "-n", "-P", "-o", "JobID,JobName,State,ExitCode,Reason"],
    ["scancel", "-u", "clg_test"],
    ["scontrol", "update", "JobId=4242", "TimeLimit=99:00:00"],
    ["scontrol", "update", "JobId=4242", "Nice=10001"],
    ["scontrol", "update", "JobId=4242", "Nice=-5"],
    ["scontrol", "update", "JobId=4242", "StartTime=2026-12-01T00:00:00"],
    ["scontrol", "update", "JobId=4242,4243", "Nice=5"],
    ["scontrol", "update", "4242", "Nice=5"],
    ["rm", "-rf", JOB_DIR],
    ["tail", "-c", "+1", "/etc/passwd"],
    ["tail", "-c", "+1", f"{JOB_DIR}/output/result.json"],
    ["tail", "-c", "+1", f"{ROOT}/jobs/output/progress.jsonl"],
    ["tail", "-n", "+1", f"{JOB_DIR}/output/progress.jsonl"],
    ["tail", "-c", "1", f"{JOB_DIR}/output/progress.jsonl"],
    ["tail", "-c", "+0x1", f"{JOB_DIR}/output/progress.jsonl"],
    ["tail", "-f", "-c", "+1", f"{JOB_DIR}/output/progress.jsonl"],
    ["bash", "-lc", "id"],
    ["sh", f"{JOB_DIR}/qcw-ws.sh", "status"],
]


@pytest.mark.parametrize("argv", ALLOWED)
def test_the_automation_grammar_allows_each_command_the_executor_sends(argv):
    assert allowed_on_automation(argv, ROOT, "clg_test") is True


@pytest.mark.parametrize("argv", REFUSED)
def test_the_automation_grammar_refuses_every_other_command(argv):
    assert allowed_on_automation(argv, ROOT, "clg_test") is False


def test_the_probe_is_a_bash_login_command_that_loads_the_modules_first():
    command = probe_command(("apptainer/1.4.5",), f"{ROOT}/images/x.sif")
    assert command.startswith("bash -lc '# qcw-probe 1\nmodule load apptainer/1.4.5 ")
    assert f"stat -c %s:%Y {ROOT}/images/x.sif" in command


def test_the_probe_looks_for_srun_enroot_and_mksquashfs_among_the_tools():
    command = probe_command((), f"{ROOT}/images/x.sqsh")
    assert ("for c in sbatch squeue sacct scancel scontrol srun tar apptainer enroot "
            "mksquashfs docker setsid nvidia-smi; do") in command
    assert f"stat -c %s:%Y {ROOT}/images/x.sqsh" in command


def test_the_probe_output_gives_the_user_cpus_tools_gpus_and_image():
    out = ("user=clg_test\ncpus=32\ntool=sbatch\ntool=squeue\ntool=sacct\ntool=tar\n"
           "tool=apptainer\ngpu=0\ngpu=1\nimage_stat=1048576:1764000000\n"
           "image_digest=sha256:" + "a" * 64 + "\n")
    assert parse_probe(out) == RemoteFacts(
        user="clg_test", cpus=32, tools=frozenset({"sbatch", "squeue", "sacct", "tar",
                                                   "apptainer"}),
        gpus=("0", "1"), image_stat="1048576:1764000000", image_digest="sha256:" + "a" * 64)


def test_the_probe_reports_the_architecture_and_whether_ghcr_answers():
    facts = parse_probe("user=ada\ncpus=8\narch=aarch64\nregistry=401\n")
    assert (facts.arch, facts.registry_reachable) == ("aarch64", True)


def test_a_registry_check_that_got_no_answer_reports_ghcr_unreachable():
    facts = parse_probe("user=ada\ncpus=8\narch=x86_64\nregistry=000\n")
    assert (facts.arch, facts.registry_reachable) == ("x86_64", False)


def test_a_probe_from_before_these_checks_gives_none():
    facts = parse_probe("user=ada\ncpus=8\n")
    assert (facts.arch, facts.registry_reachable) == (None, None)


def test_the_probe_asks_uname_and_ghcr_with_a_short_timeout_only_when_curl_exists():
    command = probe_command((), None)
    assert "uname -m" in command
    assert ("if command -v curl >/dev/null 2>&1; then printf '\"'\"'registry=%s\\n'\"'\"' "
            "\"$(curl -s -o /dev/null -w %{http_code} --max-time 10 https://ghcr.io/v2/)\"; "
            "fi") in command
