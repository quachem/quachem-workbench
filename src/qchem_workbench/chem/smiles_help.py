"""Plain-language explanations of a SMILES string that RDKit cannot read, each with the likely
fix (U12). The researchers the workbench serves are experimentalists who will not learn SMILES
syntax (spec section 2), so each message names the character and says what to type instead.
A string RDKit reads has no problems, including a string with a dot, which is several molecules
and is handled by the fragment choice."""

import re
from dataclasses import dataclass

ELEMENT_NAMES = {"C": "Carbon", "N": "Nitrogen", "O": "Oxygen", "S": "Sulfur", "P": "Phosphorus"}
MOST_BONDS = {"C": 4, "N": 3, "O": 2, "S": 6, "P": 5}
_RING_TOKEN = re.compile(r"%\d\d|\d")
_NAMEISH = re.compile(r"^[A-Za-z][a-z]{2,}(?:[ -][A-Za-z0-9,()'-]+)*$")
_SMILES_ONLY = re.compile(r"[cnosp0-9()=#\[\]@+\-]+")


@dataclass(frozen=True)
class SmilesProblem:
    message: str
    fix: str | None
    position: int | None = None  # 0-based index of the character at fault


def looks_like_name(text: str) -> bool:
    """True for text such as "water" or "acetic acid": letters in words of three or more, with
    lowercase runs that SMILES never writes outside an aromatic ring. Documented edge case: a
    valid SMILES string such as "Cccc" (a capital followed by an aromatic run) also reads as a
    name here; the service has already read it as SMILES before this matters, so only a string
    RDKit cannot read is ever offered for lookup."""
    t = text.strip()
    return bool(_NAMEISH.match(t)) and not _SMILES_ONLY.fullmatch(t)


def _ring_problems(text: str) -> list[SmilesProblem]:
    open_at: dict[str, int] = {}
    outside = re.sub(r"\[[^\]]*\]", lambda m: " " * len(m.group()), text)
    for m in _RING_TOKEN.finditer(outside):
        if m.group() in open_at:
            del open_at[m.group()]
        else:
            open_at[m.group()] = m.start()
    return [SmilesProblem(
        f"The {d} after {text[i - 1] if i else 'the start'} opens a ring that never closes.",
        f"Remove the {d}, or add a second {d} where the ring closes, as in C1CCCCC1.", i)
        for d, i in open_at.items()]


def _valence_problems(t: str) -> list[SmilesProblem]:
    from rdkit import Chem

    mol = Chem.MolFromSmiles(t, sanitize=False)
    if mol is None:
        return []
    problems = []
    for p in Chem.DetectChemistryProblems(mol):
        if p.GetType() != "AtomValenceException":
            problems.append(SmilesProblem(p.Message(), None, None))
            continue
        atom = mol.GetAtomWithIdx(p.GetAtomIdx())
        name = ELEMENT_NAMES.get(atom.GetSymbol(), atom.GetSymbol())
        bonds = int(sum(b.GetBondTypeAsDouble() for b in atom.GetBonds()) + atom.GetNumExplicitHs())
        limit = MOST_BONDS.get(atom.GetSymbol())
        message = (f"{name} atom {p.GetAtomIdx() + 1} has {bonds} bonds; {name.lower()} makes at "
                   f"most {limit}." if limit else
                   f"{name} atom {p.GetAtomIdx() + 1} has more bonds than it can make.")
        problems.append(SmilesProblem(
            message, "Remove a bond or a branch from that atom, or give it a charge in "
                     "brackets, as in [N+].", None))
    return problems


def explain_smiles(text: str) -> list[SmilesProblem]:
    """The problems of a SMILES string, empty when RDKit reads it. The first rule that matches
    gives the message."""
    from rdkit import Chem

    t = text.strip()
    if not t:
        return [SmilesProblem("There is no SMILES string yet.", None, None)]
    if any(c.isspace() for c in t):
        return [SmilesProblem("A SMILES string is one line without spaces.",
                              "Remove the spaces, or look the text up as a name.",
                              next(k for k, c in enumerate(t) if c.isspace()))]
    if Chem.MolFromSmiles(t) is not None:
        return []
    if re.fullmatch(r"0+", t):
        return [SmilesProblem("0 is the digit zero, which SMILES reads as a ring number.",
                              "For oxygen, type the capital letter O; water is O.", 0)]
    if t == "o":
        return [SmilesProblem(
            "Lowercase o is an oxygen in an aromatic ring, and it has no ring here.",
            "For water, type the capital letter O.", 0)]
    if (i := t.find("[")) >= 0 and "]" not in t[i:]:
        return [SmilesProblem(f"The [ at position {i + 1} has no closing ].",
                              f"Add ] after {t[i + 1:]}.", i)]
    if looks_like_name(t) and " " not in t:
        return [SmilesProblem(
            f"{t} reads as a name, and a SMILES string is a line of element symbols.",
            "Look the name up, or type the SMILES string; water is O.", 0)]
    if t.count("(") != t.count(")"):
        return [SmilesProblem("The brackets ( and ) do not pair up.",
                              "Close each ( with a ).", None)]
    if rings := _ring_problems(t):
        return rings
    if valence := _valence_problems(t):
        return valence
    return [SmilesProblem(
        "This is not a SMILES string the workbench can read.",
        "Check each element symbol: two-letter symbols start with a capital, as in Cl and Br.",
        None)]
