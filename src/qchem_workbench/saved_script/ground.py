"""The ground state of a saved script: the job's SCF object, its optimisation and its energy.

Each function writes what the runner does: runner/engine.py (build_scf, scf_properties) and
runner/optimise.py."""

import math
from collections.abc import Iterable

from ..core.basis import _shipped, basis_elements, display_name, is_pople, pyscf_key
from ..core.methods import METHODS, method_display
from ..core.molecule import Molecule
from ..core.result import Result
from ..core.setting import ResolvedSetting
from .agreement import ground_tolerances
from .writer import Script, ScriptRefused, comment, explained, literal, setting

# Basis sets whose own file in PySCF 2.15.1 (pyscf/gto/basis/*.dat) holds the effective core
# potentials, read on 2026-12-23, so that ecp={element: basis name} loads what the runner
# assigns (runner/ecp.py, ecp_value). The runner reads other sets from basis-set-exchange.
_ECP_BY_NAME = frozenset({
    *(f"{ma}def2{size}" for ma in ("", "ma") for size in ("svp", "tzvp", "tzvpp", "qzvp",
                                                          "qzvpp")),
    "madef2svpp", "def2svpd", "def2tzvpd", "def2tzvppd", "def2qzvpd", "def2qzvppd", "lanl2dz",
    "lanl08", "ccpvdzpp", "ccpvtzpp", "ccpvqzpp", "ccpv5zpp", "sbkjc", "crenbl"})

TO_NUMPY = '''
def to_numpy(x):
    """A NumPy array from a NumPy or a CuPy (GPU) array."""
    return np.asarray(x.get() if hasattr(x, "get") else x)
'''

RUN_SCF = '''
def run_scf(mf):
    """The converged SCF energy in hartree."""
    energy = float(mf.kernel())
    if not mf.converged:
        raise SystemExit(f"The SCF did not converge in {mf.max_cycle} cycles.")
    return energy
'''

ATOMS_OF = '''
def atoms_of(mol):
    """The elements and coordinates (angstrom) of a PySCF molecule."""
    coordinates = mol.atom_coords(unit="Angstrom").tolist()
    return [(mol.atom_symbol(i), tuple(xyz)) for i, xyz in enumerate(coordinates)]
'''


def basis_ecp(basis: str, elements: Iterable[str]) -> dict[str, str]:
    """Element -> the name of the potential that the runner assigns it for a plain basis set.
    ScriptRefused when PySCF cannot load the potential by the basis set's name."""
    entry = _shipped()["ecp"].get(pyscf_key(basis))
    needed = sorted(set(elements) & set(entry["needed"].split())) if entry else []
    if needed and pyscf_key(basis) not in _ECP_BY_NAME:
        raise ScriptRefused(
            f"the workbench reads the effective core potential of {', '.join(needed)} in "
            f"{display_name(basis)} from basis-set-exchange itself, and plain PySCF does not "
            "load it by the basis set's name")
    return {symbol: basis for symbol in needed}


# runner/ecp.py, composite_basis: the basis that PySCF's dft3c sets for each 3c method.
COMPOSITE_BASIS = {"r2scan-3c": "def2mtzvpp", "wb97x-3c": "Grimme vDZP"}


