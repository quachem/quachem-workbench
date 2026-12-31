"""The conformers of 1-butanol that the tests of NMR job sets share."""

from types import SimpleNamespace

from helpers import nmr_block, nmr_result_for

from qchem_workbench.chem.nmr_equivalence import equivalence_groups
from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.nmr_shifts import TmsConversion
from qchem_workbench.storage.records import NmrMember

HARTREE_KJ = 2625.499639479
BUTANOL = molecule_from_smiles("CCCCO", name="butanol")  # C0 C1 C2 C3 O4 H5..H14
GROUPS = equivalence_groups(BUTANOL).groups
TMS = TmsConversion(job_id="J-TMS", result_id="R-TMS",
                    level="B3LYP/pcSseg-2 at r2SCAN-3c structures", sigma_h_ppm=31.8,
                    sigma_c_ppm=184.0)
TMS_BOTH = {"H": TMS, "C": TMS}


def _result(molecule, isos, energy, gibbs, minimum=True):
    r = nmr_result_for(molecule, nmr_block(molecule, isos))
    thermo = SimpleNamespace(gibbs_hartree=gibbs, temperature_k=298.15) if gibbs else None
    return r.model_copy(update={"energy_hartree": energy, "thermochemistry": thermo,
                                "vibrations": SimpleNamespace(is_minimum=minimum)})


def two_conformers(dg_kj, atom5=(31.0, 30.0), second_minimum=True, same_structure=False,
                   second_failed=False):
    """Two conformers of 1-butanol whose Gibbs (and electronic) energies differ by dg_kj."""
    n = len(BUTANOL.elements)
    moved = BUTANOL if same_structure else BUTANOL.with_coordinates(
        [(x, y, z + (0.4 if i == 0 else 0.0))
         for i, (x, y, z) in enumerate(BUTANOL.coordinates_angstrom)])
    isos1 = [30.0] * n
    isos2 = [30.0] * n
    isos1[5], isos2[5] = atom5
    e1, e2 = -233.0, -233.0 + dg_kj / HARTREE_KJ
    first = _result(BUTANOL, isos1, e1, e1 + 0.1)
    second = _result(moved, isos2, e2, e2 + 0.1 if second_minimum else None,
                     minimum=second_minimum)
    m1 = NmrMember(job_id="J1", candidate="butanol", conformer=1, source="conformer-search")
    m2 = NmrMember(job_id="J2", candidate="butanol", conformer=2, source="conformer-search")
    if second_failed:
        return [(m1, first, "finished"), (m2, None, "failed")]
    return [(m1, first, "finished"), (m2, second, "finished")]
