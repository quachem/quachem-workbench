"""Write the mock API's results: web/app/src/api/mock/results.json.

Run from the repository root:
    python -m uv run --extra app python web/app/scripts/make_mock_results.py

Every result comes from the workbench's stub engine (executors/stub.py), exactly as the
service's "stub" target writes them, so the mock shows what a demonstration against the service
shows: stand-in values, labelled as such, with no citations. Two cases the stub engine does not
produce on its own, a structure that is not a minimum and a failed calculation, are made from
stub results and keep the stub engine's provenance, so they are labelled too. Result IDs and
finishing times are fixed, so the file only changes when the models do.
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from qchem_workbench.api.summary import result_summary
from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.bundle import EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import Failure, OptimisationStep, Result, Vibrations
from qchem_workbench.core.uvvis import UvVisRequest
from qchem_workbench.executors.stub import _DIGEST, STUB_IMAGE, stub_result

OUT = Path(__file__).resolve().parents[1] / "src" / "api" / "mock" / "results.json"
STARTED = datetime(2026, 11, 24, 2, 0, 0, tzinfo=UTC)
FINISHED = datetime(2026, 11, 24, 2, 0, 5, tzinfo=UTC)
WATER = Molecule.from_xyz("O 0.0000 0.0000 0.1173\nH 0.0000 0.7572 -0.4692\n"
                          "H 0.0000 -0.7572 -0.4692", name="water")


NMR_OUT = OUT.parent / "nmr.json"


def stub(job_id: str, molecule: Molecule, task: Task, uv_vis: UvVisRequest | None = None,
         nmr: dict | None = None, **request) -> Result:
    bundle = JobBundle(job_id=job_id, created_at=STARTED, molecule=molecule,
                       calculation=resolve(CalculationRequest(task=task, uv_vis=uv_vis, nmr=nmr,
                                                              **request)),
                       image=EngineImage(reference=STUB_IMAGE, digest=_DIGEST), target="stub",
                       route="interface")
    result = stub_result(bundle, STARTED)
    provenance = result.provenance.model_copy(update={"finished_at": FINISHED})
    return result.model_copy(update={"result_id": f"r-{job_id}", "provenance": provenance})


MENTHOL_CONFORMERS = 3


def nmr_results() -> dict[str, Result]:
    """The NMR demo: a 2-butanone job with an NMR step, its TMS reference, and the conformers of
    (-)-menthol from the workbench's conformer search, the last of which failed."""
    from qchem_workbench.chem.conformers import ConformerSettings, search_conformers

    out = {"job-butanone-nmr": stub("job-butanone-nmr",
                                    molecule_from_smiles("CCC(C)=O", name="2-butanone"),
                                    Task.OPT_FREQ, nmr={}),
           # The reference the service submits for an opt-freq job: an optimisation on the
           # job's grid (jobs/references.py, reference_request).
           "job-tms-nmr": stub("job-tms-nmr", molecule_from_smiles("C[Si](C)(C)C", name="TMS"),
                               Task.OPT, nmr={}, grid_level=5)}
    menthol = molecule_from_smiles("CC(C)[C@@H]1CC[C@@H](C)C[C@H]1O", name="menthol")
    found = search_conformers(menthol, ConformerSettings(max_conformers=MENTHOL_CONFORMERS + 1))
    for c in found.conformers[:MENTHOL_CONFORMERS + 1]:
        job_id = f"job-menthol-{c.index}"
        out[job_id] = stub(job_id, c.molecule, Task.OPT_FREQ, nmr={})
    last = f"job-menthol-{len(found.conformers[:MENTHOL_CONFORMERS + 1])}"
    if len(found.conformers) > 1:
        r = out[last]
        out[last] = Result(result_id=r.result_id, job_id=last, status="failed",
                           failure=Failure(reason="scf_not_converged",
                                           message="the SCF did not converge in 100 cycles"),
                           provenance=r.provenance)
    return out


