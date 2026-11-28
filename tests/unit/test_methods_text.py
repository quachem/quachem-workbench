from qchem_workbench.core.calculation import Task
from qchem_workbench.core.methods_text import citations_for, methods_paragraph
from qchem_workbench.core.result import (
    EnginePatch,
    GpuInfo,
    ResidualGradient,
    Result,
    Thermochemistry,
    Vibrations,
)

STATIONARY = ((0.0, 0.0, -2e-5), (0.0, 0.0, 1e-5), (0.0, 0.0, 1e-5))
NOT_STATIONARY = ((0.0, 0.0, -5e-3), (0.0, 0.0, 2.5e-3), (0.0, 0.0, 2.5e-3))


def paragraph_result(prov, outcome="not_minimum") -> Result:
    """A completed result with provenance ``prov``. For a frequency task, ``outcome`` is
    "thermochemistry" (a minimum with thermochemistry), "symmetry_unknown" (a minimum whose
    symmetry number could not be found) or "not_minimum"."""
    fields = {}
    if prov.task in (Task.FREQ, Task.OPT_FREQ):
        method = prov.settings["method"].value
        grid = None if method == "hf" else prov.settings["grid_level"].value
        rows = NOT_STATIONARY if outcome == "not_minimum" else STATIONARY
        fields["vibrations"] = Vibrations(
            frequencies_cm1=[1600.0, 3800.0, 3900.0], ir_intensities_km_mol=[1.0, 2.0, 3.0],
            residual_gradient=ResidualGradient(
                gradient_hartree_per_bohr=rows, rms_threshold_hartree_per_bohr=3e-4,
                max_threshold_hartree_per_bohr=4.5e-4, grid_level=grid))
        if outcome == "thermochemistry":
            fields["thermochemistry"] = Thermochemistry(
                temperature_k=298.15, pressure_pa=101325.0, zpe_hartree=0.0216,
                enthalpy_hartree=-76.3934, gibbs_hartree=-76.4148,
                entropy_hartree_per_k=7.19e-5, point_group="C2v", symmetry_number=2)
        if outcome == "symmetry_unknown":
            fields["thermochemistry_warning"] = "The rotational symmetry number could not be found."
    return Result(result_id="r", job_id="j", status="completed", provenance=prov, **fields)


def paragraph(prov, outcome="not_minimum") -> str:
    return methods_paragraph(paragraph_result(prov, outcome))


R2SCAN_OPT_FREQ_CPU = (
    "All calculations are gas-phase calculations performed with PySCF 2.15.1 "
    "(Sun et al., 2020), run through qchem-workbench 0.1.0. The electronic structure "
    "method was r2SCAN-3c (Grimme et al., 2021), which combines the r2SCAN functional "
    "(Furness et al., 2020) with the D4 dispersion correction (Caldeweyher et al., 2019) and "
    "the geometrical counterpoise correction gCP (Kruse and Grimme, 2012) in the def2-mTZVPP "
    "basis set, with density fitting of the Coulomb term. Self-consistent field energies were "
    "converged to 1e-09 hartree on integration grid level 5. Geometries were optimised with "
    "geomeTRIC 1.1.1 (Wang and Song, 2016) until the energy change fell below 1e-06 hartree, "
    "the RMS and maximum gradients below 3e-04 and 4.5e-04 hartree/bohr, and the RMS and "
    "maximum displacements below 1.2e-03 and 1.8e-03 Å. Harmonic vibrational frequencies and "
    "IR intensities were computed from analytic Hessians. Frequencies are unscaled. "
    "Thermochemical corrections at 298.15 K and 101325 Pa use the rigid-rotor "
    "harmonic-oscillator approximation, with the rotational symmetry number of the point group "
    "found within 0.01 bohr. Calculations ran on the CPU."
)


def test_methods_paragraph_for_r2scan3c_opt_freq_on_cpu(water, make_prov):
    assert paragraph(make_prov(water), "thermochemistry") == R2SCAN_OPT_FREQ_CPU


