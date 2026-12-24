"""The selection language: a subset of PyMOL's word-based selection algebra (spec section 4,
"Selections"; docs/decisions.md, "Selection language"). Atom indices are 1-based, as PyMOL's
`index` is. Bare indices and ranges ("3", "1-5+7") work anywhere a selection is expected.

On a structure with residues (structure record version 2), `resn`, `resi`, `chain`, `name` and
`byres` select by residue name, number, chain and atom name, and the class keywords follow
PyMOL's definitions, made concrete with the residue tables of structio/templates.py:

- `polymer`: atoms of amino-acid and nucleotide residues; `protein`: of amino-acid residues.
- `solvent`: atoms of water residues (HOH, WAT, DOD, TIP3 and others).
- `organic`: atoms of other residues that hold a carbon; `inorganic`: of other residues that
  hold none, such as ions and sulfate.
- `backbone`: the protein atoms N, CA, C, O, OXT and their hydrogens (H, H1 to H3, HA, HA2,
  HA3); `sidechain`: the other protein atoms.
- `hetatm`: atoms of residues read from HETATM records.
- `ss H`, `ss S` and `ss L`: atoms of residues in a helix, a strand, or neither ("H+S" for
  both).

A group's name (`group site, ...`) selects its atoms, as a named selection does in PyMOL.
"""

import math
import re
from dataclasses import dataclass

from ..core.elements import ATOMIC_NUMBER, normalise_symbol
from .errors import SelectionError
from .geometry import fragment, neighbours
from .structure import Structure

# Keywords and their short forms, for completion and help.
SELECTION_KEYWORDS: tuple[str, ...] = (
    "all", "none", "sele", "hydrogens", "hydrogen", "h.", "elem", "e.", "symbol", "index", "idx.",
    "not", "and", "or", "within", "w.", "of", "neighbor", "nbr.", "bymolecule", "bm.",
    "resn", "r.", "resi", "i.", "chain", "c.", "name", "n.", "byres", "br.", "polymer", "pol.",
    "protein", "solvent", "sol.", "organic", "org.", "inorganic", "ino.", "backbone", "bb.",
    "sidechain", "sc.", "hetatm", "het.", "ss",
)

# Keywords PyMOL has that the editor does not, because a structure has no segments or models.
_UNSUPPORTED = {"segi", "s.", "model", "m."}
_CLASSES = {"polymer": "polymer", "pol.": "polymer", "protein": "protein",
            "solvent": "solvent", "sol.": "solvent", "organic": "organic", "org.": "organic",
            "inorganic": "inorganic", "ino.": "inorganic", "backbone": "backbone",
            "bb.": "backbone", "sidechain": "sidechain", "sc.": "sidechain", "hetatm": "hetatm",
            "het.": "hetatm"}
_RESI = re.compile(r"^-?\d+[A-Za-z]?(--?\d+[A-Za-z]?)?(\+-?\d+[A-Za-z]?(--?\d+[A-Za-z]?)?)*$")
# Every word a group name may not be, so a group never hides a keyword.
RESERVED_WORDS = frozenset(SELECTION_KEYWORDS) | _UNSUPPORTED | {"*", "current"}
_TOKEN = re.compile(r"[()!&|]|[^\s()!&|]+")
_RANGE_LIST = re.compile(r"^\d+(-\d+)?(\+\d+(-\d+)?)*$")
# Parentheses and prefix operators may nest this deep (docs/decisions.md, "Editor limits").
MAX_NESTING = 64


@dataclass(frozen=True)
class Node:
    kind: str
    left: "Node | None" = None
    right: "Node | None" = None
    # The operands of "and" and "or", so a long chain is one node and is evaluated in a loop.
    items: tuple["Node", ...] = ()
    symbols: tuple[str, ...] = ()
    ranges: tuple[tuple[int, int], ...] = ()
    distance: float = 0.0
    # Residue-number ranges with insertion codes, for resi: ((first, code), (last, code)).
    residues: tuple[tuple[tuple[int, str], tuple[int, str]], ...] = ()


def _ranges(token: str) -> tuple[tuple[int, int], ...]:
    if not _RANGE_LIST.match(token):
        raise SelectionError(f'"{token}" is not an index list such as 1-5+7')
    out = []
    for part in token.split("+"):
        first, _, last = part.partition("-")
        try:
            lo, hi = int(first), int(last or first)
        except ValueError:
            raise SelectionError(f'"{part[:20]}" is not a range of atom indices') from None
        if lo < 1 or hi < lo:
            raise SelectionError(f'"{part}" is not a range of atom indices')
        out.append((lo, hi))
    return tuple(out)


