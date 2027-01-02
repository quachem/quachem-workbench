"""The sentences that the interface, the command line and the exports show with a periodic result.
The job runner does not import this module, so a new entry in the validation registry leaves the
engine image valid."""

from collections.abc import Iterable

from .elements import ATOMIC_NUMBER
from .periodic import PERIODIC_METHODS
from .periodic_result import PHASE_LABEL, PeriodicResult
from .validation_status import VALIDATED_ELEMENTS

METALLIC_LABEL = "Metals are unvalidated. Please check your work."
# What the interface says beside a band gap from a semilocal functional.
SEMILOCAL_GAP_LABEL = ("{method} band gaps underestimate measured gaps; the HSE06 step gives a "
                       "closer estimate")
# What a reader needs beside the moments of a magnetic crystal.
MOMENT_LABEL = ("Atom moments are Mulliken spin populations in Bohr magnetons, which depend on the "
                "basis set")
SPACE_GROUP_LABEL = "The space group is that of the structure without its magnetic moments"
FIXED_TOTAL_LABEL = ("The total moment was fixed at the sum of the starting moments, because the "
                     "job has no smearing")
FREE_TOTAL_LABEL = "The total moment was free: with smearing both spins share one Fermi level"


def element_note(elements: Iterable[str]) -> str | None:
    """The note for elements outside the set validated for molecules, or None."""
    others = sorted(set(elements) - VALIDATED_ELEMENTS, key=lambda e: ATOMIC_NUMBER[e])
    if not others:
        return None
    return f"Crystals with {', '.join(others)} are unvalidated. Please check your work."


def labels(result: PeriodicResult) -> list[str]:
    """The sentences that accompany this result wherever it is shown or exported."""
    found = [PHASE_LABEL[result.phase]]
    if result.provenance.smearing is not None:
        found.append(METALLIC_LABEL)
    if result.final_structure is not None and (
            note := element_note(result.final_structure.elements)):
        found.append(note)
    if (magnetism := result.magnetism) is not None:
        found += [FIXED_TOTAL_LABEL if magnetism.total_moment_rule == "fixed"
                  else FREE_TOTAL_LABEL, MOMENT_LABEL]
        if result.space_group_final is not None:
            found.append(SPACE_GROUP_LABEL)
    if result.band_edges is not None:
        method = PERIODIC_METHODS[result.provenance.settings["method"].value]
        if not method.hybrid:
            found.append(SEMILOCAL_GAP_LABEL.format(method=method.display.split("-D3")[0]))
    return found
