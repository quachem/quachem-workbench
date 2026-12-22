"""The methods paragraph and citations of a QM/MM result, built from its provenance (QM/MM
design, "Presentation")."""

from .citations import CITATIONS, Citation
from .methods_text import _RUN, _TOKEN, STAND_IN_PARAGRAPH, _engine, _group, _level_sentences
from .qmmm_result import QmmmResult
from .result import is_stub

_FORCE_FIELDS = {
    "amber-ff14sb-tip3p": "the Amber ff14SB protein force field {cite:ff14sb} with the TIP3P "
                          "water model {cite:tip3p}",
    "amber-ff19sb-tip3p": "the Amber ff19SB protein force field {cite:ff19sb} with the TIP3P "
                          "water model {cite:tip3p}",
}


def _template(result: QmmmResult) -> str:
    prov = result.provenance
    quantum, links = len(prov.quantum_atoms), len(prov.boundary_bonds)
    if prov.force_field == "amber-prmtop":
        topology = prov.force_field_files[0] if prov.force_field_files else None
        environment = ("the parameters of the researcher's Amber topology"
                       + (f" ({topology.name}, SHA-256 {topology.sha256[:12]})" if topology
                          else ""))
    else:
        environment = _FORCE_FIELDS[prov.force_field]
    parts = [
        f"The calculation is a QM/MM calculation with electrostatic embedding, performed with "
        f"{_engine(result)} for the quantum region and OpenMM {prov.openmm_version} "
        "{cite:openmm8} for the classical region, run through Quachem Workbench "
        f"{prov.workbench_version}.",
        f"The quantum region of {quantum} atoms, with charge {prov.charge} and multiplicity "
        f"{prov.multiplicity}, was computed in the field of the point charges of every "
        f"classical atom, without a cutoff; the classical region was described with "
        f"{environment}.",
    ]
    if links:
        cut = "one covalent bond" if links == 1 else f"{links} covalent bonds"
        scheme = ("the redistributed charge and dipole scheme {cite:lin-truhlar-2005}"
                  if prov.boundary_scheme == "rcd" else
                  "the charge of each classical atom bonded to the quantum region removed (Z1)")
        parts.append(
            f"The boundary cuts {cut}; each was capped with a hydrogen link atom on the bond at "
            f"{prov.link_ratio:g} of its length {{cite:senn-thiel-2009}}, with {scheme}.")
    parts.extend(_level_sentences(result, None))
    if prov.task == "opt":
        moved = len(prov.movable_atoms) - quantum
        parts.append(f"The optimisation moved the quantum atoms and {moved} classical atoms "
                     "around them, and every other atom stayed fixed.")
    return " ".join(parts)


def qmmm_methods_paragraph(result: QmmmResult) -> str:
    """The methods paragraph of a QM/MM result: the embedding, the programs and versions, the
    force field or topology, the boundary and its scheme, the level of theory and the
    optimisation. A stub-engine result gets the stand-in notice."""
    if is_stub(result):
        return STAND_IN_PARAGRAPH
    return _RUN.sub(_group, _template(result))


def qmmm_citations(result: QmmmResult) -> list[Citation]:
    if is_stub(result):
        return []
    return [CITATIONS[k] for k in dict.fromkeys(_TOKEN.findall(_template(result)))]
