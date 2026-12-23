"""The methods paragraph and citations of a QM/MM result (core/qmmm_methods.py)."""

from test_qmmm_result import provenance, result

from qchem_workbench.core.qmmm_methods import qmmm_citations, qmmm_methods_paragraph


def test_methods_paragraph_names_embedding_link_atoms_and_rcd():
    text = qmmm_methods_paragraph(result())
    assert "QM/MM calculation with electrostatic embedding" in text
    assert "capped with a hydrogen link atom on the bond at 0.714 of its length" in text
    assert "the redistributed charge and dipole scheme (Lin and Truhlar, 2005)" in text


def test_methods_paragraph_names_force_field_and_openmm_version():
    text = qmmm_methods_paragraph(result())
    assert "OpenMM 8.6.1 (Eastman et al., 2024)" in text
    assert ("the Amber ff14SB protein force field (Maier et al., 2015) with the TIP3P water "
            "model (Jorgensen et al., 1983)") in text


def test_methods_paragraph_cites_lin_truhlar_for_rcd_only():
    rcd = [c.key for c in qmmm_citations(result())]
    z1 = [c.key for c in qmmm_citations(result(provenance=provenance(boundary_scheme="z1")))]
    assert "lin-truhlar-2005" in rcd
    assert "lin-truhlar-2005" not in z1
    assert "the charge of each classical atom bonded to the quantum region removed (Z1)" in \
        qmmm_methods_paragraph(result(provenance=provenance(boundary_scheme="z1")))


def test_methods_paragraph_names_researcher_topology_with_sha256():
    prov = provenance(force_field="amber-prmtop",
                      force_field_files=({"name": "complex.prmtop", "sha256": "d" * 64},))
    text = qmmm_methods_paragraph(result(provenance=prov))
    assert "the researcher's Amber topology (complex.prmtop, SHA-256 dddddddddddd)" in text
    assert "ff14SB" not in text
