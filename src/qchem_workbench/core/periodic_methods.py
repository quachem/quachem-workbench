"""The methods paragraph and citations of a periodic result, built from its provenance."""

from collections.abc import Sequence

from .citations import CITATIONS, Citation
from .elastic_sets import ElasticConstants
from .eos_sets import EOS_DEFAULTS, EquationOfState, percent_text
from .gth import BASIS_DISPLAY
from .magnetic_sets import MagneticOrders
from .methods_text import _RUN, _TOKEN, _engine, _group, _sci, citations_in, with_citations
from .periodic import PERIODIC_METHODS, PeriodicTask
from .periodic_result import Magnetism, PeriodicResult

_FUNCTIONAL = {"pbe": "the PBE functional {cite:pbe}", "pbesol": "the PBEsol functional "
               "{cite:pbesol}", "hse06": "the HSE06 screened hybrid functional {cite:hse03} "
               "{cite:hse-erratum} {cite:krukau}", "pbe0": "the PBE0 hybrid functional "
               "{cite:pbe0}"}
_BASIS_CITE = {"molopt": "{cite:molopt}", "cc": "{cite:gth-cc}"}
_FITTING = {"FFTDF": "with plane-wave density fitting (FFTDF)",
            "multigrid": "with the multigrid integrator", "GDF": "with Gaussian density fitting"}


def _mesh(kmesh) -> str:
    return " × ".join(str(n) for n in kmesh)


def _basis(name: str) -> str:
    cite = next((c for part, c in _BASIS_CITE.items() if part in name.split("-")), "")
    return f"the {BASIS_DISPLAY[name]} basis set" + (f" {cite}" if cite else "")


def _starting_moments(moments: Sequence[float], elements: Sequence[str]) -> str:
    """The starting moments in words: by element when every atom of an element has the same."""
    by_element: dict[str, set[float]] = {}
    for element, moment in zip(elements, moments, strict=True):
        by_element.setdefault(element, set()).add(moment)
    if all(len(values) == 1 for values in by_element.values()):
        each = [f"{next(iter(v)):g} Bohr magnetons on each {e} atom"
                for e, v in by_element.items() if any(v)]
        return " and ".join(each)
    values = ", ".join(f"{m:g}" for m in moments[:24])
    more = " and so on" if len(moments) > 24 else ""
    return f"{values}{more} Bohr magnetons on the atoms in their order in the cell"


def _spin_text(result: PeriodicResult) -> str | None:
    found = result.magnetism
    if found is None:
        return None
    if not any(found.starting_moments):
        return ("The calculation used spin-unrestricted Kohn-Sham equations with both spins kept "
                "equal, so the crystal has no moments.")
    start = _starting_moments(found.starting_moments, result.final_structure.elements)
    return f"{_COLLINEAR} The SCF started from moments of {start}. {_total_text(found)}"


_COLLINEAR = "The calculation used spin-unrestricted Kohn-Sham equations with collinear moments."


def _total_text(found: Magnetism) -> str:
    total = ("The total moment kept the sum of the starting moments"
             if found.total_moment_rule == "fixed" else
             "Both spins shared one Fermi level, so the total moment was free")
    return f"{total}. Atom moments are Mulliken spin populations."


def _template(result: PeriodicResult, spin_text: str | None = None) -> str:
    """spin_text: what to say about the spins in place of the result's own starting moments."""
    p = result.provenance
    method = PERIODIC_METHODS[p.settings["method"].value]

    def value(key: str):
        return p.settings[key].value

    what = "slab, with vacuum along c," if result.phase == "periodic-slab" else "solid"
    parts = [f"The periodic {what} was computed with {_engine(result)}, run through Quachem "
             f"Workbench {p.workbench_version}."]
    d3 = (" with the D3 dispersion correction {cite:d3} with Becke-Johnson damping {cite:bj}"
          if method.dispersion else "")
    fitting = f", {_FITTING[p.density_fitting]}" if p.density_fitting else ""
    if p.density_fitting == "multigrid" and p.device == "cpu":
        fitting += (" for the SCF, in which the functions of every atom use the whole mesh, and "
                    "plane-wave density fitting (FFTDF) for the forces and the stress")
    # A GPU job uses the cutoff of the forces for everything (runner/periodic/scf.py).
    cutoff = value("force_cutoff_hartree" if p.device == "gpu"
                   else "pw_cutoff_hartree")
    potentials = "GTH pseudopotentials made for PBE {cite:gth96} {cite:hgh98} {cite:krack}"
    parts.append(f"The calculation used {_FUNCTIONAL[method.xc]}{d3}, {potentials} and "
                 f"{_basis(p.basis)}, on a Γ-centred {_mesh(p.kmesh)} Monkhorst-Pack k-point "
                 f"mesh {{cite:monkhorst-pack}}{fitting}. The plane-wave cutoff of the density "
                 f"was {cutoff:g} hartree.")
    scf = f"The SCF converged to {_sci(value('scf_conv_tol'))} hartree per cell"
    if p.smearing is not None:
        scf += (f" with Fermi-Dirac smearing of {value('smearing_width_ev'):.3g} eV; the energy "
                "is the free energy E − TS")
    parts.append(scf + ".")
    if (spin := spin_text or _spin_text(result)) is not None:
        parts.append(spin)
    if p.task is not PeriodicTask.SINGLE_POINT:
        cell = p.task is PeriodicTask.RELAX_CELL
        text = ("The atoms and the cell were relaxed at zero pressure" if cell
                else "The atoms were relaxed in the fixed cell")
        text += f" with the BFGS optimiser of ASE {p.ase_version} {{cite:ase}}"
        if cell:
            text += " and its Fréchet cell filter"
        text += (" until the largest force was below "
                 f"{value('force_threshold_ev_per_angstrom'):g} eV/Å")
        if cell:
            text += (f" and the largest stress component below {value('stress_threshold_gpa'):g}"
                     " GPa")
        if value("keep_symmetry"):
            text += ", keeping the space group"
        fixed = len(result.final_structure.fixed_atoms) if result.final_structure else 0
        if fixed:
            text += f", with {fixed} atom{'' if fixed == 1 else 's'} fixed"
        parts.append(text + ".")
    if result.space_group_final is not None:
        parts.append(f"Space groups were found with spglib {p.spglib_version} {{cite:spglib}}.")
    if result.bands is not None:
        parts.append("The band structure follows the standard path of the lattice "
                     "{cite:setyawan-curtarolo}.")
    step = result.band_gap_step
    if step is not None:
        hybrid = PERIODIC_METHODS[step.method]
        parts.append(f"The band gap was computed at the same structure with "
                     f"{_FUNCTIONAL[hybrid.xc]} on a {_mesh(step.settings['kmesh'].value)} mesh, "
                     f"with the PBE pseudopotentials and {_FITTING[step.density_fitting][5:]} "
                     "{cite:sun2017}.")
    return " ".join(parts)