def molecule_lines(script: Script, molecule: Molecule, basis: ResolvedSetting | None,
                   ecp: dict[str, str], composite: str | None = None) -> list[str]:
    """The gto.M call of runner/engine.py: _mole's, or _composite_mole's when ``composite``
    names a 3c method."""
    lines = ["    mol = gto.M(", '        atom=atoms, unit="Angstrom",',
             f"        charge={molecule.charge},",
             f"        spin={molecule.multiplicity - 1},  # unpaired electrons"]
    if composite is not None:
        lines += explained(f"basis={literal(COMPOSITE_BASIS[composite])},",
                           "the 3c method's own basis set, in PySCF's spelling", 8)
    if basis is not None:
        key = pyscf_key(basis.value)
        if key not in _shipped()["pyscf"] and not is_pople(key):
            script.need("basis-set-exchange")  # PySCF reads the set from it
        lines += setting(f"basis={literal(display_name(basis.value))},", basis, "basis set", 8)
        if ecp:
            lines += explained(f"ecp={literal(ecp)},",
                               "effective core potentials, from the basis set's definition", 8)
        else:
            lines += comment("The basis set defines no effective core potential for these "
                             "elements.", 8)
    return [*lines, "        verbose=4,  # print each SCF cycle, as the job's log does",
            "        dump_input=False,  # leave this file's own text out of the log", "    )"]


def scf_lines(kind: str, xc: str | None, device: str, script: Script, *,
              meaning: str) -> list[str]:
    """The mean-field object on `mol` for Hartree-Fock or a plain functional."""
    if kind == "hf":
        if device == "cpu":
            script.imports.add("from pyscf import scf")
            return ["    mf = scf.RHF(mol)  # restricted Hartree-Fock"]
        script.imports.add("from gpu4pyscf import scf as gpu_scf")
        return ["    mf = gpu_scf.RHF(mol)  # restricted Hartree-Fock on the GPU"]
    if device == "cpu":
        script.imports.add("from pyscf import dft")
        return explained(f"mf = dft.RKS(mol, xc={literal(xc)})", meaning)
    script.imports.add("from gpu4pyscf.dft import rks as gpu_rks")
    return explained(f"mf = gpu_rks.RKS(mol, xc={literal(xc)})", f"{meaning}, on the GPU")


def composite_lines(xc: str, method: str, device: str, elements: Iterable[str],
                    script: Script) -> list[str]:
    """PySCF's dft3c setup of a 3c method (runner/engine.py, composite_3c_scf)."""
    script.imports.add("from pyscf import dft")
    script.need("basis-set-exchange", "pyscf-dispersion")
    spec = METHODS[method]
    lines = comment(f"dft3c sets the effective core potentials and the "
                    f"corrections that {spec.display} is defined with.", 4)
    lines.append(f"    mf = dft.RKS(mol).dft3c({literal(xc)})")
    if method == "r2scan-3c":
        table = _shipped()["methods"][method]
        heavy = sorted(set(elements) & set(table["ecp_required"].split()))
        if heavy:
            lines += comment("PySCF's dft3c leaves out the def2 potentials that this basis set "
                             "needs for heavy elements.", 4)
            lines += [f"    mf.mol.ecp = {literal(dict.fromkeys(heavy, table['ecp_name']))}",
                      "    mf.mol.build(False, False)"]
    if device == "gpu":
        script.imports.add("from gpu4pyscf.dft import rks as gpu_rks")
        lines += comment("GPU4PySCF takes the corrections from the name of the functional and "
                         "the molecule from PySCF.", 4)
        lines.append(f"    mf = gpu_rks.RKS(mf.mol, xc={literal(xc)})")
    return lines


def _fitting_basis(elements: Iterable[str]) -> str | dict[str, str]:
    """runner/ecp.py, r2scan_3c_auxbasis."""
    covered = basis_elements("def2-mTZVPP-RIJ") | {"Fe"}
    symbols = sorted(set(elements))
    if set(symbols) <= covered:
        return "def2-mTZVPP-RIJ"
    return {s: "def2-mTZVPP-RIJ" if s in covered else "def2-universal-jfit" for s in symbols}


