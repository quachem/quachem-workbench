"""Secondary structure assigned from backbone hydrogen bonds (structio/secondary.py), against
the assignments deposited with two PDB entries (tests/fixtures/protein/README.md)."""

from pathlib import Path

from qchem_workbench.core.protein import ProteinSystem
from qchem_workbench.structio.pdb import read_pdb
from qchem_workbench.structio.secondary import ASSIGNED_NOTE, assign_secondary
from qchem_workbench.structio.system import structure_of

PROTEIN = Path(__file__).parents[2] / "fixtures" / "protein"


def _code(name: str) -> str:
    result = read_pdb((PROTEIN / name).read_text(encoding="utf-8"))
    assert ASSIGNED_NOTE in result.notes
    residues = result.structures[0].annotations.residues
    return "".join({"helix": "H", "strand": "E", "none": "-"}[r.secondary] for r in residues)


def test_trp_cage_helix_lies_within_the_deposited_helix_asn1_to_asp9():
    # 1L2Y deposits HELIX 1 as Asn 1 to Asp 9 (an alpha-helix) and HELIX 2 as Gly 10 to Gly 15,
    # a 3-10 helix, which the editor's two classes leave as neither.
    assert _code("1l2y.pdb") == "-HHHHHHH------------"


def test_trpzip2_hairpin_strands_match_the_deposited_sheet():
    # 1LE1 deposits strands Trp 2 to Glu 5 and Lys 8 to Trp 11.
    assert _code("1le1.pdb") == "-EEEE--EEEE-"


def test_a_chain_without_a_complete_backbone_is_left_unassigned():
    s = read_pdb((Path(__file__).parents[2] / "fixtures" / "structures" / "gly_ala.pdb")
                 .read_text(encoding="utf-8")).structures[0]
    a = s.annotations
    assert assign_secondary(a.atom_names, a.residue_index, a.residues, s.coordinates) == \
        ["none"] * 3


def test_a_qmmm_system_gets_its_secondary_structure_assigned():
    text = (PROTEIN / "ala-dipeptide-water.system.json").read_text(encoding="utf-8")
    s = structure_of(ProteinSystem.model_validate_json(text))
    assert {r.secondary for r in s.annotations.residues} == {"none"}
