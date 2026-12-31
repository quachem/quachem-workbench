"""The barrier table of a reaction set: its members' energies combined into forward, reverse
and reaction energies, the rates, the energy diagram and the verdict on the IRC's ends
(docs/decisions.md, "Reaction sets"). Pure functions over the members' results; the service
builds the table on the host.
"""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..chem.compare import EndComparison, compare_end
from ..storage.records import ReactionMember, ReactionRole
from .citations import Citation
from .kinetics import (
    eyring_rate_per_s,
    half_life_s,
    qrrho_entropy_correction_j_mol_k,
    standard_state_shift_kj_mol,
    wigner_kappa,
)
from .methods import METHODS
from .methods_text import citations_in, with_citations
from .molecule import Molecule
from .result import Result
from .stationary import stationary_message
from .units import HARTREE_TO_KJ_PER_MOL

Quantity = Literal["E", "E+ZPE", "H", "G (RRHO)", "G (quasi-RRHO)"]
Role = ReactionRole

_FROZEN = ConfigDict(frozen=True, extra="forbid")


class Choices(BaseModel):
    """The researcher's display choices for a reaction set."""

    model_config = _FROZEN

    thermo: Literal["rrho", "qrrho"] = "rrho"
    standard_state: Literal["1atm", "1M"] = "1atm"
    wigner: bool = False


class EnergyRow(BaseModel):
    """One quantity's barriers in kJ/mol; views convert to kcal/mol."""

    model_config = _FROZEN

    quantity: Quantity
    forward_kj: float | None
    reverse_kj: float | None
    reaction_kj: float | None
    forward_from_complex_kj: float | None = None


class Rate(BaseModel):
    model_config = _FROZEN

    direction: Literal["forward", "reverse"]
    k: float
    unit: Literal["s^-1", "L mol^-1 s^-1"]
    half_life_s: float | None
    kappa: float


class DiagramLevel(BaseModel):
    model_config = _FROZEN

    role: Role
    label: str
    relative_kj: float


class Connection(BaseModel):
    model_config = _FROZEN

    verdict: Literal["connects", "differs", "partly checked", "not checked"]
    text: str
    forward: EndComparison | None = None
    backward: EndComparison | None = None


class MemberRow(BaseModel):
    model_config = _FROZEN

    job_id: str
    name: str
    role: Role
    count: int
    state: str
    stationary_point: str | None
    energy_hartree: float | None


class BarrierTable(BaseModel):
    model_config = _FROZEN

    set_id: str
    choices: Choices
    members: tuple[MemberRow, ...]
    rows: tuple[EnergyRow, ...] = ()
    rates: tuple[Rate, ...] = ()
    imaginary_cm1: float | None = None
    diagram: tuple[DiagramLevel, ...] = ()
    diagram_quantity: Literal["E", "G (RRHO)", "G (quasi-RRHO)"] | None = None
    connection: Connection
    refusal: str | None = None
    warnings: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    temperature_k: float | None = None
    pressure_pa: float | None = None
    methods_sentences: str = ""


Member = tuple[ReactionMember, Result | None, str, str]  # (member, result, job name, job state)

SHAPE_REFUSAL = "A reaction set needs one transition state and at least one reactant."
NOT_CHECKED_NO_IRC = ("The IRC was not run, so the connection to the reactants and products was "
                      "not checked.")
CONNECTS = "The IRC connects this transition state to the reactants and to the products."
PARTLY = ("One end of the IRC matches the reactants. No product was given, so the other end was "
          "not compared.")
ONLY_ELECTRONIC = "Not every structure has frequencies, so only the electronic barrier is shown."
BIMOLECULAR_HALF_LIFE = ("The half-life of a bimolecular step depends on the concentrations, so "
                         "it is not shown.")
CHOOSE_1M = ("Choose the 1 mol/L standard state to see the rate constant of this bimolecular "
             "step.")
NO_TUNNELLING = "Tunnelling and recrossing are neglected (transmission coefficient 1)."
_LEVEL_KEYS = ("method", "basis", "grid_level", "density_fitting")
_LABELS = {"reactant": "Reactants", "ts": "Transition state", "product": "Products",
           "reactant-complex": "Reactant complex", "product-complex": "Product complex"}
_GIBBS = {"rrho": "G (RRHO)", "qrrho": "G (quasi-RRHO)"}


def _setting(result: Result, key: str):
    s = result.provenance.settings.get(key)
    return None if s is None else s.value


