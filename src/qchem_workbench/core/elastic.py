"""The elastic constants of a crystal from the stress of strained cells: which constants the
crystal's symmetry leaves independent, which strain components are enough to find them, the
least-squares fit, the averages for a polycrystal and the test of mechanical stability
(docs/superpowers/specs/2027-01-01-elastic-constants-design.md).

Conventions:

- Voigt components 1 to 6 are xx, yy, zz, yz, xz and xy.
- The stress is the one the job runner records, (1/V) dE/dε with V the strained cell's volume
  (runner/periodic/forces.py; pyscf/pbc/grad/rks_stress.py of PySCF 2.15.1, which cites Doll,
  Mol. Phys. 2010, 108, 223). It is positive when the cell wants to shrink, so a stretched
  crystal has a positive stress and a stable one positive C11.
- A strain is a symmetric tensor ε, and the cell vectors and atoms are multiplied by 1 + ε. A
  shear strain of 1% has ε_yz = ε_zy = 0.01. The Voigt strain counts both, e4 = 2 ε_yz, while the
  Voigt stress is the tensor component itself, σ4 = σ_yz. So σ_i = Σ_j C_ij e_j, and in a cubic
  crystal σ_yz = 2 C44 ε_yz.
- The matrix is in the axes of spglib's conventional cell: x along a, and z perpendicular to a and
  b.

The job runner does not import this module, so a change here leaves the engine image valid."""

import itertools
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

VOIGT = ((0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1))
VOIGT_NAMES = ("xx", "yy", "zz", "yz", "xz", "xy")
# The 21 entries on and above the diagonal, row by row, which is the order in which the
# independent constants are chosen: C11, C12 and so on.
ENTRIES = tuple((i, j) for i in range(6) for j in range(i, 6))
# Three different strains fix a straight line, a curvature and the stress at zero strain.
MIN_STRAINS = 3
_RANK_TOLERANCE = 1e-6


def crystal_system(space_group_number: int) -> str:
    for last, name in ((2, "triclinic"), (15, "monoclinic"), (74, "orthorhombic"),
                       (142, "tetragonal"), (167, "trigonal"), (194, "hexagonal")):
        if space_group_number <= last:
            return name
    return "cubic"


@dataclass(frozen=True)
class Symmetry:
    """A crystal's space group, its conventional cell (rows, in Å) in the standard axes, the
    rotation from the crystal's own Cartesian axes to those, and the rotations of its point group
    in the standard axes. Elastic constants do not change under inversion, so each rotation
    stands for its product with the inversion too."""

    symbol: str
    number: int
    conventional_lattice: np.ndarray
    axes: np.ndarray
    rotations: np.ndarray


def symmetry_of(lattice, fractional, numbers, symprec: float) -> Symmetry:
    """The symmetry from spglib. The rotations are those of the space group's standard setting,
    so a supercell has the symmetry of its crystal. Raises ValueError when spglib finds none."""
    import spglib
    import spglib.error

    # spglib's documented new behaviour, as the editor sets it: errors are raised.
    spglib.error.OLD_ERROR_HANDLING = False
    try:
        found = spglib.get_symmetry_dataset((lattice, fractional, numbers), symprec=symprec)
        whole = spglib.get_symmetry_from_database(found.hall_number)["rotations"]
    except spglib.SpglibError as exc:
        raise ValueError(f"spglib found no symmetry: {exc}") from exc
    columns = np.array(found.std_lattice, float).T
    inverse = np.linalg.inv(columns)
    rotations: list[np.ndarray] = []
    for w in whole:
        r = columns @ w @ inverse
        r = r * np.sign(np.linalg.det(r))
        if not any(np.allclose(r, known, atol=1e-6) for known in rotations):
            rotations.append(r)
    return Symmetry(symbol=found.international, number=int(found.number),
                    conventional_lattice=columns.T,
                    axes=np.array(found.std_rotation_matrix, float),
                    rotations=np.array(rotations))


def to_voigt(stress) -> np.ndarray:
    """The six Voigt components of a symmetric stress tensor."""
    s = np.asarray(stress, float)
    return np.array([(s[i, j] + s[j, i]) / 2 for i, j in VOIGT])


