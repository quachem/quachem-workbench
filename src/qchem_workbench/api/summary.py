"""A result's summary for the command line and the API, with the same chemistry warnings,
minimum markings and gas-phase label as the interface (spec section 4, "Same chemistry checks").
The values are JSON-ready, so the command line can print the summary as it is."""

from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

from ..core.methods_text import (
    citations_for,
    methods_paragraph,
    nmr_warnings,
    scf_warnings,
    ts_warnings,
    uv_vis_warnings,
)
from ..core.minimum import not_minimum_cause
from ..core.result import Result, is_stub
from ..core.spectrum import UvVisDisplay


def result_summary(result: Result, uv_vis_display: UvVisDisplay | None = None,
                   unvalidated: Sequence[str] = (), nmr_display: Any = None,
                   in_nmr_set: bool = False) -> dict[str, Any]:
    """The summary of `result`. `uv_vis_display` is the broadening width and shift saved with
    the job (None: the defaults), so the methods paragraph states the ones the job page draws
    with. `unvalidated` holds the notes of the job's unvalidated capabilities, which come last
    among the warnings (core/validation_status.py). `nmr_display` holds the conversions the
    job's NMR view uses (core/nmr_shifts.py, NmrDisplay), which the methods paragraph states;
    `in_nmr_set` leaves out the conformer warning for a job of an NMR set."""
    done = result.status == "completed" or result.keeps_ground_state
    vib = result.vibrations
    warnings = [w for w in (vib.residual_gradient.warning if vib else None,
                            result.thermochemistry_warning) if w]
    warnings += scf_warnings(result)
    warnings += ts_warnings(result)
    warnings += uv_vis_warnings(result)
    warnings += nmr_warnings(result, in_nmr_set=in_nmr_set)
    if result.provenance.device_warning:
        warnings.append(result.provenance.device_warning)
    warnings += list(unvalidated)
    return {
        "status": result.status,
        "phase": result.phase,
        "energy_hartree": result.energy_hartree,
        "is_minimum": vib.is_minimum if vib else None,
        "imaginary_count": vib.imaginary_count if vib else None,
        # What makes the structure not a minimum, as the interface and the command line name it.
        "not_minimum_cause": (not_minimum_cause(
            [f for f in vib.frequencies_cm1 if f < 0], not vib.residual_gradient.is_stationary)
            if vib and not vib.is_minimum else None),
        "warnings": warnings,
        "device": result.provenance.device,
        # enthalpy_hartree and gibbs_hartree are absolute totals that include E0.
        "thermochemistry": (result.thermochemistry.model_dump(mode="json")
                            if result.thermochemistry else None),
        "failure": result.failure.model_dump(mode="json") if result.failure else None,
        "methods_paragraph": (methods_paragraph(result, uv_vis_display, nmr_display) if done
                              else None),
        "citations": ([asdict(c) for c in citations_for(result, uv_vis_display, nmr_display)]
                      if done else []),
        "stand_in": is_stub(result),
        "ground_state_kept": result.keeps_ground_state,
        "failed_step": result.failed_step_name if result.keeps_ground_state else None,
    }
