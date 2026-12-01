"""GPU against CPU for each UV-Vis method, in the gas phase and in IEF-PCM ethanol, for singlets
and triplets, with the step's real settings (5 reported states, 3 extra roots). The step runs on
the GPU only for a method and phase whose tests here pass
(docs/evidence/2026-11-28-uv-vis-gpu-agreement)."""

import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.excited import excited_states

from .test_engine_excited import FORMALDEHYDE

pytestmark = pytest.mark.gpu
METHODS = [("cam-b3lyp", "def2-svp"), ("pbe0", "def2-svp"), ("b3lyp", "def2-svp"),
           ("wb97x-3c", None), ("hf", "def2-svp")]

# Geometries from QUESTDB at commit dc2ce7b5b26f9763c808cd06d7abd3de06974b6f,
# geometries/xyz/pyridine.xyz and geometries/xyz/ethylene.xyz (CC3(Full)/aug-cc-pVTZ;
# CC BY-SA 4.0, Véril et al., WIREs Comput. Mol. Sci. 2021, 11, e1517).
PYRIDINE = Molecule.from_xyz(
    "C 0.00000000 0.00000000 -1.40999814\n"
    "C 0.00000000 1.19326760 -0.69888348\n"
    "C 0.00000000 -1.19326760 -0.69888348\n"
    "C 0.00000000 1.13983982 0.69147364\n"
    "C 0.00000000 -1.13983982 0.69147364\n"
    "N 0.00000000 0.00000000 1.39056567\n"
    "H 0.00000000 0.00000000 -2.49052666\n"
    "H 0.00000000 2.14723361 -1.20454149\n"
    "H 0.00000000 -2.14723361 -1.20454149\n"
    "H 0.00000000 2.05351939 1.27183237\n"
    "H 0.00000000 -2.05351939 1.27183237", name="pyridine")
ETHYLENE = Molecule.from_xyz(
    "C 0.00000000 0.66690369 0.00000000\n"
    "C 0.00000000 -0.66690369 0.00000000\n"
    "H 0.00000000 1.22952147 0.92229027\n"
    "H 0.00000000 -1.22952147 0.92229027\n"
    "H 0.00000000 1.22952147 -0.92229027\n"
    "H 0.00000000 -1.22952147 -0.92229027", name="ethylene")
MOLECULES = {"formaldehyde": FORMALDEHYDE, "pyridine": PYRIDINE, "ethylene": ETHYLENE}


def one(molecule, method, basis, approximation, solvent, spin, device):
    uv = {"method": method, "approximation": approximation, "states": 5, "spin": spin}
    if basis:
        uv["basis"] = basis
    if solvent:
        uv["solvent"] = solvent
    step = resolve(CalculationRequest(task=Task.SINGLE_POINT, uv_vis=uv)).uv_vis
    return excited_states(molecule, step, device, device, None, None, None)


def both(molecule, method, basis, approximation, solvent=None, spin="singlet"):
    return [one(molecule, method, basis, approximation, solvent, spin, d) for d in ("cpu", "gpu")]


def report(label, cpu, gpu):
    """Print the largest differences, so the run's output records them (run with -s)."""
    de = max(abs(g.energy_ev - c.energy_ev) for g, c in zip(gpu.states, cpu.states, strict=True))
    df = max(abs(g.oscillator_strength - c.oscillator_strength)
             for g, c in zip(gpu.states, cpu.states, strict=True))
    print(f"\nMAXDIFF {label} dE={de:.2e} eV df={df:.2e} "
          f"cpu={[round(s.energy_ev, 5) for s in cpu.states]} "
          f"gpu={[round(s.energy_ev, 5) for s in gpu.states]}")


def check(cpu, gpu):
    assert [s.energy_ev for s in gpu.states] == pytest.approx(
        [s.energy_ev for s in cpu.states], abs=1e-4)
    assert [s.oscillator_strength for s in gpu.states] == pytest.approx(
        [s.oscillator_strength for s in cpu.states], abs=1e-4)