def test_a_frequency_result_without_thermochemistry_says_it_was_not_computed(water, make_prov):
    text = paragraph(make_prov(water, task=Task.FREQ))
    assert ("Thermochemical corrections were not computed, because the structure is not a "
            "minimum.") in text
    assert "rigid-rotor" not in text


def test_a_single_point_paragraph_mentions_no_thermochemistry(water, make_prov):
    text = paragraph(make_prov(water, task=Task.SINGLE_POINT))
    assert "Thermochemical" not in text


def test_the_optimisation_sentence_lists_all_five_convergence_criteria(water, make_prov):
    text = paragraph(make_prov(water, task=Task.OPT))
    assert ("until the energy change fell below 1e-06 hartree, the RMS and maximum gradients "
            "below 3e-04 and 4.5e-04 hartree/bohr, and the RMS and maximum displacements below "
            "1.2e-03 and 1.8e-03 Å.") in text


def test_a_job_with_an_actor_label_states_who_submitted_it(water, make_prov):
    prov = make_prov(water, task=Task.SINGLE_POINT).model_copy(update={"actor": "claude-code"})
    assert paragraph(prov).endswith(
        'The calculations were submitted through the command line by "claude-code", the actor '
        "label recorded with the job.")


def test_a_job_without_an_actor_label_names_no_submitter(water, make_prov):
    assert "submitted" not in paragraph(make_prov(water, task=Task.SINGLE_POINT))


def test_citations_follow_the_order_of_first_appearance(water, make_prov):
    keys = [c.key for c in citations_for(paragraph_result(make_prov(water), "thermochemistry"))]
    assert keys == ["pyscf", "r2scan3c", "r2scan", "d4", "gcp", "geometric"]


def test_gpu_single_point_names_gpu4pyscf_the_gpu_and_synchronous_launches(water, make_prov):
    gpu = GpuInfo(name="NVIDIA GeForce RTX 3070", compute_capability="8.6",
                  total_memory_bytes=8589410304, concurrent_managed_access=False,
                  driver_version=12080, runtime_version=12060)
    prov = make_prov(water, task=Task.SINGLE_POINT, device="gpu", gpu=gpu,
                     gpu_mode="synchronous", method="b3lyp-d3bj")
    text = paragraph(prov)
    assert "PySCF 2.15.1 (Sun et al., 2020) and GPU4PySCF 1.9.2 (Wu et al., 2024; " \
           "Li et al., 2024)" in text
    assert "B3LYP (Becke, 1993; Lee et al., 1988)" in text
    assert "in the def2-TZVP basis set (Weigend and Ahlrichs, 2005)" in text
    assert text.endswith("Calculations ran on an NVIDIA GeForce RTX 3070 GPU with "
                         "synchronous kernel launches.")
    assert "Geometries were optimised" not in text


def test_two_digit_thresholds_are_reported_exactly(water, make_prov):
    text = paragraph(make_prov(water, scf_conv_tol=2.5e-10))
    assert "converged to 2.5e-10 hartree" in text


def test_gpu_run_without_gpu_details_never_says_cpu(water, make_prov):
    text = paragraph(make_prov(water, device="gpu", gpu=None))
    assert text.endswith("Calculations ran on a GPU.")
    assert "CPU" not in text


def test_hartree_fock_paragraph_has_no_grid_sentence(water, make_prov):
    text = paragraph(make_prov(water, task=Task.SINGLE_POINT, method="hf"))
    assert "integration grid" not in text
    assert "converged to 1e-09 hartree." in text


def test_opt_only_paragraph_has_no_frequency_sentence(water, make_prov):
    text = paragraph(make_prov(water, task=Task.OPT))
    assert "Geometries were optimised" in text
    assert "vibrational" not in text


def test_freq_only_paragraph_has_no_optimisation_sentence(water, make_prov):
    text = paragraph(make_prov(water, task=Task.FREQ))
    assert "Harmonic vibrational frequencies" in text
    assert "Geometries were optimised" not in text


