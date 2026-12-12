"""GET /jobs/{job_id}/job-script: the batch or launch script the workbench wrote for a remote
job, which the job page shows as "View job script"."""

from test_api_scripts import _get, _submit


def test_the_job_script_route_returns_the_script_kept_beside_the_bundle(api_env):
    job_id = _submit(api_env)
    folder = api_env.ctx.storage.bundle_dir(job_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "job.sh").write_bytes(b"#!/bin/bash\nmodule load python/3.12.4\n")
    response = _get(api_env, f"/jobs/{job_id}/job-script")
    assert response.status_code == 200
    assert response.json() == {"job_id": job_id,
                               "text": "#!/bin/bash\nmodule load python/3.12.4\n"}


def test_a_job_without_a_job_script_answers_404(api_env):
    job_id = _submit(api_env)
    response = _get(api_env, f"/jobs/{job_id}/job-script")
    assert response.status_code == 404
    assert "only jobs sent to an SSH or Slurm target have one" in response.json()["detail"]
