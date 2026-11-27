import re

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


def _template(result: Result) -> str:
    prov = result.provenance
    s = {k: v.value for k, v in prov.settings.items()}
    v = prov.engine_versions
    spec = METHODS[s["method"]]
    engine = f"PySCF {v['pyscf']} {{cite:pyscf}}"
    if prov.device == "gpu":
        engine += (f" and GPU4PySCF {v['gpu4pyscf-cuda12x']} "
                   "{cite:gpu4pyscf-2024a} {cite:gpu4pyscf-2024b}")
    parts = [
        f"All calculations are gas-phase calculations performed with {engine}, run through "
        f"qchem-workbench {prov.workbench_version}.",
    ]
    method = spec.methods_template.replace(
        "{basis}", BASIS_DISPLAY.get(s["basis"], s["basis"])
    )
    if s["density_fitting"] and spec.kind != "composite-3c":
        method += ", with density fitting"
    parts.append(method + ".")
    if prov.ecp and not spec.template_states_ecp:
        parts.extend(_ecp_sentences(prov.ecp))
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
        if result.thermochemistry is not None:
            parts.append(
                f"Thermochemical corrections at {s['temperature_k']:.10g} K and "
                f"{s['pressure_pa']:.10g} Pa use the rigid-rotor harmonic-oscillator "
                "approximation, with the rotational symmetry number of the point group found "
                f"within {s['symmetry_tolerance_bohr']:.10g} bohr."
            )
        elif result.thermochemistry_warning is not None:
            parts.append("Thermochemical corrections were not computed, because the rotational "
                         "symmetry number could not be determined.")
        elif result.vibrations is not None and not result.vibrations.is_minimum:
            parts.append("Thermochemical corrections were not computed, because the structure "
                         "is not a minimum.")
    if prov.device == "gpu" and prov.gpu is not None:
        mode = " with synchronous kernel launches" if prov.gpu_mode == "synchronous" else ""
        parts.append(f"Calculations ran on an {prov.gpu.name} GPU{mode}.")
    elif prov.device == "gpu":
        parts.append("Calculations ran on a GPU.")
    elif prov.device == "cpu":
        parts.append("Calculations ran on the CPU.")
    if prov.actor:
        route = "the command line" if prov.route == "cli" else "the interface"
        parts.append(f'The calculations were submitted through {route} by "{prov.actor}", the '
                     "actor label recorded with the job.")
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