def _level_refusal(ts: Result, name: str, result: Result) -> str | None:
    hf = METHODS[_setting(ts, "method")].kind == "hf"
    for key in _LEVEL_KEYS:
        if key == "grid_level" and hf and METHODS[_setting(result, "method")].kind == "hf":
            continue  # Hartree-Fock has no integration grid
        mine, theirs = _setting(result, key), _setting(ts, key)
        if mine != theirs:
            return (f"{name} ran with {key} {mine} and the transition state with {theirs}, so a "
                    "barrier from them would mix two levels of theory. Run "
                    f"{name} again with {key} = {theirs}.")
    return None


def _value_hartree(result: Result, quantity: Quantity) -> float | None:
    t = result.thermochemistry
    if quantity == "E":
        return result.energy_hartree
    if t is None:
        return None
    if quantity == "E+ZPE":
        return result.energy_hartree + t.zpe_hartree
    if quantity == "H":
        return t.enthalpy_hartree
    if quantity == "G (RRHO)":
        return t.gibbs_hartree
    correction = qrrho_entropy_correction_j_mol_k(result.vibrations.frequencies_cm1,
                                                  t.temperature_k)
    return t.gibbs_hartree - t.temperature_k * correction / 1000.0 / HARTREE_TO_KJ_PER_MOL


def _sum(group: Sequence[tuple[ReactionMember, Result]], quantity: Quantity) -> float:
    return sum(m.count * _value_hartree(r, quantity) for m, r in group)


def _connection(ts: Result, reactants, products, reactant_complex) -> Connection:
    irc = ts.irc
    if irc is None:
        return Connection(verdict="not checked", text=NOT_CHECKED_NO_IRC)
    if irc.problem:
        return Connection(verdict="not checked", text=irc.problem)
    ends = {e.direction: e for e in irc.ends}
    if any(e.optimised is None for e in ends.values()):
        return Connection(verdict="not checked", text=(
            "An end of the IRC was not optimised, so the connection was not checked."))
    r_refs = [(m.job_id, r.final_molecule, m.count) for m, r in reactants]
    p_refs = [(m.job_id, r.final_molecule, m.count) for m, r in products]

    def against_reactants(end: Molecule) -> EndComparison:
        c = compare_end(end, r_refs, "reactant")
        if not c.same_bonding and reactant_complex is not None:
            m, r = reactant_complex
            alt = compare_end(end, [(m.job_id, r.final_molecule, 1)], "reactant")
            if alt.same_bonding:
                return alt
        return c

    fwd, bwd = ends["forward"].optimised, ends["backward"].optimised
    f_r, b_r = against_reactants(fwd), against_reactants(bwd)
    if not p_refs:
        if f_r.same_bonding or b_r.same_bonding:
            return Connection(verdict="partly checked", text=PARTLY,
                              forward=f_r if f_r.same_bonding else None,
                              backward=b_r if b_r.same_bonding else None)
        return _differs("reactants", f_r, forward=f_r, backward=b_r)
    f_p, b_p = compare_end(fwd, p_refs, "product"), compare_end(bwd, p_refs, "product")
    for forward, backward in ((f_r, b_p), (f_p, b_r)):
        if forward.same_bonding and backward.same_bonding:
            notes = " ".join(c.note for c in (forward, backward) if c.note)
            return Connection(verdict="connects", text=CONNECTS + (f" {notes}" if notes else ""),
                              forward=forward, backward=backward)
    if f_r.same_bonding:
        return _differs("products", b_p, forward=f_r, backward=b_p)
    if b_r.same_bonding:
        return _differs("products", f_p, forward=f_p, backward=b_r)
    return _differs("reactants", f_r, forward=f_r, backward=b_r)


def _differs(side: str, c: EndComparison, *, forward, backward) -> Connection:
    if sorted(c.unmatched_end) == sorted(c.unmatched_reference):
        # Isomers have the same formulas, so naming them would not say what differs.
        return Connection(verdict="differs", forward=forward, backward=backward, text=(
            f"The ends of the IRC do not match the {side}: the end has the same atoms as the "
            f"{side}, but its bonds differ."))
    have = " + ".join(c.unmatched_end) or "nothing else"
    where = " + ".join(c.unmatched_reference) or "nothing else"
    return Connection(verdict="differs", forward=forward, backward=backward, text=(
        f"The ends of the IRC do not match the {side}: the end has {have} where the {side} "
        f"have {where}."))


