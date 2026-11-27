"""The selection language: a subset of PyMOL's word-based selection algebra (spec section 4,
"Selections"; docs/decisions.md, "Selection language"). Atom indices are 1-based, as PyMOL's
`index` is. Bare indices and ranges ("3", "1-5+7") work anywhere a selection is expected.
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
)

_RESIDUE_KEYWORDS = {"resn", "r.", "resi", "i.", "chain", "c.", "name", "n.", "segi", "s.",
                     "model", "m.", "byres", "br."}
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
        if word in ("bymolecule", "bm."):
            # PyMOL gives "by" operators weak priority: `bm. a or b` means `bm. (a or b)`.
            self.position += 1
            return Node("bymolecule", self.disjunction())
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
        if word in _RESIDUE_KEYWORDS:
            raise SelectionError(f"{raw} needs residue, chain or atom-name information, which "
                                 "this structure does not carry")
        if _RANGE_LIST.match(raw):
            return Node("indices", ranges=_ranges(raw))
        raise SelectionError(f'"{raw}" is not a selection keyword; type help select for the list')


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


def _evaluate(node: Node, s: Structure, current: tuple[int, ...]) -> set[int]:
    n = len(s.elements)
    match node.kind:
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
