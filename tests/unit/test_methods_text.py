from qchem_workbench.core.calculation import Task
from qchem_workbench.core.methods_text import citations_for, methods_paragraph, uv_vis_warnings
from qchem_workbench.core.result import (
    EnginePatch,
    GpuInfo,
    ResidualGradient,
    Result,
    Thermochemistry,
    Vibrations,
)
from qchem_workbench.core.spectrum import UvVisDisplay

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
    "(Sun et al., 2020), run through Quachem Workbench 0.1.0. The electronic structure "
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
        "patches listed in the job's provenance, run through Quachem Workbench 0.1.0.")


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
    members = [("water", plain, None), ("water again", patched, None)]
    assert set_methods_paragraph(members).startswith(
        "Calculations on the two molecules water and water again used PySCF 2.15.1 (Sun et "
        "al., 2020), with the workbench's patches listed in each job's provenance, run through "
        "Quachem Workbench 0.1.0; all are gas-phase calculations.")


# The UV-Vis step's sentences and warnings.

def test_the_uv_vis_sentence_names_cam_b3lyp_def2_tzvp_full_tddft_and_the_gas_phase(uv_result_cam):
    text = methods_paragraph(uv_result_cam)
    assert ("Vertical excitation energies and oscillator strengths of the lowest 10 singlet "
            "states were computed with linear-response time-dependent density functional "
            "theory (Casida, 1995) using CAM-B3LYP (Yanai et al., 2004; Lehtola et al., 2018) "
            "in the def2-TZVP basis set (Weigend and Ahlrichs, 2005), at the structure "
            "described above, with PySCF") in text
    assert "The excitations refer to the gas phase." in text
    assert "Gaussian functions of 0.3 eV full width at half maximum" in text
    assert text.startswith("All calculations are gas-phase calculations")
    assert "empirical shift" not in text and "Λ diagnostic" not in text


def test_a_shift_used_in_the_view_is_stated_in_the_methods_paragraph(uv_result_cam):
    text = methods_paragraph(uv_result_cam, UvVisDisplay(fwhm_ev=0.25, shift_ev=-0.2))
    assert "A uniform empirical shift of -0.2 eV was applied to the excitation energies." in text
    assert "Gaussian functions of 0.25 eV" in text


def test_a_pcm_step_states_the_solvent_and_its_dielectric_constants(uv_result_pcm):
    text = methods_paragraph(uv_result_pcm)
    assert "Solvent effects of ethanol (ε = 24.852, n² = 1.85259) were included" in text
    assert "(Cancès et al., 1997)" in text and "(Cossi and Barone, 2000)" in text
    assert text.startswith("The ground-state calculations are gas-phase calculations")
    assert "The excitations refer to the gas phase." not in text


def test_tda_and_hartree_fock_steps_name_their_theory(water):
    from conftest import build_uv_result

    tda = methods_paragraph(build_uv_result(water, approximation="tda"))
    assert ("linear-response time-dependent density functional theory in the Tamm-Dancoff "
            "approximation (Hirata and Head-Gordon, 1999) using CAM-B3LYP") in tda
    hf = methods_paragraph(build_uv_result(water, method="hf", approximation="tda"))
    assert "computed with configuration interaction singles in the def2-TZVP" in hf
    hf = methods_paragraph(build_uv_result(water, method="hf"))
    assert "computed with time-dependent Hartree-Fock in the def2-TZVP" in hf


def test_a_gpu_step_cites_gpu4pyscf_and_a_triplet_step_says_triplet(water):
    from conftest import build_uv_result

    text = methods_paragraph(build_uv_result(water, device="gpu", spin="both"))
    assert "lowest 10 singlet and triplet states" in text
    assert ("with PySCF 2.15.1 (Sun et al., 2020) and GPU4PySCF 1.9.2 (Wu et al., 2024; "
            "Li et al., 2024).") in text.split(" The excitations")[0]