def strain_tensor(component: int, strain: float) -> np.ndarray:
    """ε with one component (1 to 6, Voigt) equal to `strain`; a shear fills both of its places."""
    i, j = VOIGT[component - 1]
    found = np.zeros((3, 3))
    found[i, j] = found[j, i] = strain
    return found


def voigt_strain(component: int, strain: float) -> np.ndarray:
    """The Voigt strain of strain_tensor: a shear component counts twice."""
    found = np.zeros(6)
    found[component - 1] = strain if component <= 3 else 2 * strain
    return found


def _stress_rotation(r: np.ndarray) -> np.ndarray:
    """The 6 × 6 matrix M that rotates a Voigt stress; the constants rotate as M C Mᵀ."""
    return np.array([to_voigt(r @ strain_tensor(k, 1.0) @ r.T) for k in range(1, 7)]).T


@dataclass(frozen=True)
class IndependentConstants:
    """The constants that the symmetry leaves independent, as entries (row, column) counted from
    0, and one 6 × 6 matrix for each: the elastic matrix is the sum of the constants times their
    matrices."""

    entries: tuple[tuple[int, int], ...]
    matrices: np.ndarray

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(f"C{i + 1}{j + 1}" for i, j in self.entries)

    def matrix(self, values) -> np.ndarray:
        return np.tensordot(np.asarray(values, float), self.matrices, axes=1)


def independent_constants(rotations) -> IndependentConstants:
    """Average a general symmetric 6 × 6 matrix over the rotations. What the average leaves is
    what the symmetry allows, and the first entries that vary on their own name the constants."""
    turns = [_stress_rotation(np.asarray(r, float)) for r in rotations]
    average = np.empty((21, 21))
    for k, (i, j) in enumerate(ENTRIES):
        unit = np.zeros((6, 6))
        unit[i, j] = unit[j, i] = 1.0
        mean = sum(m @ unit @ m.T for m in turns) / len(turns)
        average[:, k] = [mean[p] for p in ENTRIES]
    count = round(float(np.trace(average)))
    u = np.linalg.svd(average)[0][:, :count]
    chosen: list[int] = []
    for k in range(21):
        if np.linalg.matrix_rank(u[[*chosen, k]], tol=_RANK_TOLERANCE) > len(chosen):
            chosen.append(k)
    weights = u @ np.linalg.inv(u[chosen])
    weights[abs(weights) < 1e-9] = 0.0
    matrices = np.zeros((count, 6, 6))
    for row, (i, j) in zip(weights, ENTRIES, strict=True):
        matrices[:, i, j] = matrices[:, j, i] = row
    return IndependentConstants(tuple(ENTRIES[k] for k in chosen), matrices)


def strain_components(constants: IndependentConstants) -> tuple[int, ...]:
    """The fewest strain components (1 to 6) whose stresses fix every independent constant; of
    several such sets, the one with the lowest numbers."""
    count = len(constants.entries)
    for size in range(1, 7):
        for chosen in itertools.combinations(range(6), size):
            seen = constants.matrices[:, :, chosen].reshape(count, -1)
            if np.linalg.matrix_rank(seen, tol=_RANK_TOLERANCE) == count:
                return tuple(k + 1 for k in chosen)
    raise AssertionError("six strain components fix every constant")


@dataclass(frozen=True)
class ElasticFit:
    values: np.ndarray  # the independent constants, GPa
    standard_errors: np.ndarray  # of each, from the residuals
    matrix: np.ndarray  # 6 × 6, GPa
    starting_stress: np.ndarray  # Voigt, GPa, at zero strain
    residuals: np.ndarray  # one row of six for each strained cell, GPa

    @property
    def rms_residual(self) -> float:
        return float(np.sqrt(np.mean(self.residuals**2)))


