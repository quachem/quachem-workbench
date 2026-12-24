"""Protein preparation as a job (QM/MM design, "The preparation job").

A preparation job takes a PDB or mmCIF file and writes a ProteinSystem for QM/MM: PDBFixer adds
missing heavy atoms of present residues, PROPKA 3 predicts residue pKa values and the job picks
each titratable residue's state at the chosen pH, OpenMM's Modeller adds hydrogens and a layer of
TIP3P water, and a restrained minimisation relaxes the hydrogens and water. The result lists the
pKa values and states, the chain breaks and the warnings.
"""


from pydantic import BaseModel, ConfigDict, Field, model_validator

from .protein import FORCE_FIELDS, ForceFieldName
from .qmmm_job import QmmmFile

PREPARE_DIR = "prepare"
MAX_STRUCTURE_BYTES = 12 * 1024 * 1024
STRUCTURE_SUFFIXES = (".pdb", ".cif")
# Provisional workbench choices (QM/MM design, "Defaults").
DEFAULT_PH = 7.0
WATER_LAYER_ANGSTROM = 8.0
RESTRAINT_KJ_PER_MOL_A2 = 41.84  # 10 kcal/mol/Å², on heavy atoms
TITRATABLE_STATES: dict[str, tuple[str, ...]] = {
    "ASP": ("ASP", "ASH"), "GLU": ("GLU", "GLH"), "LYS": ("LYS", "LYN"),
    "HIS": ("HIE", "HID", "HIP"), "CYS": ("CYS", "CYM"),
}


class ResidueState(BaseModel):
    """A researcher's choice of state for one residue, for example A:57 HID."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    chain: str
    residue_number: int
    state: str

    @model_validator(mode="after")
    def _known(self) -> "ResidueState":
        known = {s for states in TITRATABLE_STATES.values() for s in states}
        if self.state not in known:
            raise ValueError(f"the state {self.state!r} is not one of {', '.join(sorted(known))}")
        return self


class PrepareRequest(BaseModel):
    """The [prepare] table of a job file."""

    model_config = ConfigDict(extra="forbid")

    structure: str
    ph: float = Field(default=DEFAULT_PH, ge=0, le=14)
    remove_waters: bool = False
    force_field: ForceFieldName = "amber-ff14sb-tip3p"
    states: list[ResidueState] = Field(default_factory=list)

    @model_validator(mode="after")
    def _checks(self) -> "PrepareRequest":
        if not self.structure.lower().endswith(STRUCTURE_SUFFIXES):
            raise ValueError("the structure must be a .pdb or .cif file")
        if self.force_field not in FORCE_FIELDS or self.force_field == "amber-prmtop":
            raise ValueError("a preparation uses amber-ff14sb-tip3p or amber-ff19sb-tip3p")
        return self


class PrepareJob(BaseModel):
    """The preparation part of a job record and bundle: the request and the structure file's
    SHA-256; the job folder and the bundle keep the file in prepare/."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    request: PrepareRequest
    structure: QmmmFile

    def files(self, inputs, job_id: str) -> dict[str, bytes]:
        return {f"{PREPARE_DIR}/{self.structure.name}":
                self.structure.check(inputs.get(self.structure.name), job_id)}


def state_at_ph(residue: str, pka: float | None, ph: float) -> str | None:
    """The state of a titratable residue at this pH from its pKa: protonated when the pKa is
    above the pH. None leaves the choice to OpenMM (a neutral His, whose tautomer OpenMM picks
    by its hydrogen-bond rule)."""
    if pka is None:
        return None
    protonated = pka > ph
    return {"ASP": "ASH" if protonated else "ASP", "GLU": "GLH" if protonated else "GLU",
            "LYS": "LYS" if protonated else "LYN", "HIS": "HIP" if protonated else None,
            "CYS": "CYS" if protonated else "CYM"}.get(residue)
