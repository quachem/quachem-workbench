"""The project folder layout (spec section 4, Storage).

<project>/project.json                  ProjectRecord, written once
<project>/sets/<set id>.json            JobSetRecord, written once
<project>/jobs/<job id>/job.json        JobSpec, written once
<project>/jobs/<job id>/events.jsonl    the job's events, appended
<project>/jobs/<job id>/script-inputs/  a script job's input files, written once
<project>/jobs/<job id>/bundle/         the job bundle; the runner writes bundle/output/
"""

from pathlib import Path

PROJECT_FILE = "project.json"
JOBS_DIR = "jobs"
SETS_DIR = "sets"
JOB_FILE = "job.json"
EVENTS_FILE = "events.jsonl"
BUNDLE_DIR = "bundle"
INPUTS_FOLDER = "script-inputs"
# A job folder is written under this prefix and renamed into place, so a crash never leaves a
# half-written job folder under its real name.
TMP_PREFIX = ".tmp-"


def job_dir(project_path: Path, job_id: str) -> Path:
    return project_path / JOBS_DIR / job_id


def set_file(project_path: Path, set_id: str) -> Path:
    return project_path / SETS_DIR / f"{set_id}.json"