def test_the_lambda_diagnostic_is_cited_only_when_its_warning_is_shown(
    uv_result_b3lyp_low_lambda, uv_result_cam_low_lambda
):
    assert "Λ diagnostic (Peach et al., 2008)" in methods_paragraph(uv_result_b3lyp_low_lambda)
    assert "peach2008" in [c.key for c in citations_for(uv_result_b3lyp_low_lambda)]
    assert "Λ diagnostic" not in methods_paragraph(uv_result_cam_low_lambda)


def test_a_low_lambda_state_with_b3lyp_gets_the_charge_transfer_warning(
    uv_result_b3lyp_low_lambda,
):
    [w] = [w for w in uv_vis_warnings(uv_result_b3lyp_low_lambda) if "Λ" in w]
    assert w == ("State 2 (258 nm) has little overlap between the orbitals it moves an electron "
                 "between (Λ = 0.21), which suggests charge-transfer character. B3LYP "
                 "underestimates the energy of such states; CAM-B3LYP is more reliable for them.")


def test_a_low_lambda_state_with_cam_b3lyp_gets_no_charge_transfer_warning(
    uv_result_cam_low_lambda,
):
    assert not [w for w in uv_vis_warnings(uv_result_cam_low_lambda) if "Λ" in w]


def test_a_highest_state_beyond_190_nm_warns_that_shorter_bands_are_missing(water):
    from conftest import build_uv_result

    [w] = [w for w in uv_vis_warnings(build_uv_result(water, last_ev=5.0))
           if w.startswith("The highest")]
    assert w == ("The highest computed state lies at 248 nm, so bands at shorter wavelengths are "
                 "missing from the spectrum. To compute states down to 190 nm, set "
                 "min_wavelength_nm = 190 in the job's [calculation.uv_vis] section.")
    assert not [w for w in uv_vis_warnings(build_uv_result(water, last_ev=7.0))
                if w.startswith("The highest")]


def test_a_structure_that_is_not_a_minimum_warns_about_the_spectrum(uv_result_cam):
    from conftest import _residual_gradient

    vib = Vibrations(frequencies_cm1=[-120.0, 3800.0, 3900.0],
                     ir_intensities_km_mol=[1.0, 2.0, 3.0],
                     residual_gradient=_residual_gradient(STATIONARY))
    warnings = uv_vis_warnings(uv_result_cam.model_copy(update={"vibrations": vib}))
    assert ("The structure is not a minimum, so this spectrum belongs to a structure the "
            "molecule does not settle in.") in warnings
    assert not [w for w in uv_vis_warnings(uv_result_cam) if "not a minimum" in w]


def test_the_phase_warning_names_the_gas_phase_or_the_solvent(uv_result_cam, uv_result_pcm):
    assert uv_vis_warnings(uv_result_cam)[-1] == (
        "These are gas-phase vertical excitations. Solvent effects and vibronic structure, "
        "which move measured band maxima, are not modelled.")
    assert uv_vis_warnings(uv_result_pcm)[-1] == (
        "These are vertical excitations in a continuum model of ethanol. Vibronic structure and "
        "specific interactions with the solvent, such as hydrogen bonds, are not modelled.")


def test_a_failed_uv_vis_step_gets_no_excitation_sentences_or_warnings(uv_result_pcm):
    from helpers import step_failed_result

    failed = step_failed_result(uv_result_pcm)
    text = methods_paragraph(failed)
    assert "excitation" not in text.lower() and "Solvent effects" not in text
    assert text.startswith("All calculations are gas-phase calculations")
    assert uv_vis_warnings(failed) == []
    assert not [c for c in citations_for(failed) if c.key in ("casida", "iefpcm")]


def test_a_result_without_a_uv_vis_step_has_no_uv_vis_text(completed_result):
    assert uv_vis_warnings(completed_result) == []
    assert "excitation" not in methods_paragraph(completed_result).lower()


# A job set's paragraph with UV-Vis steps.