def nmr_views(results: dict[str, Result]) -> dict:
    """What the service's NMR routes answer for the demo, computed with the service's own code:
    the 2-butanone job's shifts for each conversion, and the menthol set's average."""
    from qchem_workbench.api.nmr import PAIRING_NOTE, nmr_set_sentences
    from qchem_workbench.chem.nmr_equivalence import GROUPING_SOURCE, equivalence_groups
    from qchem_workbench.core.nmr_level import level_of_result
    from qchem_workbench.core.nmr_sets import average_candidate
    from qchem_workbench.core.nmr_shifts import choose_conversions, shifts_for, tms_conversion
    from qchem_workbench.storage.records import JobSetRecord, NmrMember, NmrSetInfo

    job = results["job-butanone-nmr"]
    tms = tms_conversion(results["job-tms-nmr"], "job-tms-nmr", level_of_result(job))
    grouping = equivalence_groups(job.final_molecule)
    jobs = {}
    for policy in ("auto", "tms", "regression"):
        conversions, notes = choose_conversions(job, policy=policy, tms=tms, engine="stub")
        shifts = shifts_for(job, conversions, grouping.groups, job_id="job-butanone-nmr",
                            rdkit_version=grouping.rdkit_version,
                            grouping_source=GROUPING_SOURCE, warnings=grouping.warnings,
                            notes=notes)
        jobs[policy] = {**shifts.model_dump(mode="json"), "published": [],
                        "reference_job_id": "job-tms-nmr", "reference_state": "finished",
                        "match": {"H": None, "C": None}}
    members = []
    rows = []
    count = sum(1 for k in results if k.startswith("job-menthol-"))
    for i in range(1, count + 1):
        job_id = f"job-menthol-{i}"
        member = NmrMember(job_id=job_id, candidate="menthol", conformer=i,
                           source="conformer-search")
        members.append(member)
        r = results[job_id]
        rows.append((member, r, "finished" if r.status == "completed" else "failed"))
    lowest = min((r for _, r, _ in rows if r.status == "completed"),
                 key=lambda r: r.energy_hartree)
    set_tms = tms_conversion(results["job-tms-nmr"], "job-tms-nmr", level_of_result(lowest))
    conversions, _ = choose_conversions(lowest, policy="auto", tms=set_tms, engine="stub")
    average = average_candidate("menthol", rows, conversions, job_id="set-menthol-nmr")
    record = JobSetRecord(set_id="set-menthol-nmr", project_id="prj-thesis",
                          name="menthol, conformers", created_at=STARTED, route="interface",
                          job_ids=tuple(m.job_id for m in members), kind="nmr",
                          nmr=NmrSetInfo(candidates=("menthol",), members=tuple(members)))
    return {"jobs": {"job-butanone-nmr": jobs},
            "sets": {"set-menthol-nmr": {
                "set_id": "set-menthol-nmr", "candidates": [average.model_dump(mode="json")],
                "ranking": [], "ranked_by": None, "notes": [],
                "methods_sentences": nmr_set_sentences(record),
                "members": [m.model_dump(mode="json") for m in members]}},
            "pairing_note": PAIRING_NOTE}


