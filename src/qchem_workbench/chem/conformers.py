"""Conformer search with RDKit for NMR sets: ETKDGv3 embeddings, a force-field optimisation, an
energy window and a bound on the number of conformers, with heavy-atom RMSD for duplicates
(docs/decisions.md, "NMR shifts, groups and conformers"; every setting provisional).

The search runs on the researcher's computer. It keeps the input's atom order, bonds and
stereochemistry; the input's own coordinates are not used as a conformer.
"""

import copy
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..core.defaults import Default
from ..core.errors import InputError
from ..core.molecule import Molecule
from ..core.setting import ResolvedSetting
from .prepare import EMBED_TIMEOUT_SECONDS, MAX_ATOMS
from .smiles import EMBED_SEED

KCAL_TO_KJ = 4.184  # thermochemical calorie

_EBEJER = ("Ebejer, Morris and Deane, J. Chem. Inf. Model. 2012, 52, 1146 (not yet checked "
           "against the full text; docs/decisions.md, \"NMR references and their programs\")")
_CREST = ("CREST's default (Pracht, Bohle and Grimme, Phys. Chem. Chem. Phys. 2020, 22, 7169; "
          "crest src/confparse.f90)")

CONFORMER_DEFAULTS: dict[str, Default] = {
    "embedding": Default(
        "ETKDGv3 with the workbench's fixed seed",
        "Wang, Witek, Landrum and Riniker, J. Chem. Inf. Model. 2020, 60, 2044; Riniker and "
        "Landrum, J. Chem. Inf. Model. 2015, 55, 2562"),
    "embeddings": Default("50 for at most 7 rotatable bonds, 200 for 8 to 12, 300 for more",
                          _EBEJER),
    "prune_rms_angstrom": Default(0.5, _EBEJER),
    "force_field": Default(
        "MMFF94, or UFF when MMFF94 has no parameters for an atom; 2000 iterations",
        "Halgren, J. Comput. Chem. 1996, 17, 490; the same choice as chem/prepare.py"),
    "energy_window_kj_mol": Default(
        25.0, "About 6 kcal/mol, " + _CREST + "; wide because force-field energies order "
        "conformers only roughly"),
    "max_conformers": Default(20, "Workbench choice: a bound on the number of quantum-chemistry "
                              "jobs per candidate"),
    "duplicate_rmsd_angstrom": Default(0.125, "rthr, " + _CREST),
    "duplicate_energy_kj_mol": Default(0.2092, "ethr (0.05 kcal/mol), " + _CREST),
}

FORCE_FIELD_ITERATIONS = 2000
_USER = "Set by the researcher"


class ConformerSettings(BaseModel):
    """The researcher's conformer settings; None takes the default."""

    model_config = ConfigDict(extra="forbid")

    energy_window_kj_mol: float | None = Field(default=None, gt=0, le=100)
    max_conformers: int | None = Field(default=None, ge=1, le=50)
    embeddings: int | None = Field(default=None, ge=1, le=1000)


@dataclass(frozen=True)
class Conformer:
    index: int  # 1-based, by force-field energy
    molecule: Molecule
    force_field_energy_kj_mol: float
    relative_energy_kj_mol: float


@dataclass(frozen=True)
class ConformerSearch:
    conformers: tuple[Conformer, ...]
    settings: dict[str, ResolvedSetting]
    rotatable_bonds: int
    embedded: int
    found_in_window: int
    force_field: Literal["MMFF94", "UFF"]
    rdkit_version: str
    warnings: tuple[str, ...]


def embeddings_for(rotatable_bonds: int) -> int:
    if rotatable_bonds <= 7:
        return 50
    return 200 if rotatable_bonds <= 12 else 300