def scf_settings(settings: dict[str, ResolvedSetting], *, grid: bool) -> list[str]:
    lines = setting(f"mf.conv_tol = {literal(settings['scf_conv_tol'].value)}",
                    settings["scf_conv_tol"], "SCF energy convergence, hartree")
    if "scf_conv_tol_grad" in settings:
        lines += setting(f"mf.conv_tol_grad = {literal(settings['scf_conv_tol_grad'].value)}",
                         settings["scf_conv_tol_grad"], "SCF orbital-gradient convergence")
    lines += setting(f"mf.max_cycle = {literal(settings['scf_max_cycle'].value)}",
                     settings["scf_max_cycle"], "most SCF cycles")
    if grid:
        lines += setting(f"mf.grids.level = {literal(settings['grid_level'].value)}",
                         settings["grid_level"], "DFT integration grid, 0 to 9")
    return lines


def write_scf(script: Script, molecule: Molecule, result: Result) -> None:
    """make_scf(atoms), the job's ground-state SCF object (runner/engine.py, build_scf)."""
    settings, device = result.provenance.settings, result.provenance.device
    spec = METHODS[settings["method"].value]
    script.imports.add("from pyscf import gto")
    script.need("pyscf")
    if device == "gpu":
        script.need("gpu4pyscf")
    if spec.has_dispersion:
        script.need("pyscf-dispersion")
    level = method_display(spec.name, settings["basis"].value)
    where = "GPU" if device == "gpu" else "CPU"
    lines = ["def make_scf(atoms):", f'    """The job\'s {level} calculation at these atoms, on '
             f'the {where}."""']
    if spec.kind == "composite-3c":
        lines += molecule_lines(script, molecule, None, {}, spec.name)
        lines += composite_lines(spec.pyscf_xc, spec.name, device, molecule.elements, script)
    else:
        ecp = basis_ecp(settings["basis"].value, molecule.elements)
        if ecp != (result.provenance.ecp or {}):
            raise ScriptRefused("the job's record does not say which effective core potentials "
                                "it used")
        lines += molecule_lines(script, molecule, settings["basis"], ecp)
        dispersion = " with its dispersion correction" if spec.has_dispersion else ""
        lines += scf_lines(spec.kind, spec.pyscf_xc, device, script,
                           meaning=f"{spec.display}{dispersion}")
    fitting = settings["density_fitting"]
    if fitting.value:
        lines += setting("mf = mf.density_fit()", fitting, "density fitting")
        if spec.name == "r2scan-3c":
            aux = literal(_fitting_basis(molecule.elements))
            lines += explained(f"mf.with_df.auxbasis = {aux}", "the Coulomb-fitting basis")
    else:
        lines += comment("No density fitting: exact Coulomb and exchange integrals, the "
                         "workbench's choice for this method.", 4)
    lines += scf_settings(settings, grid=spec.kind != "hf")
    script.helper("run_scf", RUN_SCF)
    script.helper("make_scf", "\n".join([*lines, "    return mf"]))


def write_structure(script: Script, molecule: Molecule) -> None:
    rows = "\n".join(f"    ({literal(e)}, ({', '.join(literal(float(c)) for c in xyz)})),"
                     for e, xyz in zip(molecule.elements, molecule.coordinates_angstrom,
                                       strict=True))
    script.section("The structure the job started from, in angstrom", f"atoms = [\n{rows}\n]")


def _convergence(resolved: ResolvedSetting) -> str:
    """geomeTRIC's five thresholds as a dict."""
    meaning = {"convergence_energy": "energy change, hartree",
               "convergence_grms": "RMS gradient, hartree/bohr",
               "convergence_gmax": "largest gradient, hartree/bohr",
               "convergence_drms": "RMS displacement, angstrom",
               "convergence_dmax": "largest displacement, angstrom"}
    lines = [line for key, value in resolved.value.items()
             for line in setting(f"{literal(key)}: {literal(value)},", resolved, meaning[key])]
    return "\n".join(["# When geomeTRIC takes a structure as converged", "CONVERGENCE = {",
                      *lines, "}"])