def fit_constants(constants: IndependentConstants, strains: Sequence[tuple[int, float]],
                  stresses) -> ElasticFit:
    """The least-squares fit of Voigt stresses in GPa, one row for each strained cell given as
    (component, strain). It follows Le Page and Saxe, Phys. Rev. B 2002, 65, 104104: every stress
    at once, for the independent constants.

    The stress at zero strain is a free value, the same for every cell. Each strained component
    also has a free term in the square of the strain. With equal strains of both signs that term
    leaves the constants as they are; it keeps the crystal's anharmonicity out of the stress at
    zero strain, and out of the constants when a strain is missing. Raises ValueError with fewer
    than three strains of a component, or when the components do not fix every constant."""
    found = np.asarray(stresses, float).reshape(-1, 6)
    if len(found) != len(strains):
        raise ValueError("the fit needs one stress for each strained cell")
    components = sorted({c for c, _ in strains})
    for c in components:
        if len({e for k, e in strains if k == c}) < MIN_STRAINS:
            raise ValueError(f"component {c} needs at least {MIN_STRAINS} different strains")
    count = len(constants.entries)
    scale = max(abs(e) for _, e in strains)
    design = np.zeros((len(strains), 6, count + 6 + 6 * len(components)))
    for row, (c, strain) in zip(design, strains, strict=True):
        row[:, :count] = (constants.matrices @ voigt_strain(c, strain / scale)).T
        row[:, count:count + 6] = np.eye(6)
        start = count + 6 + 6 * components.index(c)
        row[:, start:start + 6] = np.eye(6) * (strain / scale) ** 2
    a = design.reshape(-1, design.shape[2])
    if np.linalg.matrix_rank(a) < a.shape[1]:
        raise ValueError("these strains do not fix every elastic constant")
    solution = np.linalg.lstsq(a, found.ravel(), rcond=None)[0]
    residuals = (found.ravel() - a @ solution).reshape(-1, 6)
    variance = float((residuals**2).sum()) / (a.shape[0] - a.shape[1])
    errors = np.sqrt(variance * np.diag(np.linalg.inv(a.T @ a))[:count]) / scale
    values = solution[:count] / scale
    return ElasticFit(values=values, standard_errors=errors, matrix=constants.matrix(values),
                      starting_stress=solution[count:count + 6], residuals=residuals)


def constants_at(constants: IndependentConstants, strains: Sequence[tuple[int, float]], stresses,
                 size: float) -> np.ndarray | None:
    """The independent constants from the cells strained by +size and -size alone, or None when
    one of those cells is missing."""
    rows = {(c, round(e, 9)): np.asarray(s, float)
            for (c, e), s in zip(strains, stresses, strict=True)}
    a, b = [], []
    for c in sorted({c for c, _ in strains}):
        plus, minus = rows.get((c, round(size, 9))), rows.get((c, round(-size, 9)))
        if plus is None or minus is None:
            return None
        a.append((constants.matrices @ voigt_strain(c, 1.0)).T)
        b.append((plus - minus) / (2 * size))
    return np.linalg.lstsq(np.concatenate(a), np.concatenate(b), rcond=None)[0]


@dataclass(frozen=True)
class Moduli:
    """The bulk and shear moduli of a polycrystal in GPa, and from Hill's values Young's modulus
    and Poisson's ratio."""

    bulk_voigt: float
    bulk_reuss: float
    bulk_hill: float
    shear_voigt: float
    shear_reuss: float
    shear_hill: float
    young: float
    poisson: float


def eigenvalues(matrix) -> np.ndarray:
    """The eigenvalues of the elastic matrix, smallest first. A crystal is mechanically stable
    when every one is positive (Mouhat and Coudert, Phys. Rev. B 2014, 90, 224104)."""
    return np.linalg.eigvalsh(np.asarray(matrix, float))


def polycrystal_moduli(matrix) -> Moduli:
    """Hill, Proc. Phys. Soc. A 1952, 65, 349: Voigt's average assumes the same strain in every
    grain, Reuss's the same stress, and Hill's is their mean. The matrix must be that of a stable
    crystal."""
    c = np.asarray(matrix, float)
    s = np.linalg.inv(c)

    def sums(m) -> tuple[float, float, float]:
        return (m[0, 0] + m[1, 1] + m[2, 2], m[0, 1] + m[0, 2] + m[1, 2],
                m[3, 3] + m[4, 4] + m[5, 5])

    (c_on, c_off, c_shear), (s_on, s_off, s_shear) = sums(c), sums(s)
    kv, gv = (c_on + 2 * c_off) / 9, (c_on - c_off + 3 * c_shear) / 15
    kr, gr = 1 / (s_on + 2 * s_off), 15 / (4 * (s_on - s_off) + 3 * s_shear)
    k, g = (kv + kr) / 2, (gv + gr) / 2
    return Moduli(*(float(x) for x in (
        kv, kr, k, gv, gr, g, 9 * k * g / (3 * k + g), (3 * k - 2 * g) / (2 * (3 * k + g)))))
