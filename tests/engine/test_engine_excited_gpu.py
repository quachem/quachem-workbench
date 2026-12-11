"""GPU against CPU for each UV-Vis method, in the gas phase and in IEF-PCM ethanol, for singlets
and triplets, with the step's real settings (5 reported states, 3 extra roots). The step runs on
the GPU only for a method and phase whose tests here pass
(docs/evidence/2026-11-28-uv-vis-gpu-agreement)."""

import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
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
# triplets fail with ground_state_unstable on both devices, which
# test_tdhf_triplets_fail_the_step_as_an_unstable_ground_state in
# tests/engine/test_engine_excited_stability.py checks. The agreement tests leave them out.
TRIPLET_UNSTABLE = {("ethylene", "hf", "tddft", None), ("pyridine", "hf", "tddft", None),
                    ("pyridine", "hf", "tddft", "ethanol")}


def triplet_cases(solvent):
    """(molecule, method, basis, approximation) for each triplet case that runs."""
    return [(molecule, method, basis, approximation)
            for approximation in ("tddft", "tda") for method, basis in METHODS
            for molecule in MOLECULES
            if (molecule, method, approximation, solvent) not in TRIPLET_UNSTABLE]


def check_triplets(cpu, gpu):
    """Triplet energies agree to 1e-4 eV, and both devices report zero oscillator strength,
    since a singlet-to-triplet transition is spin-forbidden."""
    assert [s.spin for s in cpu.states + gpu.states] == ["triplet"] * 10
    assert [s.energy_ev for s in gpu.states] == pytest.approx(
        [s.energy_ev for s in cpu.states], abs=1e-4)
    assert [s.oscillator_strength for s in cpu.states + gpu.states] == [0.0] * 10


@pytest.mark.parametrize("molecule,method,basis,approximation", triplet_cases(None))
def test_gpu_and_cpu_triplet_excitations_agree_in_the_gas_phase(molecule, method, basis,
                                                                approximation):
    cpu, gpu = both(MOLECULES[molecule], method, basis, approximation, spin="triplet")
    report(f"gas-triplet {molecule} {method} {approximation}", cpu, gpu)
    check_triplets(cpu, gpu)


@pytest.mark.parametrize("molecule,method,basis,approximation", triplet_cases("ethanol"))
def test_gpu_and_cpu_triplet_excitations_agree_in_iefpcm_ethanol(molecule, method, basis,
                                                                 approximation):
    cpu, gpu = both(MOLECULES[molecule], method, basis, approximation, "ethanol",
                    spin="triplet")
    report(f"pcm-triplet {molecule} {method} {approximation}", cpu, gpu)
    assert gpu.solvation.epsilon == cpu.solvation.epsilon
    assert gpu.solvation.epsilon_optical == cpu.solvation.epsilon_optical
    check_triplets(cpu, gpu)


# QUESTDB geometries/xyz/benzene.xyz at the same commit (CC3(Full)/aug-cc-pVTZ).
BENZENE = Molecule.from_xyz(
    "C 0.00000000 1.39250263 0.00000000\n"
    "C -1.20594266 0.69625132 0.00000000\n"
    "C -1.20594266 -0.69625132 0.00000000\n"
    "C 0.00000000 -1.39250263 0.00000000\n"
    "C 1.20594266 -0.69625132 0.00000000\n"
    "C 1.20594266 0.69625132 0.00000000\n"
    "H -2.14171592 1.23652026 0.00000000\n"
    "H -2.14171592 -1.23652026 0.00000000\n"
    "H 0.00000000 -2.47304053 0.00000000\n"
    "H 2.14171592 -1.23652026 0.00000000\n"
    "H 2.14171592 1.23652026 0.00000000\n"
    "H 0.00000000 2.47304053 0.00000000", name="benzene")
# The five lowest B3LYP/def2-SVP singlets of BENZENE from a full diagonalisation of PySCF
# 2.15.1's A and B matrices (eV): 1B2u, 1B1u, the bright 1E1u pair and the first of a dark pair
# (docs/evidence/2026-12-09-uv-vis-davidson-space, exact.py).
BENZENE_B3LYP_EV = [5.52472, 6.26971, 7.33247, 7.33247, 7.58572]


@pytest.mark.parametrize("device", ["cpu", "gpu"])
def test_benzene_b3lyp_tddft_finds_the_bright_degenerate_e1u_pair_on_each_device(device):
    block = one(BENZENE, "b3lyp", "def2-svp", "tddft", None, "singlet", device)
    assert [s.energy_ev for s in block.states] == pytest.approx(BENZENE_B3LYP_EV, abs=1e-4)
    assert [s.oscillator_strength for s in block.states[2:4]] == pytest.approx(
        [0.5926, 0.5926], abs=1e-3)


@pytest.mark.parametrize("approximation", ["tddft", "tda"])
def test_gpu_and_cpu_excitations_of_benzene_agree_in_the_gas_phase(approximation):
    cpu, gpu = both(BENZENE, "b3lyp", "def2-svp", approximation)
    report(f"gas benzene b3lyp {approximation}", cpu, gpu)
    check(cpu, gpu)