def write_optimise(script: Script, settings: dict[str, ResolvedSetting], *,
                   constrained: bool = False) -> None:
    """optimise(atoms), as runner/optimise.py calls PySCF's geomeTRIC interface, or
    optimise(atoms, constraints), as runner/scan.py does."""
    script.imports.add("from pyscf.geomopt import geometric_solver")
    script.need("geometric")
    script.helper("convergence", _convergence(settings["opt_convergence"]))
    script.helper("atoms_of", ATOMS_OF)
    steps = settings["opt_max_steps"]
    call = ["converged, mol = geometric_solver.kernel(",
            "    make_scf(atoms), assert_convergence=True,",
            *setting(f"maxsteps={literal(steps.value)},", steps, "most optimisation steps", 4),
            "    **CONVERGENCE,", ")"]
    if constrained:
        call[-2] = "    constraints=path, **CONVERGENCE,"
        lines = ["def optimise(atoms, constraints):",
                 '    """The atoms optimised by geomeTRIC while it holds the constraints."""',
                 "    with tempfile.TemporaryDirectory() as folder:",
                 '        path = os.path.join(folder, "constraints.txt")',
                 '        with open(path, "w", encoding="utf-8") as file:',
                 "            file.write(constraints)",
                 *(" " * 8 + line for line in call)]
    else:
        lines = ["def optimise(atoms):",
                 '    """The atoms optimised by geomeTRIC. An SCF that does not converge stops '
                 'the script."""',
                 *(" " * 4 + line for line in call)]
    script.helper("optimise", "\n".join([
        *lines, "    if not converged:",
        '        raise SystemExit("The optimisation did not converge.")',
        "    return atoms_of(mol)"]))


def write_optimisation(script: Script, settings: dict[str, ResolvedSetting]) -> None:
    write_optimise(script, settings)
    script.section("Optimisation", "atoms = optimise(atoms)")


def write_energy(script: Script, result: Result, *, moved: bool) -> None:
    """The SCF at the final structure with its dipole and frontier orbitals
    (runner/engine.py, scf_properties)."""
    script.imports.add("import numpy as np")
    script.helper("to_numpy", TO_NUMPY)
    script.section("Energy at the final structure" if moved else "Energy", '''
mf = make_scf(atoms)
energy = run_scf(mf)
# The dipole moment about the centre of mass, in debye
masses = mf.mol.atom_mass_list(isotope_avg=True)
centre = masses @ mf.mol.atom_coords() / masses.sum()
dipole = to_numpy(mf.dip_moment(unit="Debye", origin=centre, verbose=0))
orbital_energies, occupations = to_numpy(mf.mo_energy), to_numpy(mf.mo_occ)
homo = orbital_energies[occupations > 0].max()
virtual = orbital_energies[occupations == 0]
''')
    script.results += [
        'report("Total energy", energy, 10, "hartree")',
        'report("Dipole moment", np.linalg.norm(dipole), 5, "debye")',
        'report("HOMO", homo, 8, "hartree")',
        "if virtual.size:",
        '    report("LUMO", virtual.min(), 8, "hartree")']
    limits = ground_tolerances(result.provenance.task, result.provenance.device)
    script.record("Total energy", result.energy_hartree, limits.energy)
    if result.dipole_debye is not None:
        script.record("Dipole moment", math.hypot(*result.dipole_debye), limits.dipole)
    if result.orbitals is not None:
        script.record("HOMO", result.orbitals.homo_hartree, limits.orbital)
        script.record("LUMO", result.orbitals.lumo_hartree, limits.orbital)
    if moved:
        write_final_structure(script)


def write_final_structure(script: Script) -> None:
    script.results += [
        'with open("final-structure.xyz", "w", encoding="utf-8") as xyz:',
        '    xyz.write(f"{len(atoms)}\\nfinal structure, energy {energy:.10f} hartree\\n")',
        "    for element, (x, y, z) in atoms:",
        '        xyz.write(f"{element} {x:.10f} {y:.10f} {z:.10f}\\n")',
        'print("Final structure: final-structure.xyz")']
