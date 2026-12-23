import pytest

from .conftest import run_and_read
from .test_engine_ts import GUESS

pytestmark = pytest.mark.gpu


@pytest.mark.parametrize("method,basis", [("hf", "def2-svp"), ("b3lyp-d3bj", "def2-svp")])
def test_a_gpu_ts_search_and_irc_reach_the_cpu_saddle_point_and_ends(make_bundle, method, basis):
    # Provisional tolerances: 1e-6 hartree for the saddle point, 1 cm-1 for the imaginary
    # frequency and 1e-5 hartree for the optimised ends of the IRC.
    cpu, gpu = (run_and_read(make_bundle(GUESS, task="ts", method=method, basis=basis, device=d))
                for d in ("cpu", "gpu"))
    assert gpu.provenance.device == "gpu"
    assert gpu.energy_hartree == pytest.approx(cpu.energy_hartree, abs=1e-6)
    assert gpu.vibrations.frequencies_cm1[0] == pytest.approx(cpu.vibrations.frequencies_cm1[0],
                                                              abs=1.0)
    assert sorted(e.optimised_energy_hartree for e in gpu.irc.ends) == pytest.approx(
        sorted(e.optimised_energy_hartree for e in cpu.irc.ends), abs=1e-5)
    print(f"{method}/{basis}: dE {gpu.energy_hartree - cpu.energy_hartree:.2e} hartree, "
          f"d nu {gpu.vibrations.frequencies_cm1[0] - cpu.vibrations.frequencies_cm1[0]:.2f} cm-1, "
          f"cpu {cpu.energy_hartree:.8f}, nu {cpu.vibrations.frequencies_cm1[0]:.1f}, "
          f"ends {sorted(e.optimised_energy_hartree for e in cpu.irc.ends)}")
