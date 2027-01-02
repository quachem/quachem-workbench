"""The download for a paper: one ZIP of one job or of a whole job set.

For one job the ZIP holds the structure (XYZ), the summary as text, the full result (JSON), the
frequencies scaled by the factor the IR tab starts with (CSV, when the result has frequencies;
core/scale_factors.py, starting_factor), the measured peaks saved with the job (JSON, when there
are any), the plain PySCF script that runs the same calculation (when the workbench can
write one), the UV-Vis spectrum broadened with the width and shift saved with the job and the
table of excited states (CSV, when the UV-Vis step finished with states), the measured UV-Vis
bands saved with the job (JSON, when there are any), METHODS.md with the methods paragraph and
its numbered references, and README.txt, which says what each file holds. For a job set it
holds one folder per molecule with those files, and beside them every structure in one XYZ file,
the comparison of the set's energies (CSV), the broadened IR spectra of every molecule on one grid
(CSV) and one METHODS.md whose paragraph names every molecule. A reaction set's ZIP adds its
barriers and reaction energies (CSV), and METHODS.md says how they were computed. An NMR set's
METHODS.md says where its conformers came from.

The ZIP is written one file at a time into a spooled temporary file, which is held in memory up
to SPOOL_BYTES and written to the system's temporary folder beyond that; the operating system
deletes it when it is closed. Each file's text is made only when it is written. Writing stops
with PaperTooLarge as soon as the ZIP passes MAX_PAPER_BYTES (200 MB, a workbench bound;
docs/decisions.md, "The download for a paper (provisional)").

A script job's ZIP (script_paper_zip) holds one folder with the script, its input files, the
structure it read, the output files its result lists, its log, its result (JSON) and README.txt
with the trust label, the job's notes, the methods sentence and a docker run line that runs the
script again in the same engine image. Each output file is read without following a link and
only while its size and SHA-256 match the result's record (storage/output_files.py).
"""

import json
import os
import re
import tempfile
import zipfile
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Literal

from ..core.bundle import SCRIPT_LOG
from ..core.isomers import IsomerGroup, compare, result_isomer_input
from ..core.methods import method_display
from ..core.methods_text import (
    citations_for,
    citations_in,
    finished_excited_states,
    methods_paragraph,
    scf_warnings,
    script_citations,
    script_methods_paragraph,
    set_citations,
    set_methods_paragraph,
    uv_vis_warnings,
    with_citations,
)
from ..core.minimum import not_minimum_cause, not_minimum_label
from ..core.molecule import Molecule
from ..core.reaction_sets import BarrierTable, barrier_sentences
from ..core.result import Result, is_stub, step_failed_line
from ..core.scale_factors import JobScaleFactors, StartingFactor, common_factor, starting_factor
from ..core.script_result import TRUST_LABEL, ScriptResult
from ..core.setting_names import setting_label
from ..core.spectrum import UvVisDisplay
from ..core.spectrum_files import (
    DEFAULT_IR_FWHM_CM1,
    uv_vis_csv,
    uv_vis_states_csv,
)
from ..core.spectrum_match import GRID_FROM_CM1, GRID_STEP_CM1, GRID_TO_CM1, predicted_curve
from ..core.units import HARTREE_TO_EV
from .annotations import IrAnnotations, UvVisAnnotations
from .docker_run import docker_run_line
from .output_files import OutputFileRefused, open_inside, read_listed

MAX_PAPER_BYTES = 200 * 1024 * 1024
SPOOL_BYTES = 4 * 1024 * 1024  # a ZIP larger than this is written to a temporary file on disk
_CHUNK = 1024 * 1024
DEFAULT_FWHM_CM1 = DEFAULT_IR_FWHM_CM1
GAS_PHASE = "All results are gas-phase values."
STAND_IN_LINE = ("STAND-IN DATA: no calculation was run; these values must not be reported as "
                 "results.")
_UNSAFE = re.compile(r'[\x00-\x1f\x7f<>:"/\\|?*]')


# Names Windows cannot give a file or folder, with or without an extension.
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
             *(f"LPT{i}" for i in range(1, 10))}
# The set ZIP's own top-level files; a molecule folder never takes one of these names.
SET_FILES = ("METHODS.md", "README.txt", "structures.xyz", "comparison.csv", "spectra.csv",
             "barriers.csv")
TOO_LARGE = ("the download for a paper would be larger than 200 MB, the workbench's limit; "
             "export the project instead")


class PaperTooLarge(ValueError):
    """The ZIP for a paper would be larger than MAX_PAPER_BYTES."""


class NothingToDownload(ValueError):
    """No job of the download has a completed result."""


@dataclass
class PaperArchive:
    """A finished ZIP for a paper: an open temporary file positioned at its start, its size in
    bytes and how many files it holds. Whoever serves it closes it, which deletes it."""

    file: IO[bytes]
    size: int
    files: int

    def close(self) -> None:
        self.file.close()


