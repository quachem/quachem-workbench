"""Measured IR spectra and peak lists as the command line reads them for `qcw sets match`, with
the interface's rules (web/app/src/chem/spectrum.ts and jcamp.ts), so a file gives the same
spectrum on both routes.

A spectrum file is JCAMP-DX 4.24 (McDonald and Wilks, Appl. Spectrosc. 1988, 42, 151), the
format of the NIST Chemistry WebBook's IR spectra and of many instruments' exports, with
##XYDATA=(X++(Y..Y)) tables in plain numbers (AFFN) or the compressed ASDF forms (SQZ, DIF and
DUP characters) or ##PEAK TABLE=(XY..XY) lists; or two columns (wavenumber, value) separated by
commas, semicolons, tabs or spaces, whose header lines are skipped.
"""

import math
import re
from dataclasses import dataclass
from typing import Literal

TraceKind = Literal["absorbance", "transmittance"]

_SQZ = {"@": 0, **{c: i + 1 for i, c in enumerate("ABCDEFGHI")},
        **{c: -(i + 1) for i, c in enumerate("abcdefghi")}}
_DIF = {"%": 0, **{c: i + 1 for i, c in enumerate("JKLMNOPQR")},
        **{c: -(i + 1) for i, c in enumerate("jklmnopqr")}}
_DUP = {**{c: i + 1 for i, c in enumerate("STUVWXYZ")}, "s": 9}
_TOKEN = re.compile(r"([@A-Ia-i])(\d*)|([%J-Rj-r])(\d*)|([S-Zs])(\d*)"
                    r"|([+-]?\d+\.?\d*(?:[Ee][+-]?\d+)?)|([+-]?\.\d+)")


@dataclass(frozen=True)
class MeasuredSpectrum:
    title: str
    x: list[float]  # cm-1
    y: list[float]  # the file's own values
    kind: TraceKind


def _digits(value: int, rest: str) -> float:
    return float(f"{'-' if value < 0 else ''}{abs(value)}{rest}")


def tokenize(line: str) -> list[tuple[str, float]]:
    """("abs" | "dif" | "dup", value) for each token of one ASDF or AFFN table line."""
    tokens = []
    for m in _TOKEN.finditer(line):
        if m.group(1) is not None:
            tokens.append(("abs", _digits(_SQZ[m.group(1)], m.group(2))))
        elif m.group(3) is not None:
            tokens.append(("dif", _digits(_DIF[m.group(3)], m.group(4))))
        elif m.group(5) is not None:
            tokens.append(("dup", float(f"{_DUP[m.group(5)]}{m.group(6)}")))
        else:
            tokens.append(("abs", float(m.group(7) or m.group(8))))
    return tokens


def _line_values(tokens: list[tuple[str, float]]) -> list[float]:
    values: list[float] = []
    last: tuple[str, float] | None = None
    for kind, value in tokens:
        if kind == "abs":
            values.append(value)
        elif kind == "dif":
            values.append(values[-1] + value)
        else:
            repeat = last[1] if last is not None and last[0] == "dif" else None
            for _ in range(1, int(value)):
                values.append(values[-1] if repeat is None else values[-1] + repeat)
        if kind != "dup":
            last = (kind, value)
    return values


def _y_kind(declared: str | None) -> TraceKind:
    units = (declared or "").strip().upper()
    if units == "":
        return "absorbance"
    if re.search(r"TRANSMITT|%T", units) or units == "T":
        return "transmittance"
    if re.search(r"ABSORB|ABSORPT|KM/MOL|ARBITRARY|INTENSITY", units) or units == "A":
        return "absorbance"
    raise ValueError(f"the y axis is in {(declared or '').strip()}, which the comparison cannot "
                     "read; it reads transmittance, absorbance and intensity")


def _missing(number: int) -> ValueError:
    return ValueError(f'line {number} has a missing value ("?"), which the comparison cannot read')


