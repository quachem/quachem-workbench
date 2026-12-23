"""Which command covers each HTTP API operation (spec section 4: every operation in the
interface has a command). tests/invariants checks that every operation in the OpenAPI document
is listed here, in BROWSER_ONLY or in WINDOW_ONLY, and that each listed command exists."""

CLI_FOR = {
    "GET /api/v1/health": "qcw service status",
    "GET /api/v1/service": "qcw service status",
    "POST /api/v1/service/stop": "qcw service stop",
    "POST /api/v1/auth/browser-code": "qcw open",
    "GET /api/v1/projects": "qcw project list",
    "POST /api/v1/projects": "qcw project create",
    "POST /api/v1/projects/register": "qcw project register",
    "GET /api/v1/projects/{project}": "qcw project show",
    "PATCH /api/v1/projects/{project}": "qcw project rename",
    "POST /api/v1/submissions": "qcw submit",
    "POST /api/v1/submissions/{submission_id}/cancel-waiting": "qcw run",
    "GET /api/v1/jobs": "qcw jobs list",
    "GET /api/v1/job-entries": "qcw jobs grouped",
    "GET /api/v1/jobs/{job_id}": "qcw jobs show",
    "GET /api/v1/jobs/{job_id}/result": "qcw jobs result",
    "GET /api/v1/jobs/{job_id}/files": "qcw jobs files",
    "GET /api/v1/jobs/{job_id}/files/{path}": "qcw jobs files",
    "GET /api/v1/jobs/{job_id}/script": "qcw jobs script",
    "GET /api/v1/script-templates": "qcw scripts templates",
    "GET /api/v1/jobs/{job_id}/scale-factors": "qcw jobs scale-factors",
    "GET /api/v1/jobs/{job_id}/ir-annotations": "qcw jobs result",
    "PUT /api/v1/jobs/{job_id}/ir-annotations": "qcw jobs peaks",
    "GET /api/v1/jobs/{job_id}/uv-vis-annotations": "qcw jobs uv-vis-bands",
    "PUT /api/v1/jobs/{job_id}/uv-vis-annotations": "qcw jobs uv-vis-bands",
    "GET /api/v1/jobs/{job_id}/spectrum": "qcw jobs spectrum",
    "GET /api/v1/jobs/{job_id}/ts": "qcw jobs ts",
    "GET /api/v1/jobs/{job_id}/mode": "qcw jobs mode",
    "GET /api/v1/jobs/{job_id}/irc": "qcw jobs irc",
    "GET /api/v1/jobs/{job_id}/scan": "qcw jobs scan",
    "GET /api/v1/jobs/{job_id}/scan-csv": "qcw jobs scan",
    "POST /api/v1/jobs/{job_id}/ts-from-scan": "qcw jobs scan-guess",
    "POST /api/v1/sets/reaction": "qcw sets reaction-submit",
    "GET /api/v1/sets/{set_id}/reaction": "qcw sets barrier",
    "GET /api/v1/sets/{set_id}/reaction-annotations": "qcw sets reaction-choices",
    "PUT /api/v1/sets/{set_id}/reaction-annotations": "qcw sets reaction-choices",
    "GET /api/v1/jobs/{job_id}/nmr": "qcw jobs nmr-shifts",
    "POST /api/v1/jobs/{job_id}/nmr/reference": "qcw jobs nmr-reference",
    "GET /api/v1/jobs/{job_id}/nmr/export": "qcw jobs nmr-export",
    "GET /api/v1/jobs/{job_id}/nmr-annotations": "qcw jobs nmr-measured",
    "PUT /api/v1/jobs/{job_id}/nmr-annotations": "qcw jobs nmr-measured",
    "POST /api/v1/sets/nmr": "qcw sets nmr-submit",
    "GET /api/v1/sets/{set_id}/nmr": "qcw sets nmr-shifts",
    "GET /api/v1/sets/{set_id}/nmr-annotations": "qcw sets nmr-measured",
    "PUT /api/v1/sets/{set_id}/nmr-annotations": "qcw sets nmr-measured",
    "POST /api/v1/jobs/{job_id}/cancel": "qcw jobs cancel",
    "POST /api/v1/jobs/{job_id}/priority": "qcw jobs priority",
    "POST /api/v1/jobs/{job_id}/move": "qcw jobs move",
    "POST /api/v1/jobs/{job_id}/reschedule": "qcw jobs reschedule",
    "POST /api/v1/jobs/{job_id}/rerun": "qcw jobs rerun",
    "GET /api/v1/sets": "qcw sets list",
    "GET /api/v1/sets/{set_id}": "qcw sets show",
    "GET /api/v1/sets/{set_id}/comparison": "qcw sets show",
    "POST /api/v1/sets/{set_id}/spectrum-match": "qcw sets match",
    "POST /api/v1/sets/{set_id}/cancel": "qcw sets cancel",
    "POST /api/v1/sets/{set_id}/reschedule": "qcw sets reschedule",
    "GET /api/v1/targets": "qcw targets list",
    "PATCH /api/v1/targets/{name}": "qcw targets set",
    "GET /api/v1/settings": "qcw settings show",
    "PATCH /api/v1/settings": "qcw settings set",
    "PUT /api/v1/settings/email-password": "qcw settings email-password",
    # Turning it on only; the command refuses off, which only the workbench window may do.
    "PUT /api/v1/settings/agent-script-approval": "qcw settings agent-script-approval",
    # Switching off only; the command refuses on, which only the workbench window may do.
    "PUT /api/v1/settings/script-jobs": "qcw settings script-jobs",
    "GET /api/v1/approvals": "qcw approvals list",
    "POST /api/v1/index/rebuild": "qcw index rebuild",
    "GET /api/v1/events": "qcw jobs wait",
    "GET /api/v1/methods": "qcw methods",
    "POST /api/v1/molecules/prepare": "qcw molecule prepare",
    "GET /api/v1/lookup/name": "qcw molecule lookup",
    "POST /api/v1/molecules/check": "qcw molecule check",
    "GET /api/v1/basis-sets": "qcw basis list",
    "POST /api/v1/basis-sets/check": "qcw basis check",
    "POST /api/v1/validation-status/check": "qcw unvalidated",
    "POST /api/v1/molecules/depict": "qcw molecule draw",
    "GET /api/v1/service/start-mode": "qcw settings show",
    "PUT /api/v1/service/start-mode": "qcw service install",
    "GET /api/v1/projects/{project}/archive": "qcw project export",
    "GET /api/v1/jobs/{job_id}/paper": "qcw jobs export",
    "GET /api/v1/sets/{set_id}/paper": "qcw sets export",
    "GET /api/v1/editor/vocabulary": "qcw edit commands",
    "POST /api/v1/editor/sessions": "qcw edit run",
    "DELETE /api/v1/editor/sessions/{session_id}": "qcw edit run",
    "POST /api/v1/editor/sessions/{session_id}/commands": "qcw edit run",
    "POST /api/v1/editor/sessions/{session_id}/replay": "qcw edit run",
    "GET /api/v1/editor/sessions/{session_id}/export": "qcw edit run",
    # Remote targets (Plan 3, Task 14).
    "POST /api/v1/targets": "qcw targets add-slurm",
    "DELETE /api/v1/targets/{name}": "qcw targets remove",
    "POST /api/v1/targets/{name}/connect": "qcw targets connect",
    "POST /api/v1/targets/{name}/disconnect": "qcw targets disconnect",
    "POST /api/v1/targets/{name}/automation/key": "qcw targets automation key",
    "POST /api/v1/targets/{name}/automation/guard": "qcw targets automation guard",
    "POST /api/v1/targets/{name}/automation/check": "qcw targets automation check",
    "POST /api/v1/targets/{name}/image": "qcw targets image build",
    "POST /api/v1/targets/{name}/image/cancel": "qcw targets image cancel",
    "POST /api/v1/targets/{name}/environment/check": "qcw targets check-env",
    "POST /api/v1/targets/{name}/environment/setup": "qcw targets setup-env",
    "GET /api/v1/jobs/{job_id}/job-script": "qcw jobs job-script",
}

