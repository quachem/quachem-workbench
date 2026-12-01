import re
from collections.abc import Sequence

from .basis import display_name, pyscf_key
from .calculation import Task
from .citations import CITATIONS, ECP_CITATIONS, Citation
from .elements import ATOMIC_NUMBER
from .methods import BASIS_DISPLAY, METHODS
from .result import Result, is_stub

_TOKEN = re.compile(r"\{cite:([a-z0-9-]+)\}")
_RUN = re.compile(r"\{cite:[a-z0-9-]+\}(?:\s+\{cite:[a-z0-9-]+\})*")


def _sci(x: float) -> str:
    mantissa, exponent = f"{x:.6e}".split("e")
    if "." in mantissa:
        mantissa = mantissa.rstrip("0").rstrip(".")
    return f"{mantissa}e{exponent}"


def _join(items: list[str]) -> str:
    if len(items) <= 2:
        return " and ".join(items)
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _ecp_sentences(ecp: dict[str, str]) -> list[str]:
    """One sentence per effective core potential name, naming the elements it replaced the core
    electrons of; def2 potentials carry the citations that basis-set-exchange gives for them."""
    sentences = []
    for name in dict.fromkeys(ecp.values()):
        elements = sorted((e for e, n in ecp.items() if n == name), key=ATOMIC_NUMBER.get)
        family = next((f for f in ECP_CITATIONS if pyscf_key(name).startswith(f)), None)
        groups: dict[str, list[str]] = {}
        for element in elements:
            key = ECP_CITATIONS[family].get(element) if family else None
            groups.setdefault(key or "", []).append(element)
        phrases = [f"{_join(group)} {{cite:{key}}}" if key else _join(group)
                   for key, group in groups.items()]
        label = family or display_name(name)
        sentences.append(f"The {label} effective core potentials replaced the core electrons of "
                         + " and of ".join(phrases) + ".")
    return sentences


def _engine(result: Result, patched: bool | None = None, whose: str = "the job's") -> str:
    """The programs and their versions. When the engine image patched any of them (its record
    is in Provenance.engine_patches; docs/decisions.md, "The engine image patches PySCF's
    per-root Krylov fallback"), one clause says so and points to the provenance. `patched`
    overrides the result's own record, for a job set's paragraph."""
    prov = result.provenance
    v = prov.engine_versions
    engine = f"PySCF {v['pyscf']} {{cite:pyscf}}"
    if prov.device == "gpu":
        engine += (f" and GPU4PySCF {v['gpu4pyscf-cuda12x']} "
                   "{cite:gpu4pyscf-2024a} {cite:gpu4pyscf-2024b}")
    if patched if patched is not None else bool(prov.engine_patches):
        engine += f", with the workbench's patches listed in {whose} provenance"
    return engine


def _thermo_sentence(result: Result, subject: str = "") -> str:
    s = {k: v.value for k, v in result.provenance.settings.items()}
    return (f"Thermochemical corrections{subject} at {s['temperature_k']:.10g} K and "
            f"{s['pressure_pa']:.10g} Pa use the rigid-rotor harmonic-oscillator "
            "approximation, with the rotational symmetry number of the point group found "
            f"within {s['symmetry_tolerance_bohr']:.10g} bohr.")