def build() -> dict[str, dict]:
    results = {
        "job-water": stub("job-water", WATER, Task.OPT_FREQ),
        "job-acetaldehyde": stub(
            "job-acetaldehyde", molecule_from_smiles("CC=O", name="acetaldehyde"), Task.OPT_FREQ),
        "job-vinyl-alcohol": stub(
            "job-vinyl-alcohol", molecule_from_smiles("C=CO", name="vinyl alcohol"), Task.OPT_FREQ),
        "job-oxirane": stub(
            "job-oxirane", molecule_from_smiles("C1CO1", name="oxirane"), Task.OPT_FREQ),
    }
    # The water optimisation's steps, so the job page shows an optimisation: realistic energies
    # for a water optimisation, with gradients that fall below the thresholds.
    water_steps = (OptimisationStep(step=1, energy_hartree=-76.41888939063364,
                                    max_gradient_hartree_per_bohr=6.2e-3,
                                    rms_gradient_hartree_per_bohr=4.4e-3),
                   OptimisationStep(step=2, energy_hartree=-76.41892031559041,
                                    max_gradient_hartree_per_bohr=7.9e-4,
                                    rms_gradient_hartree_per_bohr=5.6e-4),
                   OptimisationStep(step=3, energy_hartree=-76.41892104165714,
                                    max_gradient_hartree_per_bohr=1.0e-4,
                                    rms_gradient_hartree_per_bohr=7.3e-5))
    results["job-water"] = results["job-water"].model_copy(update={
        "optimisation_steps": len(water_steps), "optimisation_trajectory": water_steps})
    # A structure that is not a minimum: one imaginary mode, so no thermochemistry.
    constrained = WATER.model_copy(update={"name": "water, constrained"})
    base = stub("job-not-minimum", constrained, Task.FREQ)
    vib = base.vibrations
    results["job-not-minimum"] = base.model_copy(update={
        "vibrations": Vibrations(frequencies_cm1=(-412.3, *vib.frequencies_cm1[1:]),
                                 ir_intensities_km_mol=vib.ir_intensities_km_mol,
                                 residual_gradient=vib.residual_gradient),
        "thermochemistry": None})
    # A finished UV-Vis job: the stub engine's stand-in excited states, in ethanol.
    results["job-acetophenone-uvvis"] = stub(
        "job-acetophenone-uvvis", molecule_from_smiles("CC(=O)c1ccccc1", name="acetophenone"),
        Task.OPT_FREQ, UvVisRequest(solvent="ethanol"))
    # A failed calculation, with the engine's reason and suggestions.
    failed = stub("job-scf-failed", WATER, Task.SINGLE_POINT)
    results["job-scf-failed"] = Result(
        result_id="r-job-scf-failed", job_id="job-scf-failed", status="failed",
        failure=Failure(reason="scf_not_converged",
                        message="the SCF did not converge in 100 cycles",
                        suggestions=("Check the charge and the structure.",
                                     "Start from a cleaned-up geometry."),
                        last_energy_hartree=-76.2),
        provenance=failed.provenance.model_copy(update={"route": "cli", "actor": "claude-code"}))
    # A UV-Vis step that failed after its opt-freq finished: the ground-state results stay.
    step = stub("job-uvvis-step-failed", WATER, Task.OPT_FREQ)
    results["job-uvvis-step-failed"] = step.model_copy(update={
        "status": "failed",
        "failure": Failure(reason="excited_states_not_converged",
                           message="3 of 5 excited states converged",
                           suggestions=("Ask for fewer states or loosen the convergence.",))})
    results.update(nmr_results())
    # Validate every result as the service would read it.
    results = {k: Result.model_validate_json(v.model_dump_json()) for k, v in results.items()}
    return {
        job_id: {"job_id": job_id,
                 "summary": result_summary(r, nmr_display=_nmr_display(r, results)),
                 "result": r.model_dump(mode="json")}
        for job_id, r in results.items()
    }


def _nmr_display(result: Result, results: dict[str, Result]):
    """The conversions the demo's NMR view uses (TMS for every job with shieldings)."""
    from qchem_workbench.core.nmr_level import level_of_result
    from qchem_workbench.core.nmr_shifts import NmrDisplay, tms_conversion

    if result.nmr is None or result.job_id == "job-tms-nmr":
        return None
    tms = tms_conversion(results["job-tms-nmr"], "job-tms-nmr", level_of_result(result))
    return NmrDisplay(conversions={"H": tms, "C": tms})


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    data = build()
    OUT.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                   newline="\n")
    views = nmr_views({k: Result.model_validate(v["result"]) for k, v in data.items()})
    NMR_OUT.write_text(json.dumps(views, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                       newline="\n")
    print(f"wrote {len(data)} stub-engine results to {OUT}", file=sys.stderr)