def test_a_set_with_a_pcm_uv_vis_job_states_the_solvent_and_not_that_all_are_gas_phase(
    uv_result_pcm,
):
    from qchem_workbench.core.methods_text import set_methods_paragraph

    text = set_methods_paragraph([("water", uv_result_pcm, None)])
    assert "; the ground-state calculations are gas-phase calculations." in text
    assert "all are gas-phase calculations" not in text
    assert "Solvent effects of ethanol (ε = 24.852, n² = 1.85259) were included" in text
    assert "The excitations refer to the gas phase." not in text
    assert "Gaussian functions of 0.3 eV full width at half maximum" in text


def test_a_set_with_a_gas_phase_uv_vis_job_states_the_excitation_settings(uv_result_cam):
    from qchem_workbench.core.methods_text import set_citations, set_methods_paragraph

    text = set_methods_paragraph([("water", uv_result_cam, None)])
    assert "; all are gas-phase calculations." in text
    assert ("Vertical excitation energies and oscillator strengths of the lowest 10 singlet "
            "states were computed with linear-response time-dependent density functional "
            "theory (Casida, 1995) using CAM-B3LYP (Yanai et al., 2004; Lehtola et al., 2018) "
            "in the def2-TZVP basis set (Weigend and Ahlrichs, 2005)") in text
    assert "The excitations refer to the gas phase." in text
    assert "casida" in [c.key for c in set_citations([("water", uv_result_cam, None)])]


def test_two_jobs_equal_in_ground_state_settings_but_different_in_uv_vis_method_form_two_groups(
    water,
):
    from conftest import build_uv_result

    from qchem_workbench.core.methods_text import set_methods_paragraph

    cam = build_uv_result(water)
    pbe0 = build_uv_result(water, method="pbe0")
    first, second = set_methods_paragraph([("a", cam, None), ("b", pbe0, None)]).split("\n\n")
    assert first.startswith("Calculations on the molecule a used")
    assert "using CAM-B3LYP" in first and "PBE0" not in first
    assert second.startswith("Calculations on the molecule b used")
    assert "using PBE0" in second and "CAM-B3LYP" not in second


def test_two_jobs_with_the_same_uv_vis_settings_share_one_paragraph(uv_result_cam):
    from qchem_workbench.core.methods_text import set_methods_paragraph

    text = set_methods_paragraph([("a", uv_result_cam, None), ("b", uv_result_cam, None)])
    assert "\n\n" not in text
    assert text.startswith("Calculations on the two molecules a and b used")


def test_a_set_mixing_a_uv_vis_job_and_a_ground_state_job_describes_the_step_only_for_the_first(
    uv_result_pcm, completed_result,
):
    from qchem_workbench.core.methods_text import set_methods_paragraph

    plain = completed_result.model_copy(update={
        "provenance": uv_result_pcm.provenance.model_copy(update={"settings_uv_vis": {}}),
        "excited_states": None})
    with_step, without = set_methods_paragraph(
        [("solvated", uv_result_pcm, None), ("plain", plain, None)]).split("\n\n")
    assert "Solvent effects of ethanol" in with_step
    assert "the ground-state calculations are gas-phase" in with_step
    assert "excitation" not in without.lower()
    assert "all are gas-phase calculations" in without


def test_a_set_with_a_failed_uv_vis_step_makes_no_uv_vis_claim(uv_result_pcm):
    from helpers import step_failed_result

    from qchem_workbench.core.methods_text import set_citations, set_methods_paragraph

    pairs = [("water", step_failed_result(uv_result_pcm), None)]
    text = set_methods_paragraph(pairs)
    assert "excitation" not in text.lower() and "Solvent effects" not in text
    assert "; all are gas-phase calculations." in text
    assert not [c for c in set_citations(pairs) if c.key in ("casida", "iefpcm")]


