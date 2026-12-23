"""The download for a paper of one finished periodic job: the structure as CIF and POSCAR, a
summary, the band structure and the density of states (CSV), the full result (JSON), METHODS.md
and README.txt."""

from collections.abc import Sequence

from ..core.periodic_exports import bands_csv, dos_csv
from ..core.periodic_methods import periodic_citations, periodic_methods_paragraph
from ..core.periodic_result import PeriodicResult
from ..core.periodic_summary import periodic_summary_lines
from ..structio.crystals import SUFFIXES, write_crystal
from .paper import PaperArchive, _file_name, _references, _write


def periodic_paper_zip(job_id: str, name: str, result: PeriodicResult,
                       notes: Sequence[str]) -> PaperArchive:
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
    references = _references(periodic_citations(result))
    contents["METHODS.md"] = (
        f"# Methods\n\n{periodic_methods_paragraph(result)}\n\nReferences:\n\n{references}\n",
        "the methods paragraph and its numbered references")
    readme = [f"{name}: a periodic calculation from Quachem Workbench (job {job_id})", "",
              *notes, "", *(f"{file}: {text}" for file, (_, text) in contents.items())]
    contents["README.txt"] = ("\n".join(readme) + "\n", "this description")
    return _write({file: (lambda text=text: text) for file, (text, _) in contents.items()})