class _Parser:
    def __init__(self, tokens: list[str]):
        self.tokens, self.position, self.depth = tokens, 0, 0

    def parse(self) -> Node:
        if not self.tokens:
            raise SelectionError("the selection is empty")
        node = self.disjunction()
        if self.position < len(self.tokens):
            raise SelectionError(f'did not expect "{self.tokens[self.position]}" here')
        return node

    def peek(self) -> str | None:
        return self.tokens[self.position].lower() if self.position < len(self.tokens) else None

    def next(self, what: str) -> str:
        if self.position >= len(self.tokens):
            raise SelectionError(f"the selection ends where {what} was expected")
        self.position += 1
        return self.tokens[self.position - 1]

    def disjunction(self) -> Node:
        items = [self.conjunction()]
        while self.peek() in ("or", "|"):
            self.position += 1
            items.append(self.conjunction())
        return items[0] if len(items) == 1 else Node("or", items=tuple(items))

    def conjunction(self) -> Node:
        items = [self.unary()]
        while self.peek() in ("and", "&"):
            self.position += 1
            items.append(self.unary())
        return items[0] if len(items) == 1 else Node("and", items=tuple(items))

    def unary(self) -> Node:
        self.depth += 1
        if self.depth > MAX_NESTING:
            raise SelectionError(f"the selection nests operators or parentheses more than "
                                 f"{MAX_NESTING} levels deep")
        try:
            return self._unary()
        finally:
            self.depth -= 1

    def _unary(self) -> Node:
        word = self.peek()
        if word in ("not", "!"):
            self.position += 1
            return Node("not", self.unary())
        if word in ("neighbor", "nbr."):
            self.position += 1
            return Node("neighbor", self.unary())
        if word in ("bymolecule", "bm.", "byres", "br."):
            # PyMOL gives "by" operators weak priority: `bm. a or b` means `bm. (a or b)`.
            self.position += 1
            kind = "bymolecule" if word in ("bymolecule", "bm.") else "byres"
            return Node(kind, self.disjunction())
        subject = self.primary()
        while self.peek() in ("within", "w."):
            self.position += 1
            subject = self.within(subject)
        return subject

    def within(self, subject: Node) -> Node:
        text = self.next("a distance in Å")
        try:
            distance = float(text)
        except ValueError:
            distance = math.nan
        if not distance >= 0:
            raise SelectionError("within needs a distance in Å, for example within 3 of sele")
        if self.next('"of"').lower() != "of":
            raise SelectionError('within needs "of", for example within 3 of sele')
        return Node("within", subject, self.unary(), distance=distance)

    def primary(self) -> Node:
        raw = self.next("an atom selection")
        word = raw.lower()
        if word == "(":
            inner = self.disjunction()
            if self.peek() != ")":
                raise SelectionError('a "(" has no matching ")"')
            self.position += 1
            return inner
        if word in ("all", "*"):
            return Node("all")
        if word == "none":
            return Node("none")
        if word == "sele":
            return Node("current")
        if word in ("hydrogens", "hydrogen", "h."):
            return Node("hydrogens")
        if word in ("elem", "e.", "symbol"):
            listed = self.next("an element symbol")
            if "" in listed.split("+"):
                raise SelectionError(f'"{listed}" is not an element list such as C+O: a symbol '
                                     'is missing next to a "+"')
            symbols = tuple(normalise_symbol(s) for s in listed.split("+"))
            for symbol in symbols:
                if symbol not in ATOMIC_NUMBER:
                    raise SelectionError(f"{symbol} is not an element symbol")
            return Node("elements", symbols=symbols)
        if word in ("index", "idx."):
            return Node("indices", ranges=_ranges(self.next("atom indices")))
        if word in ("within", "w."):
            return self.within(Node("all"))
        if word in ("resn", "r."):
            return Node("resn", symbols=_words(self.next("a residue name such as HIS")))
        if word in ("chain", "c."):
            return Node("chain", symbols=_words(self.next("a chain such as A")))
        if word in ("name", "n."):
            return Node("name", symbols=_words(self.next("an atom name such as CA")))
        if word in ("resi", "i."):
            return Node("resi", residues=_residue_ranges(self.next("residue numbers such as "
                                                                   "10-20+25")))
        if word in _CLASSES:
            return Node("class", symbols=(_CLASSES[word],))
        if word == "ss":
            letters = self.next("H, S or L")
            parts = tuple(x.upper() for x in letters.split("+"))
            if not parts or any(x not in ("H", "S", "L") for x in parts):
                raise SelectionError(f'"{letters}" is not a secondary structure: use H, S, L '
                                     "or a list such as H+S")
            return Node("ss", symbols=parts)
        if word in _UNSUPPORTED:
            raise SelectionError(f"{raw} needs segment or model information, which the editor's "
                                 "structures do not carry")
        if _RANGE_LIST.match(raw):
            return Node("indices", ranges=_ranges(raw))
        if re.match(r"^[A-Za-z][A-Za-z0-9_]{0,31}$", raw):
            return Node("group", symbols=(raw,))
        raise SelectionError(f'"{raw}" is not a selection keyword; type help select for the list')


