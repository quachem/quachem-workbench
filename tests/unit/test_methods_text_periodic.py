"""The methods paragraph, the summary and the CSV files of a periodic result."""

import pytest
from periodic_cases import BN_LAYER, MGO, periodic_result

from qchem_workbench.core.periodic_exports import bands_csv, dos_csv
from qchem_workbench.core.periodic_methods import (
    periodic_citations,
    periodic_methods_paragraph,
)
from qchem_workbench.core.periodic_summary import periodic_summary_lines
from qchem_workbench.core.spectrum_files import NoSpectrum


def test_the_paragraph_of_a_silicon_cell_relaxation():
    result = periodic_result(request={"task": "relax-cell"})
    assert periodic_methods_paragraph(result) == (
        "The periodic solid was computed with PySCF 2.15.1 (Sun et al., 2020), run through "
        "Quachem Workbench 0.8.0. The calculation used the PBE functional (Perdew et al., 1996) "
        "with the D3 dispersion correction (Grimme et al., 2010) with Becke-Johnson damping "
        "(Grimme et al., 2011), GTH pseudopotentials made for PBE (Goedecker et al., 1996; "
        "Hartwigsen et al., 1998; Krack, 2005) and the DZVP-MOLOPT-SR-GTH basis set "
        "(VandeVondele and Hutter, 2007), on a Γ-centred 7 × 7 × 7 Monkhorst-Pack k-point mesh "
        "(Monkhorst and Pack, 1976), with plane-wave density fitting (FFTDF). The plane-wave "
        "cutoff of the density was 58.1 hartree. The SCF converged to 1e-08 hartree per cell. "
        "The atoms and the cell were relaxed at zero pressure with the BFGS optimiser of ASE "
        "3.30.0 (Hjorth Larsen et al., 2017) and its Fréchet cell "
        "filter until the largest force was below 0.023 eV/Å and the largest stress component "
        "below 0.1 GPa, keeping the space group. Space groups were found with spglib 2.8.0 "
        "(Togo et al., 2024).")


def test_the_paragraph_of_a_gpu_job_gives_the_cutoff_that_the_gpu_used():
    result = periodic_result(MGO)
    on_gpu = result.model_copy(update={"provenance": result.provenance.model_copy(
        update={"device": "gpu", "density_fitting": "multigrid"})})
    assert "density was 1456 hartree." in periodic_methods_paragraph(result)
    assert "density was 4367.9 hartree." in periodic_methods_paragraph(on_gpu)


def test_the_paragraph_of_a_cpu_multigrid_job_names_both_integrators_and_the_cpus_cutoff():
    result = periodic_result(MGO)
    text = periodic_methods_paragraph(result.model_copy(update={
        "provenance": result.provenance.model_copy(update={"density_fitting": "multigrid"})}))
    assert ("with the multigrid integrator for the SCF, in which the functions of every atom use "
            "the whole mesh, and plane-wave density fitting (FFTDF) for the forces and the "
            "stress. The plane-wave cutoff of the density was 1456 hartree.") in text


def test_the_paragraph_names_the_hybrid_step_with_its_mesh_and_pseudopotentials():
    text = periodic_methods_paragraph(periodic_result(request={"band_gap": {}}))
    assert ("The band gap was computed at the same structure with the HSE06 screened hybrid "
            "functional (Heyd et al., 2003; Heyd et al., 2006; Krukau et al., 2006) on a "
            "4 × 4 × 4 mesh, with the PBE pseudopotentials and Gaussian density fitting") in text


def test_a_slab_paragraph_says_slab_and_no_periodic_paragraph_says_gas_phase():
    slab = periodic_methods_paragraph(periodic_result(BN_LAYER))
    assert slab.startswith("The periodic slab, with vacuum along c, was computed")
    assert "gas" not in slab + periodic_methods_paragraph(periodic_result())


def test_every_reference_of_the_paragraph_is_listed_once():
    keys = [c.key for c in periodic_citations(periodic_result(request={
        "task": "relax-cell", "bands": True, "band_gap": {"method": "pbe0"}}))]
    assert len(keys) == len(set(keys))
    assert {"pbe", "pbe0", "gth96", "molopt", "ase", "spglib", "setyawan-curtarolo"} <= set(keys)


def test_the_summary_states_the_gap_with_its_k_points():
    lines = periodic_summary_lines(periodic_result(request={"band_gap": {}}))
    assert lines[0] == "Periodic solid"
    assert "PBE band gap on the k-mesh: 0.700 eV, indirect, from Γ to (0.5, 0, 0.5)" in lines
    assert "HSE06 band gap on the k-mesh: 1.200 eV, indirect, from Γ to (0.5, 0, 0.5)" in lines


def test_the_band_csv_starts_at_the_valence_band_maximum_and_joins_labels_at_one_point():
    rows = [line for line in bands_csv("si", periodic_result(request={"bands": True})
                                       ).splitlines() if not line.startswith("#")]
    assert rows == ["distance,label,band_1,band_2", "0.000000,G,0.000000,2.600000",
                    "0.500000,,-0.400000,1.600000", "1.000000,X|U,-1.400000,0.600000",
                    "1.500000,K,-1.200000,1.000000"]


def test_the_dos_csv_has_a_column_per_element_and_the_labels_in_its_header():
    text = dos_csv("si", periodic_result())
    assert text.startswith("# si: Periodic solid\n")
    assert "# Crystals with Si are unvalidated. Please check your work.\n" in text
    assert text.splitlines()[-3:] == ["-1.0000,1.000000,1.000000", "0.0000,2.000000,2.000000",
                                      "1.0000,0.500000,0.500000"]


def test_a_result_without_a_band_path_says_how_to_get_one():
    with pytest.raises(NoSpectrum, match="set bands = true"):
        bands_csv("si", periodic_result())