def test_wb97x_3c_paragraph_names_vdzp_and_d4(water, make_prov):
    text = paragraph(make_prov(water, task=Task.SINGLE_POINT, method="wb97x-3c"))
    assert "in the vDZP basis set and its effective core potentials" in text
    assert "D4 dispersion correction (Caldeweyher et al., 2019)" in text


def test_r2scan3c_single_point_paragraph_reports_grid_level_3(water, make_prov):
    text = paragraph(make_prov(water, task=Task.SINGLE_POINT))
    assert "converged to 1e-09 hartree on integration grid level 3." in text


def test_user_set_grid_level_is_reported_in_the_paragraph(water, make_prov):
    text = paragraph(make_prov(water, task=Task.FREQ, grid_level=7))
    assert "converged to 1e-09 hartree on integration grid level 7." in text


def test_a_minimum_without_a_symmetry_number_says_why_thermochemistry_was_not_computed(
    water, make_prov,
):
    text = paragraph(make_prov(water, task=Task.FREQ), "symmetry_unknown")
    assert ("Thermochemical corrections were not computed, because the rotational symmetry "
            "number could not be determined.") in text
    assert "not a minimum" not in text


def test_a_result_with_core_potentials_states_which_elements_they_replaced_and_cites_them(
        water, make_prov):
    prov = make_prov(water, task=Task.SINGLE_POINT, method="b3lyp-d3bj").model_copy(
        update={"ecp": {"I": "def2-tzvp", "Rb": "def2-tzvp"}})
    result = paragraph_result(prov)
    assert ("The def2 effective core potentials replaced the core electrons of Rb "
            "(Leininger et al., 1996) and of I (Peterson et al., 2003).") in methods_paragraph(
                result)
    assert [c.key for c in citations_for(result)][-2:] == ["leininger1996a", "peterson2003b"]


def test_elements_sharing_a_core_potential_source_are_cited_once(water, make_prov):
    prov = make_prov(water, task=Task.SINGLE_POINT, method="b3lyp-d3bj").model_copy(
        update={"ecp": {"Xe": "def2-svp", "I": "def2-svp"}})
    assert ("replaced the core electrons of I and Xe (Peterson et al., 2003)."
            in paragraph(prov))


def test_a_result_with_core_potentials_not_named_def2_states_the_name_without_a_citation(
        water, make_prov):
    prov = make_prov(water, task=Task.SINGLE_POINT, method="b3lyp-d3bj").model_copy(
        update={"ecp": {"I": "lanl2dz"}})
    assert ("The LANL2DZ effective core potentials replaced the core electrons of I."
            in paragraph(prov))


def test_dhf_basis_sets_cite_the_dhf_core_potentials_basis_set_exchange_gives_them(
        water, make_prov):
    # basis-set-exchange lists the "dhf-ECP" of dhf-TZVP with Peterson et al., 2006 for iodine and
    # Lim et al., 2005 for rubidium; these are not the def2 ECPs (PySCF loads different data).
    prov = make_prov(water, task=Task.SINGLE_POINT, method="b3lyp-d3bj").model_copy(
        update={"ecp": {"I": "dhf-tzvp", "Rb": "dhf-tzvp"}})
    assert ("The dhf effective core potentials replaced the core electrons of Rb "
            "(Lim et al., 2005) and of I (Peterson et al., 2006).") in paragraph(prov)


def test_r2scan_3c_states_the_def2_core_potentials_it_uses_for_heavy_elements(water, make_prov):
    prov = make_prov(water, task=Task.SINGLE_POINT).model_copy(update={"ecp": {"I": "def2-tzvpp"}})
    assert ("The def2 effective core potentials replaced the core electrons of I "
            "(Peterson et al., 2003).") in paragraph(prov)


