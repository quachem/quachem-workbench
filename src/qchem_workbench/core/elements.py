ELEMENTS: tuple[str, ...] = (
    "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg", "Al", "Si", "P", "S",
    "Cl", "Ar", "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga",
    "Ge", "As", "Se", "Br", "Kr", "Rb", "Sr", "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd",
    "Ag", "Cd", "In", "Sn", "Sb", "Te", "I", "Xe", "Cs", "Ba", "La", "Ce", "Pr", "Nd", "Pm",
    "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu", "Hf", "Ta", "W", "Re", "Os",
    "Ir", "Pt", "Au", "Hg", "Tl", "Pb", "Bi", "Po", "At", "Rn",
)
ATOMIC_NUMBER: dict[str, int] = {symbol: z for z, symbol in enumerate(ELEMENTS, start=1)}

# Spec section 5: version 1 leaves out transition metals (and, with them, the lanthanides).
# d-block elements (groups 3-12, including Zn, Cd and Hg) and the lanthanides.
EXCLUDED_IN_V1: frozenset[str] = frozenset(
    ELEMENTS[20:30] + ELEMENTS[38:48] + ELEMENTS[56:80]
)


def normalise_symbol(text: str) -> str:
    """Return the conventional capitalisation of an element symbol, for example 'cl' -> 'Cl'."""
    text = text.strip()
    return text[:1].upper() + text[1:].lower()