def periodic_methods_paragraph(result: PeriodicResult) -> str:
    """The programs and versions, the functional, the dispersion correction, the
    pseudopotentials, the basis set, the k-mesh, the thresholds and the steps of a periodic
    result."""
    return _RUN.sub(_group, _template(result))


def periodic_citations(result: PeriodicResult) -> list[Citation]:
    return [CITATIONS[k] for k in dict.fromkeys(_TOKEN.findall(_template(result)))]


def _eos_template(result: PeriodicResult, eos: EquationOfState,
                  fractions: Sequence[float]) -> str:
    low, high = min(fractions), max(fractions)
    default = (len(fractions) == EOS_DEFAULTS["points"].value
               and round((high - 1) * 100, 6) == EOS_DEFAULTS["range_percent"].value)
    text = (f"{_template(result)} The energy was computed at {len(eos.points)} volumes between "
            f"{percent_text(low)} and {percent_text(high)} of the starting crystal's"
            + (" {cite:acwf}" if default else "") + ", with the cell scaled evenly in every "
            "direction and the same k-point mesh at every volume.")
    if eos.fit is not None:
        text += (" A third-order Birch-Murnaghan equation of state {cite:birch} was fitted to "
                 "the energies.")
    return text


def eos_methods(result: PeriodicResult, eos: EquationOfState,
                fractions: Sequence[float]) -> tuple[str, list[Citation]]:
    """The methods paragraph and the citations of an equation of state, from one of its results;
    `fractions` are the volumes the set was submitted with."""
    text = _eos_template(result, eos, fractions)
    return with_citations(text), citations_in(text)


def _elastic_template(result: PeriodicResult, found: ElasticConstants,
                      strains: Sequence[float]) -> str:
    sizes = [f"{e * 100:.4g}%" for e in sorted(set(strains))]
    text = (f"{_template(result)} The cell was strained by {', '.join(sizes[:-1])} and "
            f"{sizes[-1]} in {len(found.components)} of the 6 strain components, which the "
            f"{found.crystal_system} symmetry makes enough {{cite:dejong2015}}, with the same "
            "k-point mesh in every cell.")
    if found.fit is not None:
        text += (" The elastic constants were fitted to the stresses by least squares "
                 "{cite:lepage-saxe}. Mechanical stability was tested by the eigenvalues of the "
                 "elastic matrix {cite:mouhat-coudert}.")
        if found.fit.moduli is not None:
            text += " The moduli of a polycrystal are Hill's averages {cite:hill}."
    return text


def elastic_methods(result: PeriodicResult, found: ElasticConstants,
                    strains: Sequence[float]) -> tuple[str, list[Citation]]:
    """The methods paragraph and the citations of a set of elastic constants, from one of its
    results; `strains` are the strains the set was submitted with."""
    text = _elastic_template(result, found, strains)
    return with_citations(text), citations_in(text)


def magnetic_methods(result: PeriodicResult,
                     found: MagneticOrders) -> tuple[str, list[Citation]]:
    """The methods paragraph and the citations of a comparison of magnetic orders, from one of its
    results."""
    starts = "; ".join(
        f"{row.order}, " + (
            f"from moments of {_starting_moments(row.starting_moments, found.elements)}"
            if any(row.starting_moments) else "with both spins kept equal")
        for row in found.rows)
    spin = f"{_COLLINEAR} {_total_text(result.magnetism)}"
    text = (f"{_template(result, spin)} The energies of {len(found.rows)} magnetic orders were "
            "computed in the same starting cell with the same settings and compared per formula "
            f"unit: {starts}.")
    if any(row.changed for row in found.rows):
        text += " " + " ".join(
            f"The calculation that started as {row.order} converged to {row.ended_as}."
            for row in found.rows if row.changed)
    return with_citations(text), citations_in(text)