@dataclass(frozen=True)
class PaperEntry:
    """One job of the download: its name, what it calculated, its result, the IR and UV-Vis data
    the researcher saved with it and the scale factors the workbench offers for the result (None
    when the result has no frequencies or the caller did not look them up). A job whose
    ground-state task finished and whose UV-Vis step failed counts as completed here, so its
    files are written; the set's comparison still leaves its energy out."""

    job_id: str
    name: str
    task: str
    method: str
    basis: str
    result: Result | None
    provisional_defaults: tuple[str, ...] = ()
    annotations: IrAnnotations | None = None
    offers: JobScaleFactors | None = None
    uv_vis: UvVisAnnotations | None = None
    # The notes of the job's unvalidated capabilities (core/validation_status.py).
    unvalidated: tuple[str, ...] = ()
    # The NMR files of a job with shifts, as (name suffix, text): the shifts of each nucleus
    # with the conversion the NMR view uses, and the measured shifts saved with the job.
    nmr_files: tuple[tuple[str, str], ...] = ()
    # The PySCF script that runs the same calculation (saved_script/), or None when the
    # workbench cannot write one.
    # Its file name and text.
    script: tuple[str, str] | None = None

    @property
    def uv_vis_display(self) -> UvVisDisplay:
        """The broadening width and shift saved with the job, otherwise the defaults."""
        return self.uv_vis.display if self.uv_vis is not None else UvVisDisplay()

    @property
    def completed(self) -> bool:
        return self.result is not None and (
            self.result.status == "completed" or self.result.keeps_ground_state)

    @property
    def step_failed(self) -> bool:
        """The ground-state task finished and a property step failed."""
        return self.result is not None and self.result.keeps_ground_state

    @property
    def failed_step_text(self) -> str:
        """"the UV-Vis step of <name>" or "the NMR step of <name>"."""
        return f"the {self.result.failed_step_name} step of {self.name}"


def _file_name(name: str) -> str:
    cleaned = _UNSAFE.sub("_", name).strip(" .") or "job"
    if cleaned.split(".")[0].upper() in _RESERVED:
        cleaned = f"_{cleaned}"
    return cleaned


def _number(value: float, places: int = 4) -> str:
    return f"{value:.{places}f}".rstrip("0").rstrip(".")


def _xyz(molecule: Molecule, comment: str) -> str:
    rows = [f"{e:<2} {x:14.8f} {y:14.8f} {z:14.8f}"
            for e, (x, y, z) in zip(molecule.elements, molecule.coordinates_angstrom, strict=True)]
    return f"{len(molecule.elements)}\n{' '.join(comment.split())}\n" + "\n".join(rows) + "\n"


def _comment(entry: PaperEntry) -> str:
    stub = f"{STAND_IN_LINE} " if is_stub(entry.result) else ""
    return f"{stub}{entry.name} {entry.method}/{entry.basis} job {entry.job_id} (gas phase)"


def _hartree(value: float) -> str:
    return f"{value:.10f} hartree"


def summary_text(entry: PaperEntry) -> str:
    """The summary as the Export tab's "Download the summary (text)" writes it."""
    r = entry.result
    assert r is not None
    lines = [f"{entry.name}: {entry.task}, {entry.method}/{entry.basis}, job {entry.job_id}"]
    if r.keeps_ground_state and r.failure is not None:
        lines += [f"The UV-Vis step of this job failed: {r.failure.message}",
                  "The ground-state results are complete."]
    if is_stub(r):
        lines.append(f"STAND-IN DATA. {STAND_IN_LINE}")
    lines.append(GAS_PHASE)
    if r.energy_hartree is not None:
        lines.append(f"Electronic energy: {_hartree(r.energy_hartree)}")
    vib = r.vibrations
    if vib is not None and not vib.is_minimum:
        cause = not_minimum_cause([f for f in vib.frequencies_cm1 if f < 0],
                                  not vib.residual_gradient.is_stationary)
        lines.append(not_minimum_label(vib.imaginary_count, entry.task, cause or None))
    if r.dipole_debye:
        x, y, z = r.dipole_debye
        magnitude = (x * x + y * y + z * z) ** 0.5
        lines.append(f"Dipole moment about the centre of mass: {magnitude:.4f} D "
                     f"(x {x:.4f}, y {y:.4f}, z {z:.4f} D)")
    if r.orbitals:
        homo, lumo = r.orbitals.homo_hartree, r.orbitals.lumo_hartree
        lines.append(f"HOMO: {homo:.6f} hartree ({homo * HARTREE_TO_EV:.3f} eV)")
        if lumo is not None:
            lines.append(f"LUMO: {lumo:.6f} hartree ({lumo * HARTREE_TO_EV:.3f} eV)")
            lines.append(f"HOMO-LUMO gap: {(lumo - homo) * HARTREE_TO_EV:.3f} eV")
    t = r.thermochemistry
    if t is not None and vib is not None and vib.is_minimum:
        lines += [f"Thermochemistry at {t.temperature_k:.10g} K and {t.pressure_pa:.10g} Pa "
                  f"(point group {t.point_group}, symmetry number {t.symmetry_number}):",
                  f"  zero-point energy (a correction to E): {_hartree(t.zpe_hartree)}",
                  f"  enthalpy H (absolute, includes E): {_hartree(t.enthalpy_hartree)}",
                  f"  Gibbs energy G (absolute, includes E): {_hartree(t.gibbs_hartree)}"]
    warnings = [w for w in (vib.residual_gradient.warning if vib else None,
                            r.thermochemistry_warning) if w]
    lines += [f"Warning: {w}" for w in [*warnings, *scf_warnings(r), *uv_vis_warnings(r),
                                      *entry.unvalidated]]
    if entry.provisional_defaults:
        names = ", ".join(setting_label(k) for k in entry.provisional_defaults)
        lines.append(f"Provisional defaults, pending a chemist's review: {names}.")
    lines += ["", "Methods", methods_paragraph(r, entry.uv_vis_display)]
    citations = citations_for(r, entry.uv_vis_display)
    if citations:
        lines += ["", "References", *(f"{i}. {c.full}" for i, c in enumerate(citations, 1))]
    return "\n".join(lines) + "\n"