def test_a_set_paragraph_states_the_width_and_shift_saved_with_its_jobs(uv_result_cam):
    from qchem_workbench.core.methods_text import set_methods_paragraph
    from qchem_workbench.core.spectrum import UvVisDisplay

    text = set_methods_paragraph([("water", uv_result_cam, UvVisDisplay(0.45, -0.25))])
    assert "Gaussian functions of 0.45 eV full width at half maximum" in text
    assert "A uniform empirical shift of -0.25 eV was applied" in text


def test_two_jobs_differing_only_in_their_saved_shift_form_two_groups(uv_result_cam):
    from qchem_workbench.core.methods_text import set_methods_paragraph
    from qchem_workbench.core.spectrum import UvVisDisplay

    text = set_methods_paragraph([("water", uv_result_cam, UvVisDisplay(0.3, 0.0)),
                                  ("heavy water", uv_result_cam, UvVisDisplay(0.3, 0.2))])
    paragraphs = text.split("\n\n")
    assert len(paragraphs) == 2
    assert paragraphs[0].startswith("Calculations on the molecule water used")
    assert "shift" not in paragraphs[0] and "+0.2 eV" in paragraphs[1]


def test_a_set_member_without_a_saved_display_uses_the_default_width(uv_result_cam):
    from qchem_workbench.core.methods_text import set_methods_paragraph
    from qchem_workbench.core.spectrum import UvVisDisplay

    assert set_methods_paragraph([("water", uv_result_cam, None)]) == set_methods_paragraph(
        [("water", uv_result_cam, UvVisDisplay())])


def _retried(result: Result, *runs) -> Result:
    from qchem_workbench.core.result import ExcitedStatesRetry

    retries = tuple(ExcitedStatesRetry(spin="singlet", max_cycle=c, states_computed=n,
                                       unconverged_states=bad, converged=bad == 0)
                    for c, n, bad in runs)
    block = result.excited_states.model_copy(update={"retries": retries})
    return result.model_copy(update={"excited_states": block})


def test_a_step_retried_once_says_so_in_plain_words(uv_result_cam):
    result = _retried(uv_result_cam, (300, 8, 0))
    assert ("The singlet excited states did not all converge within 100 iterations, so the "
            "workbench ran them again with 300 iterations and 8 roots, and every requested "
            "state converged.") in uv_vis_warnings(result)


def test_a_step_retried_twice_names_both_runs(uv_result_cam):
    result = _retried(uv_result_cam, (300, 8, 1), (300, 13, 0))
    [note] = [w for w in uv_vis_warnings(result) if "ran them again" in w]
    assert "with 300 iterations and 8 roots and then with 300 iterations and 13 roots" in note


def test_a_step_that_was_not_retried_has_no_retry_note(uv_result_cam):
    assert not [w for w in uv_vis_warnings(uv_result_cam) if "ran them again" in w]


def test_a_gpu_spectrum_made_before_the_solver_fix_says_that_states_may_be_missing(water):
    from conftest import build_uv_result

    old = build_uv_result(water, device="gpu")
    assert ("This spectrum was computed on a GPU by a workbench version before 0.9.0, whose "
            "solver could leave out states, bright ones included. We have seen this only in "
            "symmetric molecules, such as benzene. Run the job again to check the spectrum."
            ) in uv_vis_warnings(old)


def test_a_cpu_a_tda_and_a_fixed_gpu_spectrum_have_no_such_note(water):
    from conftest import build_uv_result

    gpu = build_uv_result(water, device="gpu")
    fixed = gpu.model_copy(update={"excited_states": gpu.excited_states.model_copy(
        update={"solver_states": 26})})
    tda = build_uv_result(water, device="gpu", approximation="tda")
    for result in (build_uv_result(water, device="cpu"), tda, fixed):
        assert not [w for w in uv_vis_warnings(result) if "leave out states" in w]


# A script job's methods sentence ---------------------------------------------------------------

