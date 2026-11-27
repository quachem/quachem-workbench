"""Element data for drawing and for placing atoms: covalent radii and display colours, H to Rn.

Covalent radii (Å, Pyykkö and Atsumi 2009 single-bond radii) and colours come from the Blue
Obelisk Data Repository, elements.xml at commit abff999b6bc6a893252eed7df0fae52ddfeed9dd
(CC0-1.0); docs/decisions.md records the source. The symbols are those of core/elements.py.
"""

from ..core.elements import ELEMENTS

_TABLE = """
H 0.32 #ffffff  He 0.46 #d9ffff  Li 1.33 #cc80ff  Be 1.02 #c2ff00  B 0.85 #ffb5b5
C 0.75 #808080  N 0.71 #0d0dff  O 0.63 #ff0d0d  F 0.64 #b2ffff  Ne 0.67 #b2e3f5
Na 1.55 #ab5cf2  Mg 1.39 #8aff00  Al 1.26 #bfa6a6  Si 1.16 #809999  P 1.11 #ff8000
S 1.03 #ffff30  Cl 0.99 #1ff01f  Ar 0.96 #80d1e3  K 1.96 #8f40d4  Ca 1.71 #3dff00
Sc 1.48 #e6e6e6  Ti 1.36 #bfc2c7  V 1.34 #a6a6ab  Cr 1.22 #8a99c7  Mn 1.19 #9c7ac7
Fe 1.16 #807ac7  Co 1.11 #707ac7  Ni 1.10 #5c7ac2  Cu 1.12 #ff7a61  Zn 1.18 #7d80b0
Ga 1.24 #c28f8f  Ge 1.21 #668f8f  As 1.21 #bd80e3  Se 1.16 #ffa100  Br 1.14 #a62929
Kr 1.17 #5cb8d1  Rb 2.10 #702eb0  Sr 1.85 #00ff00  Y 1.63 #94ffff  Zr 1.54 #94e0e0
Nb 1.47 #73c2c9  Mo 1.38 #54b5b5  Tc 1.28 #3b9e9e  Ru 1.25 #248f8f  Rh 1.25 #0a7d8c
Pd 1.20 #006985  Ag 1.28 #e0e0ff  Cd 1.36 #ffd98f  In 1.42 #a67573  Sn 1.40 #668080
Sb 1.40 #9e63b5  Te 1.36 #d47a00  I 1.33 #940094  Xe 1.31 #429eb0  Cs 2.32 #57178f
Ba 1.96 #00c900  La 1.80 #70d4ff  Ce 1.63 #ffffc7  Pr 1.76 #d9ffc7  Nd 1.74 #c7ffc7
Pm 1.73 #a3ffc7  Sm 1.72 #8fffc7  Eu 1.68 #61ffc7  Gd 1.69 #45ffc7  Tb 1.68 #30ffc7
Dy 1.67 #1fffc7  Ho 1.66 #00ff9c  Er 1.65 #00e675  Tm 1.64 #00d452  Yb 1.70 #00bf38
Lu 1.62 #00ab24  Hf 1.52 #4cc2ff  Ta 1.46 #4ca6ff  W 1.37 #2194d6  Re 1.31 #267dab
Os 1.29 #266696  Ir 1.22 #175487  Pt 1.23 #f5edd1  Au 1.24 #ccd11f  Hg 1.33 #b5b5c2
Tl 1.44 #a6544c  Pb 1.44 #575961  Bi 1.51 #9e4fb5  Po 1.45 #ab5c00  At 1.47 #754f45
Rn 1.42 #428296
"""

_FIELDS = _TABLE.split()
_ROWS = [(_FIELDS[i], float(_FIELDS[i + 1]), _FIELDS[i + 2]) for i in range(0, len(_FIELDS), 3)]
assert [row[0] for row in _ROWS] == list(ELEMENTS), "the table must follow core/elements.py"

COVALENT_RADIUS: dict[str, float] = {symbol: radius for symbol, radius, _ in _ROWS}
ELEMENT_COLOUR: dict[str, str] = {symbol: colour for symbol, _, colour in _ROWS}