def job_factor(entry: PaperEntry) -> StartingFactor:
    """The factor the job's IR tab starts with: the saved one, otherwise the fitted one for the
    job's engine image, otherwise the first published one, otherwise 1."""
    a = entry.annotations
    return starting_factor(a.scale_factor if a is not None else None, entry.offers)


def frequencies_csv(entry: PaperEntry) -> str:
    """The frequencies as the IR tab's CSV download writes them, scaled by the factor the IR tab
    starts with, which the header names with its source."""
    vib = entry.result.vibrations if entry.result else None
    assert vib is not None
    start = job_factor(entry)
    factor = start.factor
    lines = [*([f"# {STAND_IN_LINE}"] if is_stub(entry.result) else []),
             "# Harmonic frequencies and IR intensities; gas-phase values",
             f"# Scale factor {factor:g} ({start.source})",
             "mode,harmonic_cm1,scaled_cm1,intensity_km_mol,imaginary"]
    for i, (f, inten) in enumerate(zip(vib.frequencies_cm1, vib.ir_intensities_km_mol,
                                       strict=True), 1):
        scaled = "" if f < 0 else _number(f * factor)
        lines.append(f"{i},{f:g},{scaled},{inten:g},{'true' if f < 0 else 'false'}")
    return "\n".join(lines) + "\n"


def _measured_json(entry: PaperEntry) -> str:
    a = entry.annotations
    assert a is not None
    body = {"job_id": entry.job_id, "name": entry.name,
            "peaks": [p.model_dump(mode="json") for p in a.peaks],
            "scale_factor": a.scale_factor, "fwhm": a.fwhm,
            "trace": a.trace.model_dump(mode="json") if a.trace else None}
    return json.dumps(body, indent=1, ensure_ascii=False) + "\n"


def _bands_json(entry: PaperEntry) -> str:
    a = entry.uv_vis
    assert a is not None
    body = {"job_id": entry.job_id, "name": entry.name,
            "bands": [b.model_dump(mode="json") for b in a.bands],
            "fwhm_ev": a.fwhm_ev, "shift_ev": a.shift_ev,
            "trace": a.trace.model_dump(mode="json") if a.trace else None}
    return json.dumps(body, indent=1, ensure_ascii=False) + "\n"


# Each file's name and what writes it: its text, its bytes, or its bytes in chunks.
Files = dict[str, Callable[[], str | bytes | Iterable[bytes]]]


def _job_files(entry: PaperEntry, stem: str) -> Files:
    """The files of one completed job, each named `stem` and a suffix."""
    r = entry.result
    assert r is not None
    files: Files = {}
    molecule = r.final_molecule
    if molecule is not None:
        files[f"{stem}.xyz"] = lambda: _xyz(molecule, _comment(entry))
    files[f"{stem}-summary.txt"] = lambda: summary_text(entry)
    files[f"{stem}-result.json"] = lambda: r.model_dump_json(indent=1) + "\n"
    if r.vibrations is not None:
        files[f"{stem}-frequencies.csv"] = lambda: frequencies_csv(entry)
    if entry.annotations is not None and entry.annotations.peaks:
        files[f"{stem}-measured-peaks.json"] = lambda: _measured_json(entry)
    if finished_excited_states(r) is not None:
        files[f"{stem}-uv-vis.csv"] = lambda: uv_vis_csv(entry.name, r, entry.uv_vis_display)
        files[f"{stem}-uv-vis-states.csv"] = lambda: uv_vis_states_csv(entry.name, r)
    if entry.uv_vis is not None and entry.uv_vis.bands:
        files[f"{stem}-measured-bands.json"] = lambda: _bands_json(entry)
    for suffix, text in entry.nmr_files:
        files[f"{stem}{suffix}"] = lambda text=text: text
    if entry.script is not None:
        folder, slash, _ = stem.rpartition("/")
        name, script = entry.script
        files[f"{folder}{slash}{name}"] = lambda: script
    files.update(_ts_files(stem, r))
    return files


