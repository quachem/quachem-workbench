import pytest

from qchem_workbench.core.result import ScanCoordinate

pytest.importorskip("numpy")

OH = ScanCoordinate(kind="distance", atoms=(1, 2), values=(0.9, 1.0, 1.1), unit="angstrom")
HOOH = ScanCoordinate(kind="dihedral", atoms=(3, 1, 2, 4), values=(90.0, 120.0, 150.0),
                      unit="degree")


def test_a_distance_point_becomes_one_set_line_with_1_based_atoms():
    from qchem_workbench.runner.scan import constraint_text

    assert constraint_text([OH], [1.1]) == "$set\ndistance 1 2 1.1000\n"


def test_a_two_coordinate_point_sets_both_coordinates():
    from qchem_workbench.runner.scan import constraint_text

    assert constraint_text([OH, HOOH], [0.9, 150.0]) == (
        "$set\ndistance 1 2 0.9000\ndihedral 3 1 2 4 150.0000\n")


def test_the_scan_values_come_from_the_resolved_section():
    from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
    from qchem_workbench.runner.scan import scan_coordinates

    calc = resolve(CalculationRequest(task=Task.SCAN, scan={"coordinates": [
        {"kind": "dihedral", "atoms": [3, 1, 2, 4], "start": 150, "stop": 210, "points": 3}]}))
    (c,) = scan_coordinates(calc.scan)
    assert (c.kind, c.atoms, c.values, c.unit) == ("dihedral", (3, 1, 2, 4),
                                                   (150.0, 180.0, -150.0), "degree")