def _words(listed: str) -> tuple[str, ...]:
    words = tuple(listed.split("+"))
    if "" in words:
        raise SelectionError(f'"{listed}" is not a list such as A+B: a name is missing next to '
                             'a "+"')
    return words


def _residue_number(text: str) -> tuple[int, str]:
    match = re.fullmatch(r"(-?\d+)([A-Za-z]?)", text)
    if match is None:
        raise SelectionError(f'"{text}" is not a residue number such as 52 or 52A')
    return int(match.group(1)), match.group(2).upper()


def _residue_ranges(token: str):
    if not _RESI.match(token):
        raise SelectionError(f'"{token}" is not a list of residue numbers such as 10-20+25')
    out = []
    for part in token.split("+"):
        # A range is first-last; a leading minus belongs to the number (resi -3 or -5--2).
        match = re.fullmatch(r"(-?\d+[A-Za-z]?)(?:-(-?\d+[A-Za-z]?))?", part)
        if match is None:
            raise SelectionError(f'"{part}" is not a residue number or range')
        first = _residue_number(match.group(1))
        last = _residue_number(match.group(2)) if match.group(2) else first
        out.append((first, last))
    return tuple(out)


def parse_selection(text: str) -> Node:
    return _Parser(_TOKEN.findall(text)).parse()


def _within(subject: set[int], of: set[int], s: Structure, distance: float) -> set[int]:
    """The subject atoms within distance Å of any atom of `of`, found with a grid of cells as
    wide as the distance, so large structures are not compared pair by pair."""
    if not subject or not of:
        return set()
    cell = max(distance, 1e-6)
    grid: dict[tuple[int, int, int], list[int]] = {}
    for j in of:
        x, y, z = s.coordinates[j]
        grid.setdefault((math.floor(x / cell), math.floor(y / cell), math.floor(z / cell)),
                        []).append(j)
    out = set()
    for i in subject:
        x, y, z = s.coordinates[i]
        kx, ky, kz = math.floor(x / cell), math.floor(y / cell), math.floor(z / cell)
        if any(math.dist(s.coordinates[i], s.coordinates[j]) <= distance
               for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
               for j in grid.get((kx + dx, ky + dy, kz + dz), ())):
            out.add(i)
    return out


def _residue_atoms(s: Structure, keyword: str):
    """The residue of each atom, or SelectionError when the structure has none."""
    a = s.annotations
    if not a.has_residues:
        raise SelectionError(f"{keyword} needs residue, chain or atom-name information, which "
                             "this structure does not carry")
    return a.residues, a.residue_index


def _residue_classes(s: Structure, keyword: str) -> list[str]:
    """For each residue: polymer-protein, polymer-nucleic, solvent, organic or inorganic."""
    from ..structio.templates import AMINO_ACIDS, NUCLEOTIDES, WATERS

    residues, index = _residue_atoms(s, keyword)
    carbon = [False] * len(residues)
    for i, r in enumerate(index):
        if s.elements[i] == "C":
            carbon[r] = True
    out = []
    for k, r in enumerate(residues):
        name = r.name.upper()
        if name in AMINO_ACIDS:
            out.append("protein")
        elif name in NUCLEOTIDES:
            out.append("nucleic")
        elif name in WATERS:
            out.append("solvent")
        else:
            out.append("organic" if carbon[k] else "inorganic")
    return out