def _member_rows(members: Sequence[Member]) -> tuple[MemberRow, ...]:
    rows = []
    for m, r, name, state in members:
        vib = r.vibrations if r is not None else None
        rows.append(MemberRow(job_id=m.job_id, name=name, role=m.role, count=m.count,
                              state=state,
                              stationary_point=vib.stationary_point if vib is not None else None,
                              energy_hartree=r.energy_hartree if r is not None else None))
    return tuple(rows)


def barrier_table(set_id: str, members: Sequence[Member], choices: Choices) -> BarrierTable:
    member_rows = _member_rows(members)
    base = {"set_id": set_id, "choices": choices, "members": member_rows}
    ts_members = [x for x in members if x[0].role == "ts"]
    if len(ts_members) != 1 or not any(x[0].role == "reactant" for x in members):
        return BarrierTable(**base, connection=Connection(verdict="not checked", text=""),
                            refusal=SHAPE_REFUSAL)
    for _m, r, name, state in members:
        if state == "failed" or (r is not None and r.status == "failed"):
            return BarrierTable(**base, connection=Connection(verdict="not checked", text=""),
                                refusal=f"{name} failed, so no barrier can be computed from "
                                        "this set.")
    waiting = [f"{name} has not finished; the barrier will appear when it has."
               for m, r, name, state in members if r is None]
    if waiting:
        return BarrierTable(**base, connection=Connection(verdict="not checked", text=""),
                            warnings=tuple(waiting))
    ts_member, ts, ts_name, _ = ts_members[0]
    for m, r, name, _state in members:
        if m.role != "ts" and (refusal := _level_refusal(ts, name, r)) is not None:
            return BarrierTable(**base, connection=Connection(verdict="not checked", text=""),
                                refusal=refusal)
    vib = ts.vibrations
    point = vib.stationary_point if vib is not None else "structure without frequencies"
    if point != "first-order saddle":
        refusal = f"{ts_name} is a {point}, not a first-order saddle point, so it is not a " \
                  "transition state."
        message = (stationary_message(vib.frequencies_cm1, vib.residual_gradient.is_stationary)
                   if vib is not None else None)
        return BarrierTable(**base, connection=Connection(verdict="not checked", text=""),
                            refusal=refusal + (f" {message}" if message else ""))
    reactants = [(m, r) for m, r, _n, _s in members if m.role == "reactant"]
    products = [(m, r) for m, r, _n, _s in members if m.role == "product"]
    complex_r = next(((m, r) for m, r, _n, _s in members if m.role == "reactant-complex"), None)
    ts_pair = [(ts_member, ts)]
    warnings: list[str] = []
    notes: list[str] = []
    quantities: list[Quantity] = ["E"]
    results = [r for _m, r, _n, _s in members]
    temperature = pressure = None
    if all(r.thermochemistry is not None for r in results):
        t0 = ts.thermochemistry
        mismatch = next(((n, r.thermochemistry) for _m, r, n, _s in members
                         if (r.thermochemistry.temperature_k, r.thermochemistry.pressure_pa)
                         != (t0.temperature_k, t0.pressure_pa)), None)
        if mismatch is None:
            quantities += ["E+ZPE", "H", "G (RRHO)", "G (quasi-RRHO)"]
            temperature, pressure = t0.temperature_k, t0.pressure_pa
        else:
            n, t = mismatch
            warnings.append(f"{n} has thermochemistry at {t.temperature_k:g} K and "
                            f"{t.pressure_pa:g} Pa and the transition state at "
                            f"{t0.temperature_k:g} K and {t0.pressure_pa:g} Pa, so only the "
                            "electronic barrier is shown.")
    else:
        warnings.append(ONLY_ELECTRONIC)
    n_r = sum(m.count for m, _r in reactants)
    n_p = sum(m.count for m, _r in products)
    shift = (standard_state_shift_kj_mol(temperature, pressure)
             if choices.standard_state == "1M" and temperature is not None else 0.0)
    rows = []
    for q in quantities:
        gibbs = q.startswith("G")
        ts_value = _sum(ts_pair, q)
        r_value = _sum(reactants, q)
        forward = (ts_value - r_value) * HARTREE_TO_KJ_PER_MOL + (
            (1 - n_r) * shift if gibbs else 0.0)
        reverse = reaction = None
        if products:
            p_value = _sum(products, q)
            reverse = (ts_value - p_value) * HARTREE_TO_KJ_PER_MOL + (
                (1 - n_p) * shift if gibbs else 0.0)
            reaction = (p_value - r_value) * HARTREE_TO_KJ_PER_MOL + (
                (n_p - n_r) * shift if gibbs else 0.0)
        from_complex = None
        if complex_r is not None:
            from_complex = (ts_value - _value_hartree(complex_r[1], q)) * HARTREE_TO_KJ_PER_MOL
        rows.append(EnergyRow(quantity=q, forward_kj=forward, reverse_kj=reverse,
                              reaction_kj=reaction, forward_from_complex_kj=from_complex))
    imaginary = min(vib.frequencies_cm1)
    rates: list[Rate] = []
    chosen = _GIBBS[choices.thermo]
    g_row = next((r for r in rows if r.quantity == chosen), None)
    if g_row is not None:
        kappa = wigner_kappa(imaginary, temperature) if choices.wigner else 1.0
        for direction, barrier, n in (("forward", g_row.forward_kj, n_r),
                                      ("reverse", g_row.reverse_kj, n_p)):
            if barrier is None:
                continue
            k = eyring_rate_per_s(barrier, temperature, kappa)
            if n == 1:
                rates.append(Rate(direction=direction, k=k, unit="s^-1",
                                  half_life_s=half_life_s(k), kappa=kappa))
            elif n == 2 and choices.standard_state == "1M":
                rates.append(Rate(direction=direction, k=k, unit="L mol^-1 s^-1",
                                  half_life_s=None, kappa=kappa))
                notes.append(BIMOLECULAR_HALF_LIFE)
            elif n == 2:
                notes.append(CHOOSE_1M)
        if rates:
            notes.append(NO_TUNNELLING if not choices.wigner else (
                f"Tunnelling is included only through the Wigner correction (κ = {kappa:.2f}), "
                "and recrossing is neglected."))
        state = "1 mol/L" if choices.standard_state == "1M" else "1 atm"
        notes.append(f"Gibbs energies refer to the {state} standard state at {temperature:g} K.")
    diagram_quantity = chosen if g_row is not None else "E"
    level_row = g_row or rows[0]
    diagram = [DiagramLevel(role="reactant", label=_LABELS["reactant"], relative_kj=0.0)]
    if complex_r is not None:
        diagram.append(DiagramLevel(role="reactant-complex", label=_LABELS["reactant-complex"],
                                    relative_kj=level_row.forward_kj
                                    - level_row.forward_from_complex_kj))
    diagram.append(DiagramLevel(role="ts", label=_LABELS["ts"],
                                relative_kj=level_row.forward_kj))
    if level_row.reaction_kj is not None:
        diagram.append(DiagramLevel(role="product", label=_LABELS["product"],
                                    relative_kj=level_row.reaction_kj))
    connection = _connection(ts, reactants, products, complex_r)
    return BarrierTable(
        **base, rows=tuple(rows), rates=tuple(rates), imaginary_cm1=imaginary,
        diagram=tuple(diagram), diagram_quantity=diagram_quantity, connection=connection,
        warnings=tuple(warnings), notes=tuple(dict.fromkeys(notes)), temperature_k=temperature,
        pressure_pa=pressure,
        methods_sentences=with_citations(
            _methods(choices, temperature, connection, bool(rates))))