def _level_sentences(result: Result, ecp: dict[str, str] | None) -> list[str]:
    """The sentences that describe the level of theory and its settings: the method, the
    effective core potentials in `ecp`, the SCF, the optimisation and the frequencies."""
    prov = result.provenance
    s = {k: v.value for k, v in prov.settings.items()}
    v = prov.engine_versions
    spec = METHODS[s["method"]]
    parts = []
    method = spec.methods_template.replace(
        "{basis}", BASIS_DISPLAY.get(s["basis"], s["basis"])
    )
    if s["density_fitting"] and spec.kind != "composite-3c":
        method += ", with density fitting"
    parts.append(method + ".")
    if ecp and not spec.template_states_ecp:
        parts.extend(_ecp_sentences(ecp))
    scf = f"Self-consistent field energies were converged to {_sci(s['scf_conv_tol'])} hartree"
    parts.append(scf + (f" on integration grid level {s['grid_level']}." if spec.kind != "hf"
                        else "."))
    if prov.task in (Task.OPT, Task.OPT_FREQ):
        conv = s["opt_convergence"]
        parts.append(
            f"Geometries were optimised with geomeTRIC {v['geometric']} {{cite:geometric}} "
            f"until the energy change fell below {_sci(conv['convergence_energy'])} hartree, "
            f"the RMS and maximum gradients below {_sci(conv['convergence_grms'])} and "
            f"{_sci(conv['convergence_gmax'])} hartree/bohr, and the RMS and maximum "
            f"displacements below {_sci(conv['convergence_drms'])} and "
            f"{_sci(conv['convergence_dmax'])} Å."
        )
    if prov.task in (Task.FREQ, Task.OPT_FREQ):
        parts.append(
            "Harmonic vibrational frequencies and IR intensities were computed from analytic "
            "Hessians. Frequencies are unscaled."
        )
    return parts


def _device_sentence(result: Result) -> str | None:
    prov = result.provenance
    if prov.device == "gpu" and prov.gpu is not None:
        mode = " with synchronous kernel launches" if prov.gpu_mode == "synchronous" else ""
        return f"Calculations ran on an {prov.gpu.name} GPU{mode}."
    if prov.device == "gpu":
        return "Calculations ran on a GPU."
    if prov.device == "cpu":
        return "Calculations ran on the CPU."
    return None


def _actor_sentence(result: Result) -> str | None:
    prov = result.provenance
    if not prov.actor:
        return None
    route = "the command line" if prov.route == "cli" else "the interface"
    return (f'The calculations were submitted through {route} by "{prov.actor}", the actor '
            "label recorded with the job.")


def _template(result: Result) -> str:
    prov = result.provenance
    parts = [
        f"All calculations are gas-phase calculations performed with {_engine(result)}, run "
        f"through qchem-workbench {prov.workbench_version}.",
        *_level_sentences(result, prov.ecp),
    ]
    if prov.task in (Task.FREQ, Task.OPT_FREQ):
        if result.thermochemistry is not None:
            parts.append(_thermo_sentence(result))
        elif result.thermochemistry_warning is not None:
            parts.append("Thermochemical corrections were not computed, because the rotational "
                         "symmetry number could not be determined.")
        elif result.vibrations is not None and not result.vibrations.is_minimum:
            parts.append("Thermochemical corrections were not computed, because the structure "
                         "is not a minimum.")
    parts.extend(x for x in (_device_sentence(result), _actor_sentence(result)) if x)
    return " ".join(parts)


def _group(match: re.Match) -> str:
    keys = _TOKEN.findall(match.group(0))
    return "(" + "; ".join(CITATIONS[k].short for k in keys) + ")"


def methods_paragraph(result: Result) -> str:
    """The methods paragraph of ``result``, built from its provenance and from whether it has
    thermochemistry, so it never states corrections that were not computed. A stub-engine
    result gets a notice instead, because no calculation was run."""
    if is_stub(result):
        return ("These are stand-in values from the workbench's stub engine. No calculation "
                "was run, so they must not be reported as results.")
    text = _template(result)
    return _RUN.sub(_group, text)


def citations_for(result: Result) -> list[Citation]:
    if is_stub(result):
        return []
    seen: list[str] = []
    for key in _TOKEN.findall(_template(result)):
        if key not in seen:
            seen.append(key)
    return [CITATIONS[k] for k in seen]


# A job set's methods text: one paragraph per level of theory, each naming its molecules.

_COUNT_WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                "ten", "eleven", "twelve")