def _class_atoms(s: Structure, kind: str) -> set[int]:
    from ..structio.templates import BACKBONE_ATOMS

    if kind == "hetatm":
        residues, index = _residue_atoms(s, kind)
        return {i for i, r in enumerate(index) if residues[r].hetero}
    classes = _residue_classes(s, kind)
    index = s.annotations.residue_index
    if kind == "polymer":
        return {i for i, r in enumerate(index) if classes[r] in ("protein", "nucleic")}
    if kind in ("protein", "solvent", "organic", "inorganic"):
        return {i for i, r in enumerate(index) if classes[r] == kind}
    names = s.annotations.atom_names or ()
    protein = {i for i, r in enumerate(index) if classes[r] == "protein"}
    backbone = {i for i in protein if i < len(names) and names[i].upper() in BACKBONE_ATOMS}
    return backbone if kind == "backbone" else protein - backbone


def _evaluate(node: Node, s: Structure, current: tuple[int, ...]) -> set[int]:
    n = len(s.elements)
    match node.kind:
        case "resn":
            residues, index = _residue_atoms(s, "resn")
            wanted = {x.upper() for x in node.symbols}
            return {i for i, r in enumerate(index) if residues[r].name.upper() in wanted}
        case "chain":
            residues, index = _residue_atoms(s, "chain")
            wanted = set(node.symbols)
            return {i for i, r in enumerate(index) if residues[r].chain in wanted}
        case "name":
            _residue_atoms(s, "name")
            names = s.annotations.atom_names or ()
            wanted = {x.upper() for x in node.symbols}
            return {i for i, x in enumerate(names) if x.upper() in wanted}
        case "resi":
            residues, index = _residue_atoms(s, "resi")
            chosen = {k for k, r in enumerate(residues)
                      if any(lo <= (r.number, r.insertion.upper()) <= hi
                             for lo, hi in node.residues)}
            return {i for i, r in enumerate(index) if r in chosen}
        case "class":
            return _class_atoms(s, node.symbols[0])
        case "ss":
            residues, index = _residue_atoms(s, "ss")
            wanted = {{"H": "helix", "S": "strand", "L": "none"}[x] for x in node.symbols}
            return {i for i, r in enumerate(index) if residues[r].secondary in wanted}
        case "group":
            atoms = s.annotations.group(node.symbols[0])
            if atoms is None:
                raise SelectionError(f'"{node.symbols[0]}" is not a selection keyword or a group '
                                     "of this structure; type help select for the keywords and "
                                     "group list for the groups")
            return {a for a in atoms if a < n}
        case "byres":
            residues, index = _residue_atoms(s, "byres")
            chosen = {index[i] for i in _evaluate(node.left, s, current)}
            return {i for i, r in enumerate(index) if r in chosen}
        case "all":
            return set(range(n))
        case "none":
            return set()
        case "current":
            return set(current)
        case "hydrogens":
            return {i for i in range(n) if s.elements[i] == "H"}
        case "elements":
            return {i for i in range(n) if s.elements[i] in node.symbols}
        case "indices":
            out = set()
            for lo, hi in node.ranges:
                if hi > n:
                    raise SelectionError(f"there is no atom {hi}; the structure has {n} atoms")
                out.update(range(lo - 1, hi))
            return out
        case "not":
            return set(range(n)) - _evaluate(node.left, s, current)
        case "and":
            result = _evaluate(node.items[0], s, current)
            for item in node.items[1:]:
                result &= _evaluate(item, s, current)
            return result
        case "or":
            result = set()
            for item in node.items:
                result |= _evaluate(item, s, current)
            return result
        case "within":
            return _within(_evaluate(node.left, s, current), _evaluate(node.right, s, current),
                           s, node.distance)
        case "neighbor":
            operand = _evaluate(node.left, s, current)
            adjacent = neighbours(s)
            return {j for i in operand for j in adjacent[i]} - operand
        case "bymolecule":
            covered: set[int] = set()
            for i in sorted(_evaluate(node.left, s, current)):
                if i not in covered:
                    covered |= fragment(s, i)
            return covered
    raise SelectionError(f"unknown selection node {node.kind}")


def evaluate_selection(text: str, s: Structure, current=()) -> list[int]:
    """The 0-based indices, in ascending order, of the atoms a selection names."""
    return sorted(_evaluate(parse_selection(text), s, tuple(current)))


def index_selection(atoms) -> str:
    """0-based atom indices as the shortest 1-based index selection, for example "index 1-3+7"."""
    values = sorted({a + 1 for a in atoms})
    if not values:
        return "none"
    parts, start, previous = [], values[0], values[0]
    for value in values[1:] + [None]:
        if value is not None and value == previous + 1:
            previous = value
            continue
        parts.append(str(start) if start == previous else f"{start}-{previous}")
        if value is not None:
            start = previous = value
    return "index " + "+".join(parts)