def marked_stand_in(text: str, result, kind: Literal["csv", "xyz"]) -> str:
    """The file's text, with the stand-in label added when the stub engine wrote the result: a
    comment line at the top of a CSV file, and the start of every frame's comment in an XYZ
    file."""
    if not is_stub(result):
        return text
    if kind == "csv":
        return f"# {STAND_IN_LINE}\n{text}"
    lines = text.splitlines()
    frame = int(lines[0]) + 2
    for i in range(1, len(lines), frame):
        lines[i] = f"{STAND_IN_LINE} {lines[i]}"
    return "\n".join(lines) + "\n"


def _ts_files(stem: str, r) -> dict:
    """The transition-state and scan files: the IRC path as CSV and XYZ, the imaginary mode as
    an XYZ animation, and the scan as CSV (core/ts_exports.py)."""
    from ..core.ts_exports import irc_csv, irc_xyz, mode_frames, scan_csv

    files = {}
    if r.irc is not None and r.irc.points:
        files[f"{stem}-irc.csv"] = lambda: marked_stand_in(irc_csv(r), r, "csv")
        files[f"{stem}-irc.xyz"] = lambda: marked_stand_in(irc_xyz(r), r, "xyz")
    vib = r.vibrations
    if (vib is not None and vib.normal_modes and r.final_molecule is not None
            and vib.stationary_point == "first-order saddle"):
        files[f"{stem}-imaginary-mode.xyz"] = lambda: marked_stand_in(
            mode_frames(r.final_molecule, vib.normal_modes[0]), r, "xyz")
    if r.scan is not None:
        files[f"{stem}-scan.csv"] = lambda: marked_stand_in(scan_csv(r), r, "csv")
    return files


def _references(citations) -> str:
    return "\n".join(f"{i}. {c.full}" for i, c in enumerate(citations, 1))


def _methods_document(done: Sequence[PaperEntry], set_name: str | None,
                      closing: str = "") -> str:
    title = f"# Methods: {set_name}" if set_name else f"# Methods: {done[0].name}"
    if set_name is None:
        r, display = done[0].result, done[0].uv_vis_display
        paragraph, citations = methods_paragraph(r, display), citations_for(r, display)
    else:
        pairs = [(e.name, e.result, e.uv_vis_display) for e in done]
        paragraph, citations = set_methods_paragraph(pairs), set_citations(pairs)
    if closing:
        paragraph += f"\n\n{with_citations(closing)}"
        citations = list(dict.fromkeys([*citations, *citations_in(closing)]))
    refs = _references(citations)
    stepped = [e for e in done if e.step_failed]
    step = ""
    if stepped:
        step = ((_failed_steps(stepped) + " failed; the ground-state results are complete and "
                 "are included.") if set_name else step_failed_line(stepped[0].result)) + "\n\n"
    return (f"{title}\n\n{GAS_PHASE}\n\n{step}{paragraph}\n"
            + (f"\n## References\n\n{refs}\n" if refs else ""))


def barriers_csv(table: BarrierTable, stub: bool = False) -> str:
    """A reaction set's barriers in kJ/mol, in the format of the set page's CSV
    (web/app/src/sets/reaction.ts, barriersCsv)."""
    def cell(value: float | None) -> str:
        return "" if value is None else f"{value:.4f}"

    state = "1 mol/L" if table.choices.standard_state == "1M" else "1 atm"
    temperature = (f"; temperature: {table.temperature_k:.10g} K"
                   if table.temperature_k is not None else "")
    lines = [*([f"# {STAND_IN_LINE}"] if stub else []),
             "# Barriers and reaction energies in kJ/mol; gas-phase values",
             f"# Standard state for Gibbs energies: {state}{temperature}",
             *(f"# {text}" for text in (*table.warnings, table.connection.text) if text),
             "quantity,forward_kj_mol,forward_from_reactant_complex_kj_mol,reverse_kj_mol,"
             "reaction_kj_mol"]
    lines += [",".join((r.quantity, cell(r.forward_kj), cell(r.forward_from_complex_kj),
                        cell(r.reverse_kj), cell(r.reaction_kj))) for r in table.rows]
    return "\n".join(lines) + "\n"


def comparison_csv(groups: Sequence[IsomerGroup]) -> str:
    """The set's ranking as the job set page's "Download the energies (CSV)" writes it."""
    stub = any(r.stand_in for g in groups for r in g.rows)

    def quoted(text: str) -> str:
        return '"' + text.replace('"', '""') + '"'

    def kj(value: float | None) -> str:
        return "" if value is None else f"{value:.4f}"

    lines = [*([f"# {STAND_IN_LINE}"] if stub else []),
             "# Relative energies; gas-phase values",
             "# dE_ZPE, dH and population are provisional until a chemist reviews how the "
             "workbench computes them",
             "level,level_display,rank,name,job_id,formula,E_hartree,dE_kJ_mol,"
             "dE_ZPE_kJ_mol,G_hartree,dG_kJ_mol,dH_kJ_mol,population,minimum_check,note"]
    for g in groups:
        for r in g.rows:
            lines.append(",".join([
                g.level, quoted(g.level_display), "" if r.rank is None else str(r.rank),
                quoted(r.name), r.job_id,
                r.formula or "", "" if r.energy_hartree is None else repr(r.energy_hartree),
                kj(r.delta_e_kj), kj(r.delta_e_zpe_kj),
                "" if r.gibbs_hartree is None else repr(r.gibbs_hartree), kj(r.delta_g_kj),
                kj(r.delta_h_kj), "" if r.population is None else f"{r.population:.6g}",
                quoted(r.minimum_check), quoted(r.note) if r.note else ""]))
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class LevelSpectra:
    """The scale factor and line width that spectra.csv uses for every molecule at one level of
    theory, and where each comes from."""

    level: str  # as researchers write it, such as r2SCAN-3c
    factor: float
    factor_source: str
    fwhm: float
    fwhm_source: str