def test_a_script_jobs_methods_sentence_names_the_script_its_hash_and_the_engine_image():
    from helpers import script_result

    from qchem_workbench.core.methods_text import script_methods_paragraph

    assert script_methods_paragraph(script_result()) == (
        "The calculation was run with a researcher-supplied Python script (run.py, SHA-256 "
        "cc42155088fc) in the engine image of Quachem Workbench 0.6.0 (image sha256:"
        + "a" * 64 + "), with PySCF 2.15.1 (Sun et al., 2020). The method, basis set and "
        "settings are those the script sets.")


def test_a_script_run_on_a_gpu_names_gpu4pyscf_and_the_gpu_in_its_methods_sentence():
    from helpers import script_result

    from qchem_workbench.core.methods_text import script_citations, script_methods_paragraph

    plain = script_result()
    gpu = GpuInfo(name="NVIDIA GeForce RTX 3070", compute_capability="8.6",
                  total_memory_bytes=8 * 1024**3, concurrent_managed_access=True,
                  driver_version=12040, runtime_version=12040)
    result = plain.model_copy(update={"provenance": plain.provenance.model_copy(update={
        "device": "gpu", "gpu": gpu, "gpu_mode": "normal",
        "engine_versions": {"pyscf": "2.15.1", "gpu4pyscf-cuda12x": "1.9.2"}})})
    assert ("with PySCF 2.15.1 (Sun et al., 2020) and GPU4PySCF 1.9.2 (Wu et al., 2024; Li et "
            "al., 2024) on an NVIDIA GeForce RTX 3070 GPU.") in script_methods_paragraph(result)
    assert [c.key for c in script_citations(result)] == [
        "pyscf", "gpu4pyscf-2024a", "gpu4pyscf-2024b"]


def test_a_script_run_on_the_cpu_cites_only_pyscf():
    from helpers import script_result

    from qchem_workbench.core.methods_text import script_citations

    assert [c.key for c in script_citations(script_result())] == ["pyscf"]


def test_a_stand_in_script_result_gets_the_stand_in_notice_and_no_citations():
    from helpers import script_result

    from qchem_workbench.core.methods_text import script_citations, script_methods_paragraph
    from qchem_workbench.core.result import STUB_ENGINE_KEY

    plain = script_result()
    stub = plain.model_copy(update={"provenance": plain.provenance.model_copy(update={
        "engine_versions": {STUB_ENGINE_KEY: "stand-in"}})})
    assert script_methods_paragraph(stub).startswith("These are stand-in values")
    assert script_citations(stub) == []


# The NMR sentences --------------------------------------------------------------------------

def _nmr_result(smiles="CC(C)=O", **block):
    from helpers import nmr_block, nmr_result_for

    from qchem_workbench.chem.smiles import molecule_from_smiles

    m = molecule_from_smiles(smiles, name="m")
    return nmr_result_for(m, nmr_block(m, [30.0] * len(m.elements), **block))


def _tms_display():
    from qchem_workbench.core.nmr_shifts import NmrDisplay, TmsConversion

    tms = TmsConversion(job_id="J-TMS", result_id="R-TMS",
                        level="B3LYP/pcSseg-2 at r2SCAN-3c structures", sigma_h_ppm=31.8,
                        sigma_c_ppm=184.0)
    return NmrDisplay(conversions={"H": tms, "C": tms})


def _regression_display():
    from qchem_workbench.core.nmr_shifts import NmrDisplay, RegressionConversion

    h = RegressionConversion(kind="regression", nucleus="H", slope=-1.05, intercept=31.9,
                             rmsd_ppm=0.1, source="fit")
    c = RegressionConversion(kind="regression", nucleus="C", slope=-1.02, intercept=186.0,
                             rmsd_ppm=2.0, source="fit", loo_rmsd_ppm=2.07, n=143)
    return NmrDisplay(conversions={"H": h, "C": c})


