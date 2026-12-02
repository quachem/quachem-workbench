"""A job's spectra as files (core/spectrum_files.py)."""

import pytest

from qchem_workbench.core.scale_factors import StartingFactor
from qchem_workbench.core.spectrum import UvVisDisplay
from qchem_workbench.core.spectrum_files import (
    NoSpectrum,
    ir_csv,
    ir_jcamp,
    uv_vis_csv,
    uv_vis_jcamp,
    uv_vis_states_csv,
)

UNSCALED = StartingFactor(1.0, "unscaled", "unscaled")


def test_the_uv_vis_csv_names_the_level_and_the_gas_phase_in_its_first_line(uv_result_cam):
    lines = uv_vis_csv("water", uv_result_cam, UvVisDisplay()).splitlines()
    assert lines[0] == ("# water: computed UV-Vis spectrum, CAM-B3LYP/def2-TZVP, gas phase; "
                        "solvent effects and vibronic structure, which move measured band "
                        "maxima, are not modelled; epsilon in L mol-1 cm-1")
    assert lines[3] == "wavelength_nm,energy_ev,epsilon_l_per_mol_cm"


def test_the_uv_vis_jcamp_of_a_pcm_result_names_the_solvent_model(uv_result_pcm):
    text = uv_vis_jcamp("water", uv_result_pcm, UvVisDisplay(0.4, 0.1))
    assert "$$ Computed UV-Vis spectrum, CAM-B3LYP/def2-TZVP, IEF-PCM (ethanol);" in text
    assert "##$QCW BROADENING=0.4 eV" in text and "##$QCW SHIFT=0.1 eV" in text


def test_the_states_csv_lists_each_state_with_its_strongest_pair(uv_result_cam):
    lines = uv_vis_states_csv("water", uv_result_cam).splitlines()
    assert lines[2] == ("state,spin,energy_ev,wavelength_nm,oscillator_strength,lambda,"
                        "converged,pairs")
    assert lines[3] == '1,singlet,4.000000,309.96,0.1,,true,"HOMO → LUMO (0.97)"'
    assert len(lines) == 3 + 10


@pytest.mark.parametrize("write", [
    lambda r: uv_vis_csv("water", r, UvVisDisplay()),
    lambda r: uv_vis_jcamp("water", r, UvVisDisplay()),
    lambda r: uv_vis_states_csv("water", r),
])
def test_a_uv_vis_file_of_a_result_without_excited_states_is_refused_with_the_reason(
        completed_result, write):
    with pytest.raises(NoSpectrum, match="water has no UV-Vis spectrum: it has no computed "
                                         "excited states"):
        write(completed_result)


def test_a_uv_vis_file_of_a_failed_uv_vis_step_is_refused_even_with_states_kept(uv_result_cam):
    from qchem_workbench.core.result import Failure

    failed = uv_result_cam.model_copy(update={
        "status": "failed", "ground_state_complete": True,
        "failure": Failure(reason="ground_state_unstable",
                           message="the restricted ground state is unstable")})
    with pytest.raises(NoSpectrum, match="its UV-Vis step failed"):
        uv_vis_csv("water", failed, UvVisDisplay())


def test_the_ir_csv_states_its_factor_and_width_and_peaks_at_the_scaled_mode(completed_result):
    lines = ir_csv("water", completed_result, StartingFactor(0.96, "saved", "saved with the "
                   "job by the researcher"), 10.0).splitlines()
    assert lines[1:4] == ["# Scale factor 0.96 (saved with the job by the researcher)",
                          "# Lorentzian line width 10 cm-1 (full width at half maximum)",
                          "wavenumber_cm1,intensity_km_mol"]
    assert len(lines) == 4 + 1801


def test_the_ir_jcamp_reads_back_with_the_command_lines_jcamp_reader(completed_result):
    from qchem_workbench.chem.measured import parse_jcamp

    text = ir_jcamp("water", completed_result, UNSCALED, 10.0)
    spectrum = parse_jcamp(text)
    assert (spectrum.x[0], spectrum.x[-1], len(spectrum.y), spectrum.kind) == (
        400.0, 4000.0, 1801, "absorbance")
    assert "##$QCW SCALE FACTOR=1" in text and "##$QCW LINE WIDTH=10 cm-1" in text


def test_a_job_name_with_a_line_break_keeps_the_csv_column_line_fourth(uv_result_cam):
    lines = uv_vis_csv("wa\nter", uv_result_cam, UvVisDisplay()).splitlines()
    assert lines[0].startswith("# wa ter: computed UV-Vis spectrum")
    assert lines[3] == "wavelength_nm,energy_ev,epsilon_l_per_mol_cm"


def _fixture_writer():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "scripts" / "uvvis_export_fixture.py"
    spec = importlib.util.spec_from_file_location("uvvis_export_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_uv_vis_files_and_phase_sentences_equal_the_fixture_the_interface_is_tested_against(
        tmp_path):
    import json
    from pathlib import Path

    written = tmp_path / "uvvis-export.json"
    _fixture_writer().main(written)
    committed = Path(__file__).resolve().parents[1] / "fixtures" / "uvvis-export.json"
    assert json.loads(written.read_text(encoding="utf-8")) == json.loads(
        committed.read_text(encoding="utf-8"))