@pytest.mark.parametrize("molecule", list(MOLECULES))
@pytest.mark.parametrize("method,basis", METHODS)
@pytest.mark.parametrize("approximation", ["tddft", "tda"])
def test_gpu_and_cpu_excitations_agree_in_the_gas_phase(molecule, method, basis, approximation):
    cpu, gpu = both(MOLECULES[molecule], method, basis, approximation)
    report(f"gas {molecule} {method} {approximation}", cpu, gpu)
    check(cpu, gpu)


@pytest.mark.parametrize("molecule", list(MOLECULES))
@pytest.mark.parametrize("method,basis", METHODS)
@pytest.mark.parametrize("approximation", ["tddft", "tda"])
def test_gpu_and_cpu_excitations_agree_in_iefpcm_ethanol(molecule, method, basis, approximation):
    cpu, gpu = both(MOLECULES[molecule], method, basis, approximation, solvent="ethanol")
    report(f"pcm {molecule} {method} {approximation}", cpu, gpu)
    assert gpu.solvation.epsilon == cpu.solvation.epsilon
    assert gpu.solvation.epsilon_optical == cpu.solvation.epsilon_optical
    check(cpu, gpu)


# Restricted Hartree-Fock is unstable toward triplet excitations for these molecules, so TDHF
# triplets fail on both devices (tests/engine/test_engine_excited_stability.py).
TRIPLET_UNSTABLE = {("ethylene", "hf", "tddft", None), ("pyridine", "hf", "tddft", None),
                    ("pyridine", "hf", "tddft", "ethanol")}


def both_triplets(molecule, method, basis, approximation, solvent=None):
    """Both devices' triplet blocks, or None after checking that both fail as unstable."""
    if (molecule, method, approximation, solvent) not in TRIPLET_UNSTABLE:
        return both(MOLECULES[molecule], method, basis, approximation, solvent, spin="triplet")
    for device in ("cpu", "gpu"):
        with pytest.raises(CalculationFailed) as caught:
            one(MOLECULES[molecule], method, basis, approximation, solvent, "triplet", device)
        assert caught.value.reason == "ground_state_unstable"
    return None


def check_triplets(cpu, gpu):
    """Triplet energies agree to 1e-4 eV, and both devices report zero oscillator strength,
    since a singlet-to-triplet transition is spin-forbidden."""
    assert [s.spin for s in cpu.states + gpu.states] == ["triplet"] * 10
    assert [s.energy_ev for s in gpu.states] == pytest.approx(
        [s.energy_ev for s in cpu.states], abs=1e-4)
    assert [s.oscillator_strength for s in cpu.states + gpu.states] == [0.0] * 10


@pytest.mark.parametrize("molecule", list(MOLECULES))
@pytest.mark.parametrize("method,basis", METHODS)
@pytest.mark.parametrize("approximation", ["tddft", "tda"])
def test_gpu_and_cpu_triplet_excitations_agree_in_the_gas_phase(molecule, method, basis,
                                                                approximation):
    blocks = both_triplets(molecule, method, basis, approximation)
    if blocks is None:
        return
    cpu, gpu = blocks
    report(f"gas-triplet {molecule} {method} {approximation}", cpu, gpu)
    check_triplets(cpu, gpu)


@pytest.mark.parametrize("molecule", list(MOLECULES))
@pytest.mark.parametrize("method,basis", METHODS)
@pytest.mark.parametrize("approximation", ["tddft", "tda"])
def test_gpu_and_cpu_triplet_excitations_agree_in_iefpcm_ethanol(molecule, method, basis,
                                                                 approximation):
    blocks = both_triplets(molecule, method, basis, approximation, "ethanol")
    if blocks is None:
        return
    cpu, gpu = blocks
    report(f"pcm-triplet {molecule} {method} {approximation}", cpu, gpu)
    assert gpu.solvation.epsilon == cpu.solvation.epsilon
    assert gpu.solvation.epsilon_optical == cpu.solvation.epsilon_optical
    check_triplets(cpu, gpu)
