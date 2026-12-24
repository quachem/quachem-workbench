"""The band structure and the density of states of a periodic result as CSV text."""

import csv
import io

from .periodic_labels import labels
from .periodic_result import PHASE_LABEL, PeriodicResult
from .spectrum_files import NoSpectrum


def _text(name: str, result: PeriodicResult, about: list[str], header: list[str], rows) -> str:
    out = io.StringIO()
    for line in (f"{name}: {PHASE_LABEL[result.phase]}", *about, *labels(result)[1:]):
        out.write("# " + line.replace("\n", " ") + "\n")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()


def bands_csv(name: str, result: PeriodicResult) -> str:
    """One row per k-point of the path: its distance, its label when it is a special point, and
    each band's energy relative to the valence-band maximum of the k-mesh."""
    if result.bands is None:
        raise NoSpectrum("this result has no band structure; set bands = true in the [periodic] "
                         "table to compute one")
    bands, zero = result.bands, result.band_edges.vbm_ev
    marks: dict[int, list[str]] = {}
    for label, position in zip(bands.labels, bands.label_positions, strict=True):
        nearest = min(range(len(bands.distances)),
                      key=lambda i: abs(bands.distances[i] - position))
        marks.setdefault(nearest, []).append(label)
    rows = [[f"{d:.6f}", "|".join(marks.get(i, [])), *(f"{e - zero:.6f}" for e in energies)]
            for i, (d, energies) in enumerate(zip(bands.distances, bands.energies_ev,
                                                  strict=True))]
    about = ["Energies in eV relative to the valence-band maximum on the k-mesh "
             f"({zero:.6f} eV); distances in 1/Å along the path"]
    count = len(bands.energies_ev[0])
    return _text(name, result, about,
                 ["distance", "label", *(f"band_{n + 1}" for n in range(count))], rows)


def dos_csv(name: str, result: PeriodicResult) -> str:
    """One row per energy: the total density of states and each element's share."""
    if result.dos is None:
        raise NoSpectrum("this result has no density of states")
    dos, zero = result.dos, result.band_edges.vbm_ev
    about = ["States per eV and cell, both spins, Gaussian broadening of "
             f"{dos.broadening_ev:g} eV; energies relative to the valence-band maximum "
             f"({zero:.6f} eV); element shares by Mulliken projection"]
    rows = [[f"{e - zero:.4f}", f"{t:.6f}", *(f"{v:.6f}" for v in shares)]
            for e, t, *shares in zip(dos.energies_ev, dos.total, *dos.per_element.values(),
                                     strict=True)]
    return _text(name, result, about, ["energy_ev", "total", *dos.per_element], rows)