def _resolve(settings: ConformerSettings, rotatable: int) -> dict[str, ResolvedSetting]:
    out = {}
    for key, d in CONFORMER_DEFAULTS.items():
        user = getattr(settings, key, None)
        if user is not None:
            out[key] = ResolvedSetting(value=user, origin="user", source=_USER, provisional=False)
        elif key == "embeddings":
            out[key] = ResolvedSetting(value=embeddings_for(rotatable), origin="default",
                                       source=f"{d.value}: {d.source}", provisional=True)
        else:
            out[key] = ResolvedSetting(value=copy.deepcopy(d.value), origin="default",
                                       source=d.source, provisional=d.provisional)
    return out


def _force_field_molecule(molecule: Molecule) -> Any:
    """An RDKit molecule with the structure's bonds, formal charges and stereochemistry from its
    coordinates, sanitised for the force fields."""
    from rdkit import Chem, rdBase
    from rdkit.Chem import rdDetermineBonds

    from .nmr_equivalence import _rdkit_molecule

    mol, _ = _rdkit_molecule(molecule)
    mol = Chem.RWMol(mol)
    try:
        # The stored bonds carry no formal charges, so a group that needs them (a nitro group's
        # N+ and O-) fails here and gets its charges from the coordinates below. RDKit would log
        # that expected failure as an error, so its log is blocked for this attempt only.
        with rdBase.BlockLogs():
            Chem.SanitizeMol(mol)
    except Exception:  # RDKit raises for valences that need formal charges
        mol = Chem.RWMol(_rdkit_molecule(molecule.model_copy(update={"bonds": None}))[0])
        try:
            rdDetermineBonds.DetermineBonds(mol, charge=molecule.charge)
            Chem.SanitizeMol(mol)
        except Exception as exc:
            raise InputError("RDKit cannot assign bond orders and charges to this structure, "
                             "so the workbench cannot search its conformers. Submit its "
                             "conformers as separate structures instead.") from exc
    Chem.AssignStereochemistryFrom3D(mol)
    return mol.GetMol()


def _molecule_at(template: Molecule, conf, name: str) -> Molecule:
    coords = tuple((float(p.x), float(p.y), float(p.z))
                   for p in (conf.GetAtomPosition(i) for i in range(len(template.elements))))
    return template.model_copy(update={"coordinates_angstrom": coords, "name": name})


def search_conformers(molecule: Molecule,
                      settings: ConformerSettings | None = None) -> ConformerSearch:
    """The conformers of `molecule` within the energy window, lowest force-field energy first,
    at most max_conformers of them."""
    import rdkit
    from rdkit.Chem import AllChem

    from .nmr_equivalence import rotatable_bonds

    settings = settings or ConformerSettings()
    if len(molecule.elements) > MAX_ATOMS:
        raise InputError(f"this structure has {len(molecule.elements)} atoms, which is more "
                         f"than {MAX_ATOMS} atoms, the most a conformer search takes")
    rotatable = rotatable_bonds(molecule)
    resolved = _resolve(settings, rotatable)
    mol = _force_field_molecule(molecule)
    params = AllChem.ETKDGv3()
    params.randomSeed = EMBED_SEED
    params.pruneRmsThresh = resolved["prune_rms_angstrom"].value
    params.timeout = EMBED_TIMEOUT_SECONDS
    warnings: list[str] = []
    ids = list(AllChem.EmbedMultipleConfs(mol, numConfs=resolved["embeddings"].value,
                                          params=params))
    if not ids:
        raise InputError("RDKit could not embed any conformer of this structure within "
                         f"{EMBED_TIMEOUT_SECONDS} seconds per conformer")
    if AllChem.MMFFHasAllMoleculeParams(mol):
        force_field: Literal["MMFF94", "UFF"] = "MMFF94"
        results = AllChem.MMFFOptimizeMoleculeConfs(mol, maxIters=FORCE_FIELD_ITERATIONS)
    else:
        force_field = "UFF"
        results = AllChem.UFFOptimizeMoleculeConfs(mol, maxIters=FORCE_FIELD_ITERATIONS)
    unconverged = sum(1 for not_converged, _ in results if not_converged)
    if unconverged:
        warnings.append(f"RDKit's force field did not converge for {unconverged} conformers; "
                        "the quantum-chemistry optimisation refines them.")
    energies = [(e * KCAL_TO_KJ, cid) for (_, e), cid in zip(results, ids, strict=True)]
    energies.sort()
    low = energies[0][0]
    window = resolved["energy_window_kj_mol"].value
    inside = [(e, cid) for e, cid in energies if e - low <= window]
    kept = inside[:resolved["max_conformers"].value]
    if rotatable == 0:
        kept = kept[:1]
        warnings.append("This molecule has no rotatable bonds, so the workbench uses one "
                        "conformer.")
    base = molecule.name or "conformer"
    conformers = tuple(
        Conformer(index=i, molecule=_molecule_at(molecule, mol.GetConformer(cid),
                                                 f"{base} conformer {i}"),
                  force_field_energy_kj_mol=e, relative_energy_kj_mol=e - low)
        for i, (e, cid) in enumerate(kept, 1))
    return ConformerSearch(conformers=conformers, settings=resolved, rotatable_bonds=rotatable,
                           embedded=len(ids), found_in_window=len(inside),
                           force_field=force_field, rdkit_version=rdkit.__version__,
                           warnings=tuple(warnings))


