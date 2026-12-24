import pytest

from qchem_workbench.core.molecule import Molecule

from .conftest import run_and_read

H2O2 = Molecule.from_xyz("4\nH2O2\nO 0 0.7375 -0.0528\nO 0 -0.7375 -0.0528\n"
                         "H 0.8190 0.8170 0.4220\nH -0.8190 -0.8170 0.4220\n")


def molecule_hash(result, point) -> str:
    return result.final_molecule.with_coordinates(point.coordinates_angstrom).content_hash


def test_an_o_h_distance_scan_reaches_its_targets_and_warns_that_the_maximum_is_at_the_end(
        make_bundle, water):
    r = run_and_read(make_bundle(water, task="scan", method="hf", basis="def2-svp", device="cpu",
                                 scan={"coordinates": [{"kind": "distance", "atoms": [1, 2],
                                                        "start": 0.9, "stop": 1.1,
                                                        "points": 3}]}))
    assert [p.achieved[0] for p in r.scan.points] == pytest.approx([0.9, 1.0, 1.1], abs=1e-3)
    assert all(p.converged for p in r.scan.points)
    # The HF/def2-SVP O-H minimum lies near 0.95 Å, so 1.1 Å is the highest point and the guess.
    assert r.scan.guess_point == 2 and "end of the scan range" in r.scan.guess_warning
    assert r.final_molecule.content_hash == molecule_hash(r, r.scan.points[2])


def test_a_dihedral_scan_of_hydrogen_peroxide_reaches_each_dihedral_within_0_1_degree(
        make_bundle):
    r = run_and_read(make_bundle(H2O2, task="scan", method="hf", basis="def2-svp", device="cpu",
                                 scan={"coordinates": [{"kind": "dihedral", "atoms": [3, 1, 2, 4],
                                                        "start": 90, "stop": 150,
                                                        "points": 3}]}))
    assert [p.achieved[0] for p in r.scan.points] == pytest.approx([90.0, 120.0, 150.0], abs=0.1)
