"""The [periodic] and [[crystal]] tables of a job file, crystal files and their writers
(core/inputfile.py, structio/crystals.py)."""

from pathlib import Path

import pytest
from periodic_cases import BN_LAYER, SILICON

from qchem_workbench.core.errors import InputError
from qchem_workbench.core.inputfile import parse_job_input
from qchem_workbench.structio.crystals import periodic_jobs, read_crystal_file, write_crystal

STRUCTURES = Path(__file__).parents[1] / "fixtures" / "structures"
INLINE = """
[periodic]
task = "relax-cell"
bands = true

[[crystal]]
name = "silicon"
lattice = [[0, 2.7155, 2.7155], [2.7155, 0, 2.7155], [2.7155, 2.7155, 0]]
atoms = [["Si", 0, 0, 0], ["si", 0.25, 0.25, 0.25]]
fractional = true
"""


def jobs(text: str, **files: bytes):
    return periodic_jobs(parse_job_input(text, Path("job.toml"), script_files={
        k.replace("__", "."): v for k, v in files.items()}))


def test_a_written_out_lattice_with_fractional_atoms_gives_the_silicon_job():
    [job] = jobs(INLINE)
    assert job.structure.content_hash == SILICON.content_hash
    assert (job.structure.name, job.resolved.task, job.resolved.bands) == (
        "silicon", "relax-cell", True)


@pytest.mark.parametrize("name", ["quartz.cif", "si.poscar", "si.extxyz"])
def test_a_crystal_file_is_read_by_its_name_and_recorded_with_its_hash(name):
    data = (STRUCTURES / name).read_bytes()
    [job] = periodic_jobs(parse_job_input(
        f'[periodic]\n[[crystal]]\nfile = "{name}"\n', Path("job.toml"),
        script_files={name: data}))
    assert job.structure.origin.source_name == name
    assert len(job.structure.origin.source_sha256) == 64


def test_the_fixed_atoms_of_a_poscar_become_the_jobs_fixed_atoms():
    data = (STRUCTURES / "si_selective.poscar").read_bytes()
    [job] = jobs('[periodic]\ntask = "relax-atoms"\n[[crystal]]\nfile = "s.poscar"\n',
                 s__poscar=data)
    assert len(job.structure.fixed_atoms) > 0


@pytest.mark.parametrize(("text", "message"), [
    ("[periodic]\n", "at least one [[crystal]] entry"),
    ('[[crystal]]\nfile = "a.cif"\n', "needs a [periodic] table"),
    ('[periodic]\n[calculation]\n[[crystal]]\nfile = "a.cif"\n', "more than one of"),
    ('[periodic]\n[[crystal]]\nfile = "a.cif"\n', "a.cif was not sent"),
    ('[periodic]\n[[crystal]]\nname = "x"\n', "either file, or lattice and atoms"),
    ('[periodic]\n[[molecule]]\nname = "w"\nsmiles = "O"\n', "no [[molecule]] table"),
], ids=["no crystal", "no periodic table", "two calculations", "missing file", "no structure",
        "a molecule"])
def test_a_job_file_that_is_not_a_periodic_job_is_refused_with_the_reason(text, message):
    with pytest.raises(InputError) as refused:
        jobs(text)
    assert message in str(refused.value)


def test_a_molecule_file_without_a_lattice_is_refused_as_a_crystal():
    text = b"2\n\nH 0 0 0\nH 0 0 0.74\n"
    with pytest.raises(InputError, match="has no lattice, so it is not a crystal"):
        jobs('[periodic]\n[[crystal]]\nfile = "h2.extxyz"\n', h2__extxyz=text)


def test_two_crystals_give_two_jobs_in_order():
    assert [j.structure.name for j in jobs(INLINE + INLINE.split("bands = true")[1].replace(
        '"silicon"', '"second"'))] == ["silicon", "second"]


ADSORPTION = """
[periodic]
task = "relax-atoms"

[[crystal]]
name = "He on BN"
file = "layer.json"
adsorbate_atoms = [2]
fixed_atoms = [0]
"""


def test_adsorbate_atoms_give_the_three_jobs_of_an_adsorption_energy_in_one_cell():
    x, y, _ = BN_LAYER.coordinates_angstrom[0]
    with_helium = BN_LAYER.model_copy(update={
        "elements": ("B", "N", "He"),
        "coordinates_angstrom": (*BN_LAYER.coordinates_angstrom, (x, y, 9.0)),
        "lattice_vectors_angstrom": (*BN_LAYER.lattice_vectors_angstrom[:2], (0, 0, 20.0))})
    found = jobs(ADSORPTION, layer__json=with_helium.to_record().model_dump_json().encode())
    assert [(j.role, j.structure.elements, j.structure.fixed_atoms) for j in found] == [
        ("combined", ("B", "N", "He"), (0,)), ("slab", ("B", "N"), (0,)),
        ("adsorbate", ("He",), ())]
    assert len({j.structure.lattice_vectors_angstrom for j in found}) == 1
    assert len({tuple(j.resolved.value("kmesh")) for j in found}) == 1


@pytest.mark.parametrize("format", ["cif", "poscar", "extxyz"])
def test_a_written_crystal_reads_back_with_the_same_cell_and_sites(format):
    suffix = {"cif": ".cif", "poscar": ".vasp", "extxyz": ".extxyz"}[format]
    record, _ = read_crystal_file(f"si{suffix}", write_crystal(SILICON, format).encode())
    back = SILICON.from_record(record)
    # A CIF keeps the cell lengths and angles and not the orientation, so the sites are compared
    # in fractions of the cell.
    for a, b in zip(back.fractional_coordinates(), SILICON.fractional_coordinates(),
                    strict=True):
        assert a == pytest.approx(b, abs=1e-8)
    assert back.lattice_parameters().model_dump() == pytest.approx(
        SILICON.lattice_parameters().model_dump(), abs=1e-6)
    if format != "cif":
        assert back.content_hash == SILICON.content_hash


def test_a_written_poscar_marks_the_fixed_atoms():
    fixed = SILICON.model_copy(update={"fixed_atoms": (1,)})
    lines = write_crystal(fixed, "poscar").splitlines()
    assert lines[7] == "Selective dynamics"
    assert [line[-5:] for line in lines[9:]] == ["T T T", "F F F"]


def test_the_example_job_file_relaxes_silicon_with_bands_and_an_hse06_gap():
    from qchem_workbench.core.inputfile import load_job_input

    [job] = periodic_jobs(load_job_input(Path(__file__).parents[2] / "examples"
                                         / "silicon.toml"))
    assert job.structure.content_hash == SILICON.content_hash
    assert (job.resolved.task, job.resolved.bands, job.resolved.band_gap_method.name) == (
        "relax-cell", True, "hse06")