def parse_jcamp(text: str) -> MeasuredSpectrum:
    """A JCAMP-DX spectrum. A file whose table does not hold ##NPOINTS values, an ##XYDATA table
    without ##FIRSTX and ##LASTX, a missing value ("?") and a peak-table entry that is not a
    number are refused with the line they are on."""
    labels: dict[str, str] = {}
    table_lines: list[tuple[int, str]] = []  # (line number from 1, text)
    table: str | None = None
    for number, raw in enumerate(re.split(r"\r?\n", text), start=1):
        line = re.sub(r"\$\$.*$", "", raw).strip()
        label = re.match(r"^##([^=]+)=(.*)$", line)
        if label:
            key = re.sub(r"[\s\-/_]", "", label.group(1).upper())
            table = ("xydata" if key == "XYDATA"
                     else "peaks" if key in ("PEAKTABLE", "XYPOINTS") else None)
            labels.setdefault(key, label.group(2).strip())
            continue
        if table is not None and line:
            if "?" in line:
                raise _missing(number)
            table_lines.append((number, line))
    if not table_lines:
        raise ValueError("the file has no ##XYDATA or ##PEAK TABLE data")

    def num(key: str) -> float | None:
        try:
            value = float(labels[key])
        except (KeyError, ValueError):
            return None
        return value if math.isfinite(value) else None

    x_factor, y_factor = num("XFACTOR") or 1.0, num("YFACTOR") or 1.0
    x: list[float] = []
    y: list[float] = []
    form = re.sub(r"\s", "", labels.get("XYDATA", "")).upper()
    if form.startswith("(X++(Y..Y))"):
        first_x, last_x, points = num("FIRSTX"), num("LASTX"), num("NPOINTS")
        if first_x is None or last_x is None:
            raise ValueError("the file has no ##FIRSTX or ##LASTX, so the wavenumbers of its "
                             "table cannot be worked out")
        raw_values: list[float] = []
        previous_last: float | None = None
        for _, line in table_lines:
            tokens = tokenize(line)
            values = _line_values(tokens[1:])
            # A DIF line repeats the previous line's last value as its first, as a check.
            if (previous_last is not None and len(tokens) > 1 and tokens[1][0] == "abs"
                    and values and values[0] == previous_last and len(table_lines) > 1
                    and re.search(r"[%J-Rj-r]", line)):
                values.pop(0)
            raw_values.extend(values)
            previous_last = values[-1] if values else previous_last
        if points is not None and int(points) != len(raw_values):
            raise ValueError(f"the file declares {int(points)} points (##NPOINTS) but its table "
                             f"holds {len(raw_values)} values")
        n = len(raw_values)
        step = (last_x - first_x) / (n - 1) if n > 1 else 0.0
        x = [first_x + i * step for i in range(n)]
        y = [v * y_factor for v in raw_values]
    else:
        for number, line in table_lines:
            values = []
            for token in (t for t in re.split(r"[\s,;]+", line) if t):
                try:
                    values.append(float(token))
                except ValueError:
                    raise ValueError(f'line {number}: "{token}" is not a number') from None
            if len(values) % 2:
                raise ValueError(f"line {number} has a wavenumber without a value")
            for i in range(0, len(values), 2):
                x.append(values[i] * x_factor)
                y.append(values[i + 1] * y_factor)
    x_units = labels.get("XUNITS", "1/CM").upper()
    if not re.search(r"1/CM|CM-1|WAVENUMBER", x_units):
        raise ValueError(f"the x axis is in {labels.get('XUNITS')}, and the comparison needs "
                         "wavenumbers in 1/cm")
    return MeasuredSpectrum(title=labels.get("TITLE", ""), x=x, y=y,
                            kind=_y_kind(labels.get("YUNITS")))


def read_columns(text: str) -> tuple[list[float], list[float]]:
    """The rows of two numbers (wavenumber, value) of a two-column file, sorted by wavenumber;
    other lines are skipped as headers."""
    rows = []
    for raw in re.split(r"\r?\n", text):
        parts = re.split(r"[\s,;]+", raw.strip())
        if len(parts) < 2 or not parts[0] or not parts[1]:
            continue
        try:
            a, b = float(parts[0]), float(parts[1])
        except ValueError:
            continue
        if math.isfinite(a) and math.isfinite(b):
            rows.append((a, b))
    if len(rows) < 2:
        raise ValueError("the file has fewer than two rows of two numbers (wavenumber, value)")
    rows.sort()
    return [r[0] for r in rows], [r[1] for r in rows]


def read_spectrum(name: str, text: str, kind: TraceKind) -> MeasuredSpectrum:
    """A measured spectrum file: JCAMP-DX, which states its own kind, when its name ends in .jdx,
    .dx or .jcamp or its text starts with ##; otherwise two columns of the given kind."""
    if re.search(r"\.(jdx|dx|jcamp)$", name, re.IGNORECASE) or text.lstrip().startswith("##"):
        return parse_jcamp(text)
    x, y = read_columns(text)
    return MeasuredSpectrum(title="", x=x, y=y, kind=kind)


