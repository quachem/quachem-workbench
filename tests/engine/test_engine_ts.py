import pytest

from qchem_workbench.core.molecule import Molecule

from .conftest import run_and_read

# The guesses of the probe of 2026-11-27 (docs/evidence/2026-11-27-spectroscopy-ts-probe):
# probe_ts.py GUESS, and probe.py HCN_TS_GUESS with the hydrogen midway.
GUESS = Molecule.from_xyz("3\nHCN TS guess\nC 0 0 0\nN 1.18 0 0\nH 0.40 1.13 0\n")
MIDWAY = Molecule.from_xyz("3\nHCN TS guess\nC 0 0 0\nN 1.18 0 0\nH 0.59 1.05 0\n")


def test_the_hcn_to_hnc_saddle_point_is_found_from_the_probe_guess(make_bundle):
    # Literal values: probe-ts-cpu.txt (HF/def2-SVP, TRIC): -92.72140066 hartree and 1199.7i,
    # 2267.3 and 2902.4 cm-1, in 6 evaluations.
    r = run_and_read(make_bundle(GUESS, task="ts", method="hf", basis="def2-svp", device="cpu",
                                 ts={"irc": False}))
    assert r.status == "completed"
    assert r.energy_hartree == pytest.approx(-92.72140066, abs=1e-6)
    assert r.vibrations.stationary_point == "first-order saddle"
    assert r.vibrations.frequencies_cm1 == pytest.approx((-1199.7, 2267.3, 2902.4), abs=0.5)
    assert r.ts_search.guess_imaginary_count == 1 and r.ts_search.converged
    assert len(r.ts_search.trajectory) <= 10
    assert r.thermochemistry.excluded_imaginary_cm1 == pytest.approx(-1199.7, abs=0.5)
    assert r.irc is None


def test_a_search_from_the_midway_guess_fails_and_keeps_its_last_structure_and_trajectory(
        make_bundle):
    # probe-cpu.txt: from this guess the search did not converge in 100 steps, so it cannot in
    # 20.
    r = run_and_read(make_bundle(MIDWAY, task="ts", method="hf", basis="def2-svp", device="cpu",
                                 opt_max_steps=20, ts={"irc": False}))
    assert (r.status, r.failure.reason) == ("failed", "ts_search_not_converged")
    assert r.final_molecule.content_hash != MIDWAY.content_hash
    assert r.ts_search.converged is False and len(r.ts_search.trajectory) >= 20
