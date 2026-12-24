"""For each C2v and D2h molecule of tier B: label CAM-B3LYP/def2-SVPD states on the GPU, pair them
with QUESTDB's valence states under the identity frame and under each relabelling of the B
representations, and print the mean absolute deviation and unmatched count for each.

The output in label-frames.txt was produced at commit 7c7b724, when state_irrep named states in
the frame of the input coordinates; since then it names them in Mulliken's frame, so a rerun
measures each relabelling from that frame instead (mulliken-frames.py compares the two).

Run in the engine-test image with the GPU, the repository's src mounted at /src and an extract of
QUESTDB at commit dc2ce7b5b26f9763c808cd06d7abd3de06974b6f (data/json/MAIN, geometries/xyz)
mounted at /q: python label-frames.py [molecule ids]."""
import itertools
import sys
import time
import tomllib

import numpy as np

sys.path.insert(0, "/src")
from pyscf import gto  # noqa: E402

from qchem_workbench.core.result import ExcitedState  # noqa: E402
from qchem_workbench.runner.excited import orbital_pairs  # noqa: E402
from qchem_workbench.validation.quest import match_quest, read_quest  # noqa: E402
from qchem_workbench.validation.symmetry_labels import state_irrep  # noqa: E402
from qchem_workbench.validation.uvvis import b_left_out  # noqa: E402

EV = 27.211386245988
data = tomllib.loads(open("/src/qchem_workbench/validation/data/uvvis_quest.toml", encoding="utf-8").read())
only = set(sys.argv[1:])


def tn(x):
    return np.asarray(x.get() if hasattr(x, "get") else x)


def states_for(mol, singlet):
    from gpu4pyscf.dft import rks
    mf = rks.RKS(mol, xc="camb3lyp")
    mf.grids.level = 3
    mf.conv_tol = 1e-9
    mf.kernel()
    td = mf.TDA()
    td.singlet = singlet
    td.nstates = 14
    td.kernel()
    e = tn(td.e)
    xy = [(tn(x), None) for x, y in td.xy]
    pairs = orbital_pairs(xy, tn(mf.mo_occ))
    out = []
    for k in np.argsort(e):
        try:
            label = state_irrep(mol, mf.mo_coeff, pairs[k][0])
        except ValueError:
            label = None
        out.append(ExcitedState(index=len(out) + 1, spin="singlet" if singlet else "triplet",
                                energy_ev=float(e[k] * EV), energy_hartree=float(e[k]),
                                wavelength_nm=1239.84 / float(e[k] * EV), oscillator_strength=0,
                                transition_dipole_au=(0, 0, 0), pairs=tuple(pairs[k]),
                                converged=True, symmetry=label))
    return out


def relabelled(states, mapping):
    return [s.model_copy(update={"symmetry": mapping.get(s.symmetry, s.symmetry) if s.symmetry else None})
            for s in states]


def maps(group):
    if group == "C2v":
        return {"identity": {}, "B1<->B2": {"B1": "B2", "B2": "B1"}}
    out = {}
    for perm in itertools.permutations(("B1", "B2", "B3")):
        m = {}
        for a, b in zip(("B1", "B2", "B3"), perm):
            for p in ("g", "u"):
                m[a + p] = b + p
        out["identity" if perm == ("B1", "B2", "B3") else "->".join(perm)] = m
    return out


for m in data["molecule"]:
    if m["group"] not in ("C2v", "D2h") or (only and m["id"] not in only):
        continue
    t0 = time.time()
    xyzname = m["xyz"].split("/")[-1]
    lines = open(f"/q/geometries/xyz/{xyzname}").read().splitlines()
    atoms = "\n".join(lines[2:2 + int(lines[0])])
    mol = gto.M(atom=atoms, basis="def2-svpd", symmetry=True, verbose=0, charge=m.get("charge", 0))
    refs = [s for s in read_quest(open(f"/q/data/json/MAIN/{m['json'].split('/')[-1]}", encoding="utf-8").read())
            if not b_left_out(s)]
    computed = states_for(mol, True) + states_for(mol, False)
    scores = []
    for name, mapping in maps(m["group"]).items():
        matches = match_quest(relabelled(computed, mapping), refs)
        valence = [x for x in matches if x.reference.nature == "V"]
        devs = [abs(x.computed.energy_ev - x.reference.tbe_ev) for x in valence if x.computed]
        mad = sum(devs) / len(devs) if devs else float("nan")
        scores.append((name, mad, sum(x.computed is None for x in valence), len(valence)))
    best = min(scores, key=lambda s: (s[2], s[1]))
    flag = "" if best[0] == "identity" else "   <-- another frame fits better"
    print(m["id"], m["group"], " ".join(f"{n}: MAD {mad:.2f} unmatched {u}/{v}" for n, mad, u, v in scores),
          f"({time.time() - t0:.0f} s){flag}", flush=True)