def _heavy(molecule: Molecule):
    from rdkit import Chem

    from .nmr_equivalence import _rdkit_molecule

    mol, _ = _rdkit_molecule(molecule)
    heavy = Chem.RemoveHs(mol, sanitize=False)
    heavy.UpdatePropertyCache(strict=False)
    return heavy


def heavy_atom_rmsd(a: Molecule, b: Molecule) -> float:
    """The RMSD of the heavy atoms after the best alignment, over the molecule's symmetry
    (RDKit's GetBestRMS)."""
    from rdkit.Chem import rdMolAlign

    return float(rdMolAlign.GetBestRMS(_heavy(a), _heavy(b)))


def same_conformer(a: Molecule, b: Molecule, energy_difference_kj_mol: float) -> bool:
    """Two optimised conformers are the same structure when their heavy-atom RMSD is below
    0.125 Å and their energies differ by less than 0.2092 kJ/mol (CREST's rthr and ethr)."""
    rmsd_limit = CONFORMER_DEFAULTS["duplicate_rmsd_angstrom"].value
    energy_limit = CONFORMER_DEFAULTS["duplicate_energy_kj_mol"].value
    return (abs(energy_difference_kj_mol) < energy_limit
            and heavy_atom_rmsd(a, b) < rmsd_limit)


def _bond_graph(molecule: Molecule) -> set[tuple[int, int]]:
    from .nmr_equivalence import _rdkit_molecule

    if molecule.bonds is not None:
        return {(min(i, j), max(i, j)) for i, j, _ in molecule.bonds}
    mol, _ = _rdkit_molecule(molecule)
    return {(min(b.GetBeginAtomIdx(), b.GetEndAtomIdx()), max(b.GetBeginAtomIdx(),
                                                              b.GetEndAtomIdx()))
            for b in mol.GetBonds()}


def check_same_molecule(a: Molecule, b: Molecule) -> None:
    """Refuse two structures as conformers of one molecule unless they have the same atoms in
    the same order and the same bond graph."""
    if a.elements != b.elements or a.charge != b.charge:
        raise InputError(f"{a.name or 'the first structure'} and {b.name or 'the second'} are "
                         "not conformers of one molecule: conformers need the same atoms in the "
                         "same order and the same charge")
    if _bond_graph(a) != _bond_graph(b):
        raise InputError(f"{a.name or 'the first structure'} and {b.name or 'the second'} have "
                         "the same atoms in the same order but different bonds, so they are not "
                         "conformers of one molecule")
