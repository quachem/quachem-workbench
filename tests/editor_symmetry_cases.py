"""Structures with literal point groups, shared by the editor's symmetry tests
(tests/unit/editor/test_symmetry.py) and the engine test that checks PySCF names each one the
same way (tests/engine/test_editor_point_groups.py)."""

import math

AMMONIA = "N 0 0 0.1\nH 0.94 0 -0.27\nH -0.47 0.814 -0.27\nH -0.47 -0.814 -0.27"
# Methane with each coordinate moved by up to 4.5e-5 Å, the rounding noise of a file written
# with four decimals (the same fixture as tests/engine/test_engine_symmetry.py).
NOISY_METHANE = ("C 0.000000 0.000000 0.000000\nH 0.627603 0.627561 0.627589\n"
                 "H -0.627571 -0.627612 0.627566\nH -0.627595 0.627574 -0.627551\n"
                 "H 0.627560 -0.627598 -0.627625")
BENZENE = "\n".join(
    [f"C {1.39 * math.cos(k * math.pi / 3):.6f} {1.39 * math.sin(k * math.pi / 3):.6f} 0"
     for k in range(6)]
    + [f"H {2.47 * math.cos(k * math.pi / 3):.6f} {2.47 * math.sin(k * math.pi / 3):.6f} 0"
       for k in range(6)])
STRUCTURES = {
    "water": "O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692",
    "ammonia": AMMONIA,
    "noisy methane": NOISY_METHANE,
    "carbon dioxide": "C 0 0 0\nO 0 0 1.16\nO 0 0 -1.16",
    "hydrogen cyanide": "H 0 0 -1.06\nC 0 0 0\nN 0 0 1.15",
    "ethylene": "C 0 0 0.667\nC 0 0 -0.667\nH 0 0.923 1.238\nH 0 -0.923 1.238\n"
                "H 0 0.923 -1.238\nH 0 -0.923 -1.238",
    "sulfur hexafluoride": "S 0 0 0\nF 1.56 0 0\nF -1.56 0 0\nF 0 1.56 0\nF 0 -1.56 0\n"
                           "F 0 0 1.56\nF 0 0 -1.56",
    "hydrogen peroxide": "O 0.7 0 0\nO -0.7 0 0\nH 0.9 0.9 0.3\nH -0.9 -0.9 0.3",
    "bromochlorofluoromethane": "C 0 0 0\nH 0.63 0.63 0.63\nF -0.78 -0.78 0.78\n"
                                "Cl -1.02 1.02 -1.02\nBr 1.11 -1.11 -1.11",
    "benzene": BENZENE,
}

# The point group and rotational symmetry number of each structure within 0.01 bohr.
GROUPS = {
    "water": ("C2v", 2), "ammonia": ("C3v", 3), "noisy methane": ("Td", 12),
    "carbon dioxide": ("Dooh", 2), "hydrogen cyanide": ("Coov", 1), "ethylene": ("D2h", 4),
    "sulfur hexafluoride": ("Oh", 24), "hydrogen peroxide": ("C2", 2),
    "bromochlorofluoromethane": ("C1", 1), "benzene": ("D6h", 12),
}