# Spec section 4: jobs above the approval limits wait for the researcher's approval in the
# interface, so the command line deliberately has no equivalent.
#
# The two download-link operations exist for the same reason in a different form: a browser starts a
# download by following a link, which cannot send the session key header, so the interface asks for
# a single-use link first. The command line sends its own header and downloads with
# GET /projects/{project}/archive (qcw project export), GET /jobs/{job_id}/paper (qcw jobs
# export) and GET /sets/{set_id}/paper (qcw sets export), so it has no use for a link.
BROWSER_ONLY = {
    "POST /api/v1/approvals/{job_id}/approve",
    "POST /api/v1/approvals/submissions/{submission_id}/approve",
    "POST /api/v1/approvals/{job_id}/reject",
    "PUT /api/v1/settings/approval",
    # Spec section 4: login prompts appear only in the workbench window, and trusting or
    # removing a host key is the researcher's decision.
    "GET /api/v1/auth/prompts",
    "POST /api/v1/auth/prompts/{prompt_id}/answer",
    "POST /api/v1/auth/prompts/{prompt_id}/cancel",
    "DELETE /api/v1/targets/{name}/host-key",
    "POST /api/v1/projects/{project}/archive-link",
    "POST /api/v1/jobs/{job_id}/paper-link",
    "POST /api/v1/sets/{set_id}/paper-link",
    "GET /api/v1/downloads/archive",
}

# The window's typed command line prompts for missing arguments, completes words, cancels with
# Escape and reloads its state; the command line runs whole command lines with qcw edit run.
WINDOW_ONLY = {
    "GET /api/v1/editor/sessions/{session_id}",
    "POST /api/v1/editor/sessions/{session_id}/input",
    "POST /api/v1/editor/sessions/{session_id}/cancel",
    "POST /api/v1/editor/sessions/{session_id}/complete",
}