def test_the_tl_core_potential_citation_names_theoretical_chemistry_accounts():
    from qchem_workbench.core.citations import CITATIONS

    assert "Theor. Chem. Acc. 104, 22 (2000)" in CITATIONS["metz2000b"].full


def test_a_result_without_core_potentials_mentions_none(water, make_prov):
    assert "effective core" not in paragraph(make_prov(water, task=Task.SINGLE_POINT))
    prov = make_prov(water, task=Task.SINGLE_POINT).model_copy(update={"ecp": {}})
    assert "effective core" not in paragraph(prov)


def test_a_composite_method_paragraph_does_not_repeat_its_own_core_potentials(water, make_prov):
    prov = make_prov(water, task=Task.SINGLE_POINT, method="wb97x-3c").model_copy(
        update={"ecp": {"I": "Grimme vDZP"}})
    assert paragraph(prov).count("effective core potentials") == 1


# Engine patches: the paragraph says the code was patched and where the patches are listed
# (docs/decisions.md, "The engine image patches PySCF's per-root Krylov fallback").

LIBXC_PATCH = EnginePatch(name="libxc-host-memory", sha256="a" * 64,
                          source_commit="ec51bd32dcac670abf01a41001239c6b968d6381",
                          libxc_commit="f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9")
PYSCF_PATCH = EnginePatch(name="pyscf-krylov-per-rhs-lindep", sha256="b" * 64,
                          source_commit="643c127ea6f86811de060a7845184bf51235e5be",
                          libxc_commit=None)


def _patched(prov):
    return prov.model_copy(update={"engine_patches": (LIBXC_PATCH, PYSCF_PATCH)})


def test_a_paragraph_from_a_patched_engine_says_the_patches_are_listed_in_the_provenance(
    water, make_prov,
):
    expected = R2SCAN_OPT_FREQ_CPU.replace(
        "performed with PySCF 2.15.1 (Sun et al., 2020), run through",
        "performed with PySCF 2.15.1 (Sun et al., 2020), with the workbench's patches listed "
        "in the job's provenance, run through")
    assert paragraph(_patched(make_prov(water)), "thermochemistry") == expected


def test_a_gpu_paragraph_from_a_patched_engine_puts_the_patch_clause_after_gpu4pyscf(
    water, make_prov,
):
    prov = _patched(make_prov(water, task=Task.SINGLE_POINT, device="gpu", method="b3lyp-d3bj",
                              basis="def2-svp"))
    assert paragraph(prov).startswith(
        "All calculations are gas-phase calculations performed with PySCF 2.15.1 (Sun et al., "
        "2020) and GPU4PySCF 1.9.2 (Wu et al., 2024; Li et al., 2024), with the workbench's "
        "patches listed in the job's provenance, run through qchem-workbench 0.1.0.")


def test_a_paragraph_from_an_engine_with_only_the_pyscf_patch_also_names_the_patches(
    water, make_prov,
):
    prov = make_prov(water).model_copy(update={"engine_patches": (PYSCF_PATCH,)})
    assert ("PySCF 2.15.1 (Sun et al., 2020), with the workbench's patches listed in the job's "
            "provenance, run through") in paragraph(prov, "thermochemistry")


def test_a_paragraph_from_an_unpatched_engine_has_no_patch_clause(water, make_prov):
    assert "patches" not in paragraph(make_prov(water), "thermochemistry")


def test_a_set_paragraph_with_a_patched_job_says_the_patches_are_in_each_jobs_provenance(
    water, make_prov,
):
    from qchem_workbench.core.methods_text import set_methods_paragraph

    plain = paragraph_result(make_prov(water), "thermochemistry")
    patched = paragraph_result(_patched(make_prov(water)), "thermochemistry")
    assert set_methods_paragraph([("water", plain), ("water again", patched)]).startswith(
        "Calculations on the two molecules water and water again used PySCF 2.15.1 (Sun et "
        "al., 2020), with the workbench's patches listed in each job's provenance, run through "
        "qchem-workbench 0.1.0; all are gas-phase calculations.")
