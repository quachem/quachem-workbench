"""A result's summary for the command line and the API, with the same chemistry warnings,
minimum markings and gas-phase label as the interface (spec section 4, "Same chemistry checks").
The values are JSON-ready, so the command line can print the summary as it is."""

from dataclasses import asdict
from typing import Any

from ..core.methods_text import citations_for, methods_paragraph
from ..core.result import Result, is_stub


def result_summary(result: Result) -> dict[str, Any]:
    done = result.status == "completed"
    vib = result.vibrations
    warnings = [w for w in (vib.residual_gradient.warning if vib else None,
                            result.thermochemistry_warning) if w]
    return {
        "status": result.status,
        "phase": result.phase,
        "energy_hartree": result.energy_hartree,
        "is_minimum": vib.is_minimum if vib else None,
        "imaginary_count": vib.imaginary_count if vib else None,
        "warnings": warnings,
        "device": result.provenance.device,
        # enthalpy_hartree and gibbs_hartree are absolute totals that include E0.
        "thermochemistry": (result.thermochemistry.model_dump(mode="json")
                            if result.thermochemistry else None),
        "failure": result.failure.model_dump(mode="json") if result.failure else None,
        "methods_paragraph": methods_paragraph(result) if done else None,
        "citations": [asdict(c) for c in citations_for(result)] if done else [],
        "stand_in": is_stub(result),
    }
