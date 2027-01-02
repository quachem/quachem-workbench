"""The download for a paper of one finished periodic job: the structure as CIF and POSCAR, a
summary, the band structure and the density of states (CSV), the full result (JSON), METHODS.md
and README.txt; and the downloads of an equation of state, with a folder for each volume, and of
elastic constants and of magnetic orders, with a folder for each job."""

from collections.abc import Sequence

from ..core.elastic_sets import ElasticConstants, elastic_csv, elastic_lines
from ..core.eos_sets import EquationOfState, eos_csv, fit_lines
from ..core.magnetic_sets import MagneticOrders, order_lines, orders_csv
from ..core.periodic_exports import bands_csv, dos_csv
from ..core.periodic_methods import periodic_citations, periodic_methods_paragraph
from ..core.periodic_result import PeriodicResult
from ..core.periodic_summary import periodic_summary_lines
from ..structio.crystals import SUFFIXES, write_crystal
from .paper import PaperArchive, _file_name, _references, _write


def _job_contents(job_id: str, name: str, result: PeriodicResult,
                  notes: Sequence[str]) -> dict[str, tuple[str, str]]:
    """The files of one job: the text of each and what it holds, by file name."""
    stem = _file_name(name)
    structure = result.final_structure
    contents: dict[str, tuple[str, str]] = {
        f"{stem}{SUFFIXES[f]}": (write_crystal(structure, f), text) for f, text in (
            ("cif", "the final structure as a CIF in P 1, with every atom of the cell"),
            ("poscar", "the final structure as a VASP 5 POSCAR"))}
    lines = [f"{name} (job {job_id})", *notes, *periodic_summary_lines(result)]
    contents[f"{stem}-summary.txt"] = ("\n".join(lines) + "\n",
                                       "the energy, the lattice, the band gap and the notes")
    if result.dos is not None:
        contents[f"{stem}-dos.csv"] = (dos_csv(name, result),
                                       "the density of states, total and per element")
    if result.bands is not None:
        contents[f"{stem}-bands.csv"] = (bands_csv(name, result),
                                         "the band energies along the standard path")
    contents[f"{stem}-result.json"] = (result.model_dump_json(indent=1) + "\n",
                                       "the full result with its settings and provenance")
    return contents


def periodic_paper_zip(job_id: str, name: str, result: PeriodicResult,
                       notes: Sequence[str]) -> PaperArchive:
    contents = _job_contents(job_id, name, result, notes)
    references = _references(periodic_citations(result))
    contents["METHODS.md"] = (
        f"# Methods\n\n{periodic_methods_paragraph(result)}\n\nReferences:\n\n{references}\n",
        "the methods paragraph and its numbered references")
    readme = [f"{name}: a periodic calculation from Quachem Workbench (job {job_id})", "",
              *notes, "", *(f"{file}: {text}" for file, (_, text) in contents.items())]
    contents["README.txt"] = ("\n".join(readme) + "\n", "this description")
    return _write({file: (lambda text=text: text) for file, (text, _) in contents.items()})


def _series_files(name: str, done: Sequence[tuple[str, str, PeriodicResult]], methods: str,
                  references: Sequence[str], notes: Sequence[str]) -> dict[str, str]:
    """METHODS.md and a folder for each finished job, given as (job ID, job name, result)."""
    numbered = "\n".join(f"{i}. {full}" for i, full in enumerate(references, 1))
    files = {"METHODS.md": f"# Methods: {name}\n\n{methods}\n\nReferences:\n\n{numbered}\n"}
    for job_id, job_name, result in done:
        for file, (text, _) in _job_contents(job_id, job_name, result, notes).items():
            files[f"{_file_name(job_name)}/{file}"] = text
    return files


def eos_paper_zip(name: str, done: Sequence[tuple[str, str, PeriodicResult]],
                  eos: EquationOfState, reason: str | None, methods: str,
                  references: Sequence[str], notes: Sequence[str]) -> PaperArchive:
    """An equation of state: its energies and fit (CSV), one METHODS.md, README.txt and a folder
    for each finished volume, given as (job ID, job name, result). `reason` says why there is no
    fit."""
    files = {"equation-of-state.csv": eos_csv(name, eos, notes),
             **_series_files(name, done, methods, references, notes)}
    about = fit_lines(eos) if eos.fit is not None else [f"No fit: {reason}"]
    readme = [f"{name}: an equation of state from Quachem Workbench", "", *notes, "", *about,
              *(f"warning: {w}" for w in eos.warnings),
              *([eos.shape_note] if eos.shape_note else []), "",
              "equation-of-state.csv: the energy at each volume, the fit and its residuals",
              "METHODS.md: the methods paragraph and its numbered references",
              "One folder for each volume: the structure (CIF and POSCAR), a summary, the density "
              "of states and the full result"]
    files["README.txt"] = "\n".join(readme) + "\n"
    return _write({file: (lambda text=text: text) for file, text in files.items()})


def elastic_paper_zip(name: str, done: Sequence[tuple[str, str, PeriodicResult]],
                      found: ElasticConstants, reason: str | None, methods: str,
                      references: Sequence[str], notes: Sequence[str]) -> PaperArchive:
    """Elastic constants: the stresses and the fit (CSV), one METHODS.md, README.txt and a folder
    for each finished strained cell. `reason` says why there is no fit."""
    files = {"elastic-constants.csv": elastic_csv(name, found, notes),
             **_series_files(name, done, methods, references, notes)}
    readme = [f"{name}: elastic constants from Quachem Workbench", "", *notes, "",
              *elastic_lines(found), *([] if found.fit is not None else [f"No fit: {reason}"]),
              *(f"warning: {w}" for w in found.warnings), "",
              "elastic-constants.csv: the stress of each strained cell, the fit and its residuals",
              "METHODS.md: the methods paragraph and its numbered references",
              "One folder for each strained cell: the structure (CIF and POSCAR), a summary, the "
              "density of states and the full result"]
    files["README.txt"] = "\n".join(readme) + "\n"
    return _write({file: (lambda text=text: text) for file, text in files.items()})


def magnetic_paper_zip(name: str, done: Sequence[tuple[str, str, PeriodicResult]],
                       found: MagneticOrders, methods: str, references: Sequence[str],
                       notes: Sequence[str]) -> PaperArchive:
    """A comparison of magnetic orders: the energies and moments (CSV), one METHODS.md, README.txt
    and a folder for each finished order."""
    files = {"magnetic-orders.csv": orders_csv(name, found, notes),
             **_series_files(name, done, methods, references, notes)}
    readme = [f"{name}: magnetic orders from Quachem Workbench", "", *notes, "",
              *order_lines(found), *(f"warning: {w}" for w in found.warnings), "",
              "magnetic-orders.csv: the energy and the moments of each order",
              "METHODS.md: the methods paragraph and its numbered references",
              "One folder for each order: the structure (CIF and POSCAR), a summary, the density "
              "of states of each spin and the full result"]
    files["README.txt"] = "\n".join(readme) + "\n"
    return _write({file: (lambda text=text: text) for file, text in files.items()})