def level_spectra(entries: Sequence[PaperEntry]) -> LevelSpectra:
    """One factor and one line width for the molecules of one level of theory, as the job set
    page uses one factor and one line width for every curve. The factor is the one every job of
    the level starts with on its IR tab (job_factor), and 1 (unscaled) when the jobs start with
    different factors, for example because they ran on different engine images or the researcher
    saved different factors with them; the job set page applies the same rule (common_factor), so
    the file never holds scaled and unscaled curves of one level side by side. The line width is
    the one saved with every job, otherwise 10 cm⁻¹ (the IR tab's starting width)."""
    first = entries[0]
    starts = [job_factor(e) for e in entries]
    factor = common_factor(starts)
    widths = {e.annotations.fwhm if e.annotations else None for e in entries}
    fwhm = next(iter(widths)) if len(widths) == 1 else None
    every = "every job" if len(entries) > 1 else "the job"
    sources = list(dict.fromkeys(s.source for s in starts))
    kinds = {s.kind for s in starts}
    if factor is None:
        values = sorted({f"{s.factor:g}" for s in starts})
        factor_source = (f"unscaled, because the jobs at this level start with different factors "
                         f"({', '.join(values[:-1])} and {values[-1]}); each job's frequencies "
                         "file uses its own")
    elif kinds == {"saved"}:
        factor_source = f"saved with {every} at this level by the researcher"
    elif kinds == {"unscaled"}:
        factor_source = ("unscaled; no job at this level has a saved factor, and no factor is "
                         "offered for the level of theory")
    elif len(sources) == 1:
        factor_source = sources[0] + (f", for {every} at this level" if len(entries) > 1 else "")
    else:
        factor_source = "the same factor for every job at this level: " + "; ".join(sources)
    if fwhm is not None:
        fwhm_source = f"saved with {every} at this level"
    elif widths == {None}:
        fwhm_source = "the workbench's display default"
    else:
        fwhm_source = ("the workbench's display default, because the jobs at this level have "
                       "different saved line widths or some have none")
    return LevelSpectra(level=method_display(first.method, first.basis),
                        factor=1.0 if factor is None else factor, factor_source=factor_source,
                        fwhm=DEFAULT_FWHM_CM1 if fwhm is None else fwhm, fwhm_source=fwhm_source)


def spectra_csv(done: Sequence[PaperEntry]) -> str | None:
    """One column of broadened intensity (km/mol) per molecule with frequencies, on a 2 cm⁻¹
    grid from 400 to 4000 cm⁻¹, with one scale factor and one line width for each level of
    theory (level_spectra); None when no molecule has frequencies."""
    with_modes = [e for e in done if e.result and e.result.vibrations is not None]
    if not with_modes:
        return None
    by_level: dict[tuple[str, str], list[PaperEntry]] = {}
    for e in with_modes:
        by_level.setdefault((e.method, e.basis), []).append(e)
    rules = {key: level_spectra(members) for key, members in by_level.items()}
    several = len(rules) > 1
    count = round((GRID_TO_CM1 - GRID_FROM_CM1) / GRID_STEP_CM1) + 1
    grid = [GRID_FROM_CM1 + GRID_STEP_CM1 * i for i in range(count)]
    columns, names = [], []
    for e in with_modes:
        rule = rules[(e.method, e.basis)]
        vib = e.result.vibrations
        modes = list(zip(vib.frequencies_cm1, vib.ir_intensities_km_mol, strict=True))
        columns.append(predicted_curve(modes, rule.factor, rule.fwhm, grid))
        name = f"{e.name} ({rule.level})" if several else e.name
        names.append('"' + name.replace('"', '""') + '"')
    stub = any(is_stub(e.result) for e in with_modes)
    settings = [f"# {r.level}: scale factor {r.factor:g} ({r.factor_source}); line width "
                f"{r.fwhm:g} cm-1 ({r.fwhm_source})" for r in rules.values()]
    lines = [*([f"# {STAND_IN_LINE}"] if stub else []),
             "# Predicted IR spectra (Lorentzian bands, imaginary modes left out); gas-phase "
             "values; intensity in km/mol",
             *settings,
             f"wavenumber_cm1,{','.join(names)}"]
    for i, x in enumerate(grid):
        lines.append(_number(x, 1) + "," + ",".join(f"{c[i]:.6g}" for c in columns))
    return "\n".join(lines) + "\n"


