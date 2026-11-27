import json

from qchem_workbench.core.result import Result


def test_a_result_records_its_nuclear_repulsion_and_dispersion_energies(completed_result):
    result = completed_result.model_copy(update={"nuclear_repulsion_hartree": 9.1681932603,
                                                 "dispersion_hartree": -0.000394})
    again = Result.model_validate_json(result.model_dump_json())
    assert (again.nuclear_repulsion_hartree, again.dispersion_hartree) == (9.1681932603,
                                                                          -0.000394)


def test_a_result_written_before_the_energy_terms_existed_still_reads(completed_result):
    data = json.loads(completed_result.model_dump_json())
    data.pop("nuclear_repulsion_hartree")
    data.pop("dispersion_hartree")
    old = Result.model_validate(data)
    assert old.nuclear_repulsion_hartree is None and old.dispersion_hartree is None