def _names(names: Sequence[str]) -> str:
    """The names as a list in prose: "a", "a and b", "a, b and c"."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _subject(names: Sequence[str]) -> str:
    if len(names) == 1:
        return f"the molecule {names[0]}"
    count = _COUNT_WORDS[len(names)] if len(names) < len(_COUNT_WORDS) else str(len(names))
    return f"the {count} molecules {_names(names)}"


def _level_key(result: Result) -> tuple:
    """What two results share when one paragraph can describe both."""
    prov = result.provenance
    settings = tuple(sorted((k, repr(v.value)) for k, v in prov.settings.items()))
    return (is_stub(result), settings, prov.task, prov.device,
            prov.gpu.name if prov.gpu else None, prov.gpu_mode,
            tuple(sorted(prov.engine_versions.items())), prov.workbench_version)


def _levels(results: Sequence[tuple[str, Result]]) -> list[list[tuple[str, Result]]]:
    groups: dict[tuple, list[tuple[str, Result]]] = {}
    for name, result in results:
        if result.status == "completed" or result.keeps_ground_state:
            groups.setdefault(_level_key(result), []).append((name, result))
    return list(groups.values())


def _set_template(group: Sequence[tuple[str, Result]]) -> str:
    names = [n for n, _ in group]
    first = group[0][1]
    prov = first.provenance
    if is_stub(first):
        return (f"The values for {_subject(names)} are stand-in values from the workbench's stub "
                "engine. No calculation was run, so they must not be reported as results.")
    ecp: dict[str, str] = {}
    for _, r in group:
        ecp.update(r.provenance.ecp or {})
    engine = _engine(first, any(r.provenance.engine_patches for _, r in group), "each job's")
    parts = [f"Calculations on {_subject(names)} used {engine}, run through "
             f"qchem-workbench {prov.workbench_version}; all are gas-phase calculations.",
             *_level_sentences(first, ecp)]
    if prov.task in (Task.FREQ, Task.OPT_FREQ):
        with_thermo = [n for n, r in group if r.thermochemistry is not None]
        no_symmetry = [n for n, r in group
                       if r.thermochemistry is None and r.thermochemistry_warning is not None]
        not_minimum = [n for n, r in group if r.thermochemistry is None
                       and r.thermochemistry_warning is None and r.vibrations is not None
                       and not r.vibrations.is_minimum]
        if with_thermo:
            whole = len(with_thermo) == len(group)
            parts.append(_thermo_sentence(first, "" if whole else f" for {_names(with_thermo)}"))
        if not_minimum:
            reason = ("its structure is not a minimum." if len(not_minimum) == 1
                      else "their structures are not minima.")
            parts.append("Thermochemical corrections were not computed for "
                         f"{_names(not_minimum)}, because {reason}")
        if no_symmetry:
            parts.append("Thermochemical corrections were not computed for "
                         f"{_names(no_symmetry)}, because the rotational symmetry number could "
                         "not be determined.")
    device = _device_sentence(first)
    if device:
        parts.append(device)
    actors = {(r.provenance.route, r.provenance.actor) for _, r in group}
    if len(actors) == 1 and (actor := _actor_sentence(first)):
        parts.append(actor)
    return " ".join(parts)


def set_methods_paragraph(results: Sequence[tuple[str, Result]]) -> str:
    """The methods text of a job set from each job's name and result: one paragraph naming every
    molecule when every completed result used the same method, basis and settings
    ("Calculations on the three molecules acetaldehyde, vinyl alcohol and oxirane used ..."),
    and otherwise one paragraph per level of theory, each naming its molecules, separated by a
    blank line. Results that did not complete are left out, except a failed result that kept the
    finished ground-state task (Result.keeps_ground_state)."""
    return "\n\n".join(_RUN.sub(_group, _set_template(g)) for g in _levels(results))


def set_citations(results: Sequence[tuple[str, Result]]) -> list[Citation]:
    """The references that set_methods_paragraph cites, in the order it first cites them."""
    seen: list[str] = []
    for group in _levels(results):
        for key in _TOKEN.findall(_set_template(group)):
            if key not in seen:
                seen.append(key)
    return [CITATIONS[k] for k in seen]