def _readme(entries: Sequence[PaperEntry], done: Sequence[PaperEntry],
            set_name: str | None, files: Sequence[str]) -> str:
    lines = [f"This archive holds the job set {set_name} for a paper." if set_name
             else f"This archive holds the job {entries[0].name} for a paper.",
             "", GAS_PHASE]
    stub = [e.name for e in done if is_stub(e.result)]
    if stub:
        lines += ["", "The results of " + ", ".join(stub) + " are stand-in values from the "
                  "workbench's stub engine: no calculation was run, so they must not be "
                  "reported as results."]
    stepped = [e for e in done if e.step_failed]
    if stepped:
        lines += ["", _failed_steps(stepped) + " failed. The ground-state "
                  "results are complete and are in this archive, and the energy comparison "
                  "leaves its energy out." if set_name else
                  f"The {stepped[0].result.failed_step_name} step of this job failed. The "
                  "ground-state results are complete and are in this archive."]
    missing = [e.name for e in entries if not e.completed]
    if missing:
        lines += ["", "These jobs have no completed result, so the archive holds no files for "
                  "them: " + ", ".join(missing) + "."]
    lines += ["", "A measured IR or UV-Vis trace saved with a job is exported only together with "
              "measured peaks or bands: a saved trace without them is not in this archive.",
              "", "Files:", ""]
    described = {
        "METHODS.md": "the methods paragraph and its numbered references",
        "README.txt": "this description",
        "structures.xyz": "every final structure, one after another (multi-XYZ)",
        "comparison.csv": "the set's energies compared and ranked, with the minimum check of "
                          "each structure",
        "spectra.csv": "the predicted IR spectrum of each molecule, one column per molecule, on "
                       "a 2 cm-1 grid, with one scale factor and one line width for each level "
                       "of theory; the file's header names each factor and its source",
        "barriers.csv": "the reaction set's forward, reverse and reaction energies in kJ/mol, "
                        "with the choices saved with the set; the file's header states the "
                        "standard state, the temperature and what the reaction path (IRC) showed",
    }
    suffixes = (("-summary.txt", "the summary: energies, markings and the methods paragraph"),
                ("-result.json", "the full result with its provenance"),
                ("-frequencies.csv", "the harmonic frequencies and IR intensities, scaled by the "
                                     "factor the job's IR tab starts with (the one saved with "
                                     "the job, otherwise the workbench's fitted factor, "
                                     "otherwise a published one); the file's header names the "
                                     "factor and its source"),
                ("-measured-peaks.json", "the measured peaks saved with the job"),
                ("-uv-vis.csv", "the computed UV-Vis spectrum, molar absorption coefficient "
                                "against wavelength from 190 to 800 nm, broadened with the width "
                                "and shift saved with the job; the file's header states both"),
                ("-uv-vis-states.csv", "each computed excited state: energy, wavelength, "
                                       "oscillator strength, the Lambda diagnostic when computed, "
                                       "convergence and orbital pairs"),
                ("-measured-bands.json", "the measured UV-Vis bands saved with the job, with the "
                                         "broadening width and shift"),
                ("-nmr-1H.csv", "the computed 1H shifts per group of equivalent atoms, with the "
                                "conversion the NMR view uses; the file's header states it"),
                ("-nmr-13C.csv", "the computed 13C shifts per group of equivalent atoms, with "
                                 "the conversion the NMR view uses; the file's header states it"),
                ("-nmr-measured.json", "the measured NMR shifts saved with the job"),
                ("-irc.csv", "the reaction path (IRC) from the backward end through the saddle "
                             "point to the forward end, with energies relative to the saddle "
                             "point in kJ/mol"),
                ("-irc.xyz", "the structures along the reaction path, in the order of the CSV"),
                ("-imaginary-mode.xyz", "the imaginary mode of the transition state as an "
                                        "animation for any XYZ viewer"),
                ("-scan.csv", "the relaxed scan's points with their energies relative to the "
                              "lowest converged point"),
                (".py", "the plain PySCF script that runs the same calculation; its header "
                              "names the packages it needs"),
                (".xyz", "the final structure in ångström"))
    for name in sorted(files):
        text = described.get(name)
        if text is None:
            text = next(t for s, t in suffixes if name.endswith(s))
        lines.append(f"{name}: {text}")
    return "\n".join(lines) + "\n"


def set_comparison(entries: Sequence[PaperEntry]) -> list[IsomerGroup]:
    return compare([result_isomer_input(e.job_id, e.name, e.method, e.basis, e.result)
                    for e in entries])


def folder_names(done: Sequence[PaperEntry]) -> list[str]:
    """One folder name per job of a set, in order. Names are compared without regard to case,
    because Windows and macOS treat "Water" and "water" as one folder, and a name that matches a
    top-level file of the set (README.txt and the others) is taken too. A taken name gets the
    job's ID appended."""
    used = {name.lower() for name in SET_FILES}
    folders = []
    for e in done:
        folder = _file_name(e.name)
        if folder.lower() in used:
            folder = f"{folder}-{_file_name(e.job_id)}"
        used.add(folder.lower())
        folders.append(folder)
    return folders


