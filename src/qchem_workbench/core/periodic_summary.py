"""A periodic result as plain lines, for the command line and the summary file."""

from .magnetic_sets import moments_text
from .periodic import PERIODIC_METHODS
from .periodic_labels import labels
from .periodic_result import BandEdges, PeriodicResult
from .units import HARTREE_TO_KJ_PER_MOL

# The special points have no fixed names off the path, so a band edge is named by coordinates.
_GAMMA = (0.0, 0.0, 0.0)


def kpoint_text(k) -> str:
    return "Γ" if tuple(k) == _GAMMA else "(" + ", ".join(f"{x:.3g}" for x in k) + ")"


def gap_text(edges: BandEdges) -> str:
    kind = "direct" if edges.direct else "indirect"
    where = (f"at {kpoint_text(edges.vbm_kpoint)}" if edges.direct else
             f"from {kpoint_text(edges.vbm_kpoint)} to {kpoint_text(edges.cbm_kpoint)}")
    return f"{edges.gap_ev:.3f} eV, {kind}, {where}"


def periodic_summary_lines(result: PeriodicResult) -> list[str]:
    """The labels, the status, and what the result holds: the energy, the lattice, the space
    group, the band gaps, the stress and the relaxation."""
    lines = [*labels(result), f"status: {result.status}"]
    if result.failure is not None:
        lines.append(f"failed: {result.failure.reason}: {result.failure.message}")
        lines += [f"  {s}" for s in result.failure.suggestions]
    p = result.provenance
    if result.energy_hartree is not None:
        what = "free energy" if p.smearing is not None else "energy"
        lines.append(f"{what}: {result.energy_hartree:.8f} hartree per cell "
                     f"({result.energy_hartree * HARTREE_TO_KJ_PER_MOL:.3f} kJ/mol)")
    if result.energy_per_atom_ev is not None:
        lines.append(f"energy per atom: {result.energy_per_atom_ev:.6f} eV")
    if result.dispersion_hartree is not None:
        lines.append(f"dispersion energy: {result.dispersion_hartree:.8f} hartree per cell")
    if (c := result.lattice) is not None:
        lines.append(f"lattice: a = {c.a_angstrom:.4f}, b = {c.b_angstrom:.4f}, c = "
                     f"{c.c_angstrom:.4f} Å; α = {c.alpha_degrees:.2f}, β = "
                     f"{c.beta_degrees:.2f}, γ = {c.gamma_degrees:.2f}°; volume "
                     f"{c.volume_angstrom3:.3f} Å³")
    if result.density_g_per_cm3 is not None and result.phase == "periodic-solid":
        lines.append(f"density: {result.density_g_per_cm3:.3f} g/cm³")
    if (g := result.space_group_final or result.space_group_initial) is not None:
        lines.append(f"space group: {g.symbol} ({g.number})")
    if result.band_edges is not None:
        method = PERIODIC_METHODS[p.settings["method"].value].display.split("-D3")[0]
        lines.append(f"{method} band gap on the k-mesh: {gap_text(result.band_edges)}")
    if (found := result.magnetism) is not None:
        for spin, edges in (("up", found.spin_up_edges), ("down", found.spin_down_edges)):
            if edges is not None:
                lines.append(f"gap of the spin-{spin} bands: {gap_text(edges)}")
        elements = result.final_structure.elements
        if found.order is not None:
            lines.append(f"started as: {found.order}")
        lines += [f"total moment: {found.total_moment:.3f} Bohr magnetons per cell, "
                  + ("fixed" if found.total_moment_rule == "fixed" else "free"),
                  f"starting moments: {moments_text(elements, found.starting_moments)}",
                  f"atom moments: {moments_text(elements, found.atom_moments)}"]
    if result.fermi_level_ev is not None:
        lines.append(f"Fermi level: {result.fermi_level_ev:.3f} eV")
    if (step := result.band_gap_step) is not None:
        lines.append(f"{PERIODIC_METHODS[step.method].display} band gap on the k-mesh: "
                     f"{gap_text(step.band_edges)}")
    if result.stress_gpa is not None:
        largest = max(abs(x) for row in result.stress_gpa for x in row)
        lines.append(f"largest stress component: {largest:.3f} GPa")
    if result.relaxation_trajectory:
        steps = len(result.relaxation_trajectory)
        done = "converged" if result.relaxation_converged else "did not converge"
        lines.append(f"relaxation: {done} after {steps} step{'' if steps == 1 else 's'}")
    lines.append(f"k-mesh: {' × '.join(str(n) for n in p.kmesh)}")
    lines += [f"warning: {w}" for w in result.warnings]
    return lines