def _methods(choices: Choices, temperature: float | None, connection: Connection,
             rates: bool) -> str:
    """The sentences a reaction set's export appends to the set's methods text, with their
    citation tokens."""
    if temperature is None:
        energies = "electronic energies"
    else:
        energies = f"electronic energies and Gibbs energies at {temperature:g} K"
    standard = (", with Gibbs energies in the 1 mol/L standard state"
                if choices.standard_state == "1M" and temperature is not None else "")
    parts = [f"Barriers were computed from the {energies} of the structures in this "
             f"set{standard}."]
    if connection.verdict == "connects":
        parts.append("The intrinsic reaction coordinate was followed in both directions "
                     "{cite:gonzalez-schlegel}, and its end points were optimised and found to "
                     "correspond to the reactant and product.")
    if choices.thermo == "qrrho" and temperature is not None:
        parts.append("Vibrational entropies use the quasi-RRHO treatment of Grimme "
                     "{cite:grimme-qrrho} with a 100 cm⁻¹ cut-off.")
    if rates:
        parts.append("Rate constants were estimated from transition-state theory {cite:eyring}"
                     + (" with the Wigner tunnelling correction {cite:wigner}"
                        if choices.wigner else "") + ".")
    parts.append("All values refer to the gas phase.")
    return " ".join(parts)


def barrier_citations(table: BarrierTable) -> list[Citation]:
    """The references that the table's methods sentences cite, in the order they cite them."""
    return citations_in(_methods(table.choices, table.temperature_k, table.connection,
                                 bool(table.rates)))