def _chunks(content: str | bytes | Iterable[bytes]) -> Iterable[bytes]:
    if isinstance(content, str):
        content = content.encode("utf-8")
    if isinstance(content, bytes):
        return (content[start:start + _CHUNK] for start in range(0, len(content), _CHUNK))
    return content


def _write(files: Files) -> PaperArchive:
    """Write the files into a ZIP in a spooled temporary file, a megabyte at a time, and stop
    with PaperTooLarge as soon as the ZIP passes MAX_PAPER_BYTES."""
    spool = tempfile.SpooledTemporaryFile(max_size=SPOOL_BYTES)
    try:
        with zipfile.ZipFile(spool, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in sorted(files):
                with archive.open(name, "w") as dest:
                    for chunk in _chunks(files[name]()):
                        dest.write(chunk)
                        if spool.tell() > MAX_PAPER_BYTES:
                            raise PaperTooLarge(TOO_LARGE)
                if spool.tell() > MAX_PAPER_BYTES:
                    raise PaperTooLarge(TOO_LARGE)
        size = spool.tell()
        if size > MAX_PAPER_BYTES:
            raise PaperTooLarge(TOO_LARGE)
        spool.seek(0)
    except BaseException:
        spool.close()
        raise
    return PaperArchive(file=spool, size=size, files=len(files))


def paper_zip(entries: Sequence[PaperEntry], *, set_name: str | None,
              comparison: Sequence[IsomerGroup] | None = None,
              barriers: BarrierTable | None = None,
              set_sentences: str = "") -> PaperArchive:
    """The ZIP for a paper of one job (`set_name` None) or of a job set. `comparison` is the
    set's comparison when the caller has it; otherwise it is computed from the entries.
    `barriers` is a reaction set's barrier table; a table without rows adds nothing.
    `set_sentences` are the methods sentences about the set as a whole, with their citation
    tokens; a reaction set's come from its barrier table.
    NothingToDownload when no job has a completed result."""
    done = [e for e in entries if e.completed]
    if not done:
        raise NothingToDownload("no job has a completed result, so there is nothing to "
                                "download for a paper")
    files: Files = {}
    if set_name is None:
        files.update(_job_files(done[0], _file_name(done[0].name)))
    else:
        for e, folder in zip(done, folder_names(done), strict=True):
            files.update(_job_files(e, f"{folder}/{_file_name(e.name)}"))
        with_structure = [e for e in done if e.result.final_molecule is not None]
        if with_structure:
            files["structures.xyz"] = lambda: "".join(
                _xyz(e.result.final_molecule, _comment(e)) for e in with_structure)
        groups = comparison if comparison is not None else set_comparison(entries)
        files["comparison.csv"] = lambda: comparison_csv(groups)
        if any(e.result.vibrations is not None for e in done):
            files["spectra.csv"] = lambda: spectra_csv(done) or ""
    if barriers is not None and not barriers.rows:
        barriers = None
    if barriers is not None:
        files["barriers.csv"] = lambda: barriers_csv(
            barriers, stub=any(is_stub(e.result) for e in done))
        set_sentences = barrier_sentences(barriers)
    files["METHODS.md"] = lambda: _methods_document(done, set_name, set_sentences)
    names = [*files, "README.txt"]
    files["README.txt"] = lambda: _readme(entries, done, set_name, names)
    return _write(files)


# A script job's download for a paper --------------------------------------------------------

@dataclass(frozen=True)
class ScriptPaperEntry:
    """A finished script job for the download for a paper: its name, its result, the script and
    input files as the job record holds them, the structure file the script read (None for a
    job without a molecule), the job's output folder and the notes of its unvalidated
    capabilities (core/validation_status.py)."""

    job_id: str
    name: str
    result: ScriptResult
    script_name: str
    script_text: str
    inputs: tuple[tuple[str, bytes], ...]
    structure_xyz: bytes | None
    output: Path
    unvalidated: tuple[str, ...] = ()


def docker_line(entry: ScriptPaperEntry, script_file: str) -> str:
    """The command that runs the script again in the engine image that ran the job, from the
    folder of the download."""
    p = entry.result.provenance
    env = {"QCW_SCRIPT_INPUTS": "/work/inputs"} if entry.inputs else {}
    if p.gpu_mode == "synchronous":  # the launch mode the runner set for this GPU
        env["CUDA_LAUNCH_BLOCKING"] = "1"
    return docker_run_line(p.image.digest, f"script/{script_file}", gpu=p.device == "gpu",
                           workbench_version=p.workbench_version, env=env)


def environment_lines(entry: ScriptPaperEntry, script_file: str) -> list[str]:
    """The commands that run the script again in the cluster environment that ran the job,
    from the folder of the download on the cluster."""
    env = entry.result.provenance.environment
    lines = [f"module load {' '.join(env.modules)}"] if env.modules else []
    lines.append(f"source {env.path}/bin/activate" if env.kind == "venv"
                 else f"conda activate {env.path}")
    inputs = "QCW_SCRIPT_INPUTS=inputs " if entry.inputs else ""
    lines.append(f"{inputs}python script/{script_file}")
    return lines


def _script_readme(entry: ScriptPaperEntry, described: dict[str, str], log_note: str | None,
                   script_file: str) -> str:
    r = entry.result
    image = r.provenance.image
    lines = [f"This archive holds the script job {entry.name} for a paper.", "",
             f"{TRUST_LABEL}. The workbench checks no method, basis set or number in a script, "
             "so these are your script's results."]
    lines += [f"Warning: {note}" for note in entry.unvalidated]
    if is_stub(r):
        lines += ["", STAND_IN_LINE]
    if log_note:
        lines += ["", log_note]
    lines += ["", "Methods", "", script_methods_paragraph(r)]
    citations = script_citations(r)
    if citations:
        lines += ["", "References", "", _references(citations)]
    reads = ("reads structure.xyz and the files in inputs/ from this folder"
             if entry.structure_xyz is not None and entry.inputs else
             "reads structure.xyz from this folder" if entry.structure_xyz is not None else
             "reads the files in inputs/" if entry.inputs else "runs in this folder")
    if image is not None:
        lines += ["", "To run the script again in the same engine image, run this line in this "
                  "folder:", "", docker_line(entry, script_file), "",
                  f"{image.digest} is the ID of the engine image that ran the job "
                  f"({image.reference}); docker run finds the image by that ID when it is on this "
                  f"computer. The script {reads}, prints the values it reports and writes its "
                  "files into this folder.", "", "Files:", ""]
    else:
        lines += ["", "To run the script again in the same environment on the cluster, run these "
                  "lines in this folder there:", "", *environment_lines(entry, script_file), "",
                  f"The job ran in {r.provenance.environment.describe()}. The script {reads}, "
                  "prints the values it reports and writes its files into this folder.", "",
                  "Files:", ""]
    lines += [f"{name}: {text}" for name, text in sorted(described.items())]
    return "\n".join(lines) + "\n"


def _unique(name: str, used: set[str]) -> str:
    stored, number = name, 2
    while stored.lower() in used:
        head, dot, tail = name.rpartition(".")
        stored = f"{head}-{number}.{tail}" if dot and "/" not in tail else f"{name}-{number}"
        number += 1
    used.add(stored.lower())
    return stored


def script_paper_zip(entry: ScriptPaperEntry) -> PaperArchive:
    """The ZIP for a paper of one finished script job, in one folder named after the job.
    NothingToDownload when the script failed; OutputFileRefused (storage/output_files.py) when
    an output file the result lists is missing, is reached through a link or no longer matches
    the result's record."""
    r = entry.result
    if r.status != "completed":
        raise NothingToDownload(f"the script of job {entry.job_id} failed, so there is nothing "
                                "to download for a paper")
    stem = _file_name(entry.name)
    files: Files = {}
    described: dict[str, str] = {}
    used: set[str] = {"readme.txt", "result.json", "script.log", "structure.xyz"}

    def add(path: str, text: str, write: Callable[[], str | bytes | Iterable[bytes]]) -> str:
        stored = _unique(path, used)
        files[f"{stem}/{stored}"] = write
        described[stored] = text
        return stored

    script_path = add(f"script/{_file_name(entry.script_name)}", "the script as the job ran it",
                      lambda: entry.script_text)
    for name, data in entry.inputs:
        add(f"inputs/{_file_name(name)}", "an input file of the job, as it was submitted",
            lambda data=data: data)
    if entry.structure_xyz is not None:
        files[f"{stem}/structure.xyz"] = lambda: entry.structure_xyz
        described["structure.xyz"] = "the job's structure in ångström, which the script read"
    for record in r.files:
        path = "/".join(_file_name(part) for part in record.path.split("/"))
        add(f"files/{path}", f"a file the script wrote ({record.path}), {record.bytes} bytes, "
            f"SHA-256 {record.sha256}", lambda record=record: read_listed(entry.output, record))
    log_note = None
    try:
        fd, _ = open_inside(entry.output, [SCRIPT_LOG])
    except OutputFileRefused as exc:  # the log is left out, and README.txt says why
        log_note = f"The script's log, {SCRIPT_LOG}, is not in this archive: it {exc}."
    else:
        os.close(fd)
        files[f"{stem}/{SCRIPT_LOG}"] = lambda: _log_chunks(entry.output)
        described[SCRIPT_LOG] = "everything the script printed"
    files[f"{stem}/result.json"] = lambda: r.model_dump_json(indent=1) + "\n"
    described["result.json"] = ("the script result with its provenance: the script's and inputs' "
                                "SHA-256, the engine image and every installed Python package")
    described["README.txt"] = "this description"
    script_file = script_path.removeprefix("script/")
    files[f"{stem}/README.txt"] = lambda: _script_readme(entry, described, log_note, script_file)
    return _write(files)


def _log_chunks(output: Path) -> Iterable[bytes]:
    fd, _ = open_inside(output, [SCRIPT_LOG])
    try:
        while chunk := os.read(fd, _CHUNK):
            yield chunk
    finally:
        os.close(fd)


def _failed_steps(entries) -> str:
    """"The UV-Vis step of a, the NMR step of b": each job whose property step failed."""
    text = ", ".join(e.failed_step_text for e in entries)
    return text[0].upper() + text[1:]