PeakIntensity = Literal["vs", "s", "m", "w", "vw", "br"]
_PEAK = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*(?:cm-1|cm⁻¹)?\s*[,;\t]?\s*(.*)$", re.IGNORECASE)
_INTENSITY = re.compile(r"^(vs|vw|br|s|m|w)(?=$|[\s,;])[\s,;]*(.*)$", re.IGNORECASE)


@dataclass(frozen=True)
class MeasuredPeak:
    wavenumber: float  # cm-1
    label: str
    intensity: PeakIntensity | None


def read_peak_entries(text: str, *, split_commas: bool = False) -> list[MeasuredPeak]:
    """Measured peaks, one per line: a wavenumber in cm-1, then an optional intensity letter (vs,
    s, m, w, vw, or br for broad), then an optional label, as the job page reads them
    (web/app/src/chem/spectrum.ts, parsePeakList; tests/fixtures/measured-peaks.json). Blank lines
    and lines starting with # are skipped. With ``split_commas``, a comma followed by a number
    also starts a new peak, so "1715, 2970" gives two. A line without a wavenumber is refused with
    its number."""
    pattern = r"\r?\n|,(?=\s*\d)" if split_commas else r"\r?\n"
    peaks = []
    for index, raw in enumerate(re.split(pattern, text)):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _PEAK.match(line)
        value = float(match.group(1)) if match else math.nan
        if not 0 < value < 10000:
            raise ValueError(f'item {index + 1}: "{line}" does not start with a wavenumber in '
                             "cm-1")
        rest = match.group(2).strip()
        letter = _INTENSITY.match(rest)
        intensity = letter.group(1).lower() if letter else None
        peaks.append(MeasuredPeak(wavenumber=value,
                                  label=(letter.group(2) if letter else rest).strip(),
                                  intensity=intensity))  # type: ignore[arg-type]
    return peaks


def read_peaks(text: str) -> list[float]:
    """Measured peak wavenumbers, one per line or separated by commas, read as
    ``read_peak_entries`` reads them."""
    return [p.wavenumber for p in read_peak_entries(text, split_commas=True)]


@dataclass(frozen=True)
class MeasuredBand:
    wavelength_nm: float
    epsilon: float | None  # L mol-1 cm-1
    label: str


_NUMBER = r"([0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)"
_BAND = re.compile(r"^" + _NUMBER + r"\s*(?:nm)?(?=$|[\s,;])[\s,;]*(.*)$", re.IGNORECASE)
_LOG_EPSILON = re.compile(r"^log\s*(?:ε|e|eps|epsilon)\s*[=:]?\s*" + _NUMBER
                          + r"(?=$|[\s,;])[\s,;]*(.*)$", re.IGNORECASE)
_EPSILON = re.compile(r"^(?:(?:ε|eps|epsilon)\s*[=:]?\s*)?" + _NUMBER
                      + r"(?=$|[\s,;])[\s,;]*(.*)$", re.IGNORECASE)
MAX_BAND_NM = 5000.0


def read_band_entries(text: str) -> list[MeasuredBand]:
    """Measured UV-Vis bands, one per line: a wavelength in nm, then an optional molar absorption
    coefficient ε in L mol-1 cm-1 (or log ε, which is converted to ε), then an optional label, as
    the job page reads them (web/app/src/chem/uvvis.ts, parseBandList). "254 nm",
    "254, 12000, benzenoid" and "254 log ε 4.08" are read. Blank lines and lines starting with #
    are skipped. A line without a wavelength is refused with its number."""
    bands = []
    for index, raw in enumerate(re.split(r"\r?\n", text)):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _BAND.match(line)
        value = float(match.group(1)) if match else math.nan
        if not 0 < value <= MAX_BAND_NM:
            raise ValueError(f'line {index + 1}: "{line}" does not start with a wavelength in nm')
        rest = match.group(2).strip()
        epsilon = None
        if (log := _LOG_EPSILON.match(rest)) is not None:
            try:
                epsilon = 10 ** float(log.group(1))
            except OverflowError:
                epsilon = math.inf
            rest = log.group(2).strip()
        elif (eps := _EPSILON.match(rest)) is not None:
            epsilon, rest = float(eps.group(1)), eps.group(2).strip()
        if epsilon is not None and not math.isfinite(epsilon):
            raise ValueError(f'line {index + 1}: "{line}" has a molar absorption coefficient '
                             "too large to use")
        bands.append(MeasuredBand(wavelength_nm=value, epsilon=epsilon, label=rest))
    return bands
