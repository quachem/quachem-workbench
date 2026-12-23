import geometric
import pytest

from qchem_workbench.runner.envcheck import version_tuple
from qchem_workbench.runner.irc import run_irc

from .conftest import run_and_read
from .test_engine_ts import GUESS

# probe-ts-cpu.txt (docs/evidence/2026-11-27-spectroscopy-ts-probe): the last IRC energies of
# the two directions, HCN and HNC.
HCN_E, HNC_E = -92.8013889099, -92.7858171779


def test_the_irc_from_the_hcn_saddle_point_ends_at_hcn_and_at_hnc(make_bundle):
    r = run_and_read(make_bundle(GUESS, task="ts", method="hf", basis="def2-svp", device="cpu"))
    ends = {e.direction: e for e in r.irc.ends}
    assert sorted(e.optimised_energy_hartree for e in ends.values()) == pytest.approx(
        sorted((HCN_E, HNC_E)), abs=2e-5)
    assert {frozenset(map(tuple, e.bonds)) for e in ends.values()} == {
        frozenset({(0, 1), (0, 2)}), frozenset({(0, 1), (1, 2)})}
    assert r.irc.topology_step and r.irc.problem is None and r.irc.evaluations <= 120
    assert all(e.fragments == ("CHN",) for e in ends.values())
    forward = [p for p in r.irc.points if p.direction == "forward"]
    assert forward[0].path_bohr_amu == 0.0 and forward[0].energy_hartree == pytest.approx(
        r.energy_hartree, abs=1e-6)


# The venv-engine job runs these tests at the runner's version floor, geomeTRIC 1.1, which this
# test does not describe.
@pytest.mark.skipif(version_tuple(geometric.__version__) < (1, 1, 1),
                    reason="describes geomeTRIC 1.1.1 and later")
def test_the_irc_fails_without_the_topology_step_at_geometric_1_1_1(hcn_saddle):
    # When this test fails at a newer geomeTRIC, the upstream fix has arrived: remove the
    # topology step (docs/evidence/2026-11-28-geometric-irc-report, leeping/geomeTRIC#256).
    assert geometric.__version__ == "1.1.1"
    molecule, calc, hessian = hcn_saddle
    with pytest.raises(AttributeError, match="'super' object has no attribute 'molecules'"):
        run_irc(molecule, calc, "cpu", hessian, None, build_topology=False)