def test_the_nmr_sentence_names_b3lyp_pcsseg_2_giao_and_the_tms_conversion():
    text = methods_paragraph(_nmr_result(), nmr_display=_tms_display())
    assert ("NMR shielding tensors were computed with gauge-including atomic orbitals "
            "(Ditchfield, 1974; Wolinski et al., 1990) using B3LYP (Becke, 1993; Lee et al., "
            "1988; Lehtola et al., 2018) in the pcSseg-2 basis set (Jensen, 2015), at the "
            "structure described above, with pyscf-properties at commit 4eee5a4 "
            "(pyscf/properties).") in text
    assert ("Chemical shifts were obtained relative to tetramethylsilane optimised and computed "
            "at the same levels. All shieldings refer to the gas phase.") in text


def test_a_regression_conversion_states_its_slope_intercept_and_delta50():
    text = methods_paragraph(_nmr_result(), nmr_display=_regression_display())
    assert "δ = (σ − 31.90)/(−1.0500) for 1H" in text and "DELTA50" in text


def test_a_fitted_line_with_a_recorded_error_states_it_in_the_methods_paragraph():
    text = methods_paragraph(_nmr_result(), nmr_display=_regression_display())
    assert "(leave-one-out RMSD 2.07 ppm over 143 shifts)." in text


def test_without_a_conversion_the_paragraph_points_to_the_shift_table():
    text = methods_paragraph(_nmr_result())
    assert "Shieldings were converted to shifts as stated with the shift table." in text


def test_the_nmr_citations_include_giao_and_pcsseg():
    keys = [c.key for c in citations_for(_nmr_result(), nmr_display=_tms_display())]
    assert {"ditchfield", "wolinski", "pcsseg", "pyscf-properties"} <= set(keys)


def test_a_flexible_molecule_outside_an_nmr_set_gets_the_conformer_warning():
    from qchem_workbench.core.methods_text import nmr_warnings

    warnings = nmr_warnings(_nmr_result("CCCCO"))
    assert ("This molecule has 2 rotatable bonds, so its shifts may depend on its conformation. "
            "An NMR set with a conformer search averages them over its conformers.") in warnings
    assert not any("rotatable" in w for w in nmr_warnings(_nmr_result("CCCCO"), in_nmr_set=True))


def test_shieldings_whose_convergence_the_engine_does_not_report_get_a_warning():
    from qchem_workbench.core.methods_text import nmr_warnings

    assert ("The engine does not report whether the shielding calculation's coupled-perturbed "
            "equations converged.") in nmr_warnings(_nmr_result(cphf_converged=None))


def test_a_sets_methods_text_says_how_each_transition_state_was_located():
    from helpers import ts_result

    from qchem_workbench.core.methods_text import set_citations, set_methods_paragraph

    members = [("TS a", ts_result(), None),
               ("TS b", ts_result(frequencies=(-1500.0, 2267.3, 2902.4)), None)]
    first, second = set_methods_paragraph(members).split("\n\n")
    assert "the molecule TS a" in first and "a single imaginary frequency of 1199.7i cm⁻¹" in first
    assert "the molecule TS b" in second and "1500.0i cm⁻¹" in second
    assert "bofill" in [c.key for c in set_citations(members)]


def test_a_sets_methods_text_describes_its_relaxed_scan():
    from helpers import scan_result

    from qchem_workbench.core.methods_text import set_methods_paragraph

    assert "A relaxed scan of the " in set_methods_paragraph([("water", scan_result(), None)])


def test_a_sets_methods_text_describes_its_nmr_shieldings():
    from helpers import nmr_block, nmr_result_for

    from qchem_workbench.chem.smiles import molecule_from_smiles
    from qchem_workbench.core.methods_text import set_citations, set_methods_paragraph

    acetone = molecule_from_smiles("CC(C)=O", name="acetone")
    result = nmr_result_for(acetone, nmr_block(acetone, [100.0] * 10))
    members = [("a", result, None), ("b", result, None)]
    text = set_methods_paragraph(members)
    assert text.count("NMR shielding tensors were computed") == 1
    assert "at the structures described above" in text
    assert "wolinski" in [c.key for c in set_citations(members)]
