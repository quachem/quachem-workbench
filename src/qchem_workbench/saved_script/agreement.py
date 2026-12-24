"""How far a rerun of a saved script may differ from its job, for each value it prints.

tests/engine/test_engine_saved_script.py runs jobs and their scripts on the same device and checks
that every value agrees within these figures (water, HCN, formaldehyde, HI and OH-). They are
wider for a structure that the job optimised, for a transition state and on the GPU, because two
such runs end at slightly different structures. No test covers a property step after a GPU
optimisation, so its figures are estimates from the structures' spread (1e-4 angstrom)."""

from dataclasses import dataclass

from ..core.calculation import Task


@dataclass(frozen=True)
class Tolerances:
    """The ground state's figures: hartree, debye, cm-1, km/mol and hartree/K."""

    energy: float
    dipole: float
    orbital: float
    frequency: float
    intensity: float
    thermal: float  # the zero-point energy and the enthalpy
    gibbs: float
    entropy: float = 1e-9
    irc_end: float = 2e-6


def moves_atoms(task: Task) -> bool:
    """Whether the job's final structure is one it optimised."""
    return task in (Task.OPT, Task.OPT_FREQ, Task.TS)


def ground_tolerances(task: Task, device: str) -> Tolerances:
    if device == "gpu":
        return Tolerances(energy=1e-6, dipole=1e-3, orbital=1e-3, frequency=0.5, intensity=0.1,
                          thermal=2e-6, gibbs=4e-6)
    if task is Task.TS:
        return Tolerances(energy=1e-7, dipole=1e-3, orbital=1e-3, frequency=0.5, intensity=0.1,
                          thermal=2e-6, gibbs=4e-6)
    moved = moves_atoms(task) or task is Task.SCAN
    prop = 1e-4 if moved else 2e-5
    return Tolerances(energy=1e-7 if moved else 1e-8, dipole=prop, orbital=prop, frequency=0.05,
                      intensity=0.02, thermal=1e-7, gibbs=2e-7)


def excitation_tolerance(device: str, *, moved: bool) -> float:
    """For an excitation energy in eV and an oscillator strength."""
    if device == "cpu":
        return 1e-4
    return 1e-3 if moved else 2e-4


def shielding_tolerance(device: str, *, moved: bool) -> float:
    """For an isotropic shielding in ppm."""
    if not moved:
        return 1e-3
    return 1e-2 if device == "cpu" else 5e-2
