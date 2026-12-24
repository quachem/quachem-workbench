"""For each C2v and D2h molecule of tier B: the relabelling of the B representations that takes a
label from the frame of QUESTDB's coordinates to the frame of Mulliken's convention
(validation/symmetry_labels.py, mulliken_axes), set beside the relabelling the TDDFT probe in
label-frames.txt fitted best. The rule needs only the structure; the probe is the check.

Each line also says which rule fixes the frame. Mulliken's recommendations 5a and 5b fix the frame
of a planar molecule and were not chosen with the probe in view. The workbench's rule for a
nonplanar molecule (the symmetry plane with the most non-hydrogen atoms, then the most bonds) was
written after the probe had shown the frames of diazirine and difluorodiazirine, so the summary
counts agreement for nonplanar molecules apart from agreement for planar ones.

Run in the engine-test image (no GPU needed) with the repository's src mounted at /src, this
folder at /e and QUESTDB's geometries/xyz at commit dc2ce7b5b26f9763c808cd06d7abd3de06974b6f
mounted at /q/geometries/xyz: python /e/mulliken-frames.py."""
import re
import sys
import tomllib

import numpy as np

sys.path.insert(0, "/src")
from pyscf import gto  # noqa: E402

from qchem_workbench.validation.symmetry_labels import mulliken_axes, relabel  # noqa: E402

data = tomllib.loads(open("/src/qchem_workbench/validation/data/uvvis_quest.toml",
                          encoding="utf-8").read())


def coordinate_axes(mol):
    """For each of PySCF's axes, the axis of the input coordinates it lies along."""
    rows = np.abs(np.asarray(mol._symm_axes, dtype=float))
    axes = tuple(int(i) for i in np.argmax(rows, axis=1))
    assert np.allclose(rows.max(axis=1), 1.0, atol=1e-6) and sorted(axes) == [0, 1, 2]
    return axes


def map_name(group, coordinates, mulliken):
    """The relabelling from the coordinates' frame to Mulliken's, named as label-frames.py
    names it."""
    names = ("B1", "B2") if group == "C2v" else ("B1u", "B2u", "B3u")
    to = {relabel(p, group, coordinates): relabel(p, group, mulliken) for p in names}
    if group == "C2v":
        return "identity" if to["B1"] == "B1" else "B1<->B2"
    image = tuple(to[n][:2] for n in names)
    return "identity" if image == ("B1", "B2", "B3") else "->".join(image)


probe = {}
for line in open("/e/label-frames.txt", encoding="utf-8"):
    if line.startswith("#") or not line.strip():
        continue
    scores = re.findall(r"(\S+): MAD (\S+) unmatched (\d+)/(\d+)", line)
    if not scores or scores[0][1] == "nan":
        probe[line.split()[0]] = None
        continue
    keyed = [((int(u), round(float(mad), 2)), name) for name, mad, u, _ in scores]
    best = min(k for k, _ in keyed)
    probe[line.split()[0]] = sorted(name for k, name in keyed if k == best)

ON_PLANE_BOHR = 1e-3
agree = {"planar": 0, "nonplanar": 0}
checked = {"planar": 0, "nonplanar": 0}
for m in data["molecule"]:
    if m["group"] not in ("C2v", "D2h"):
        continue
    lines = open(f"/q/geometries/xyz/{m['xyz'].split('/')[-1]}").read().splitlines()
    atoms = "\n".join(lines[2:2 + int(lines[0])])
    mol = gto.M(atom=atoms, basis="sto-3g", symmetry=True, verbose=0, charge=m.get("charge", 0))
    coords = (mol.atom_coords() - mol._symm_orig) @ np.asarray(mol._symm_axes).T
    shape = ("planar" if any(np.all(np.abs(coords[:, k]) < ON_PLANE_BOHR) for k in range(3))
             else "nonplanar")
    source = "Mulliken 5a" if m["group"] == "C2v" else "Mulliken 5b"
    if shape == "nonplanar":
        source = "workbench nonplanar rule" + ("" if m["group"] == "C2v" else " and Mulliken 5b")
    try:
        rule = map_name(m["group"], coordinate_axes(mol), mulliken_axes(mol))
    except ValueError as e:
        rule = f"not fixed ({e})"
    best = probe.get(m["id"])
    if rule.startswith("not fixed"):
        verdict = "tier B leaves it out"
    elif best is None:
        verdict = "the probe has no valence state to check"
    elif len(best) > 1 and len(best) == (2 if m["group"] == "C2v" else 6):
        verdict = "the probe fits every frame equally"
    else:
        checked[shape] += 1
        agree[shape] += rule in best
        verdict = "agrees with the probe" if rule in best else "differs from the probe"
    print(f"{m['id']} {m['group']} {shape} ({source}): rule {rule}; "
          f"probe best {' or '.join(best or ['n/a'])}; {verdict}", flush=True)
print(f"# Of the molecules whose frame the rule fixes and the probe can tell apart, the rule "
      f"agrees with the probe for {agree['planar']} of {checked['planar']} planar molecules, "
      f"whose frame Mulliken's recommendations fix independently of the probe, and for "
      f"{agree['nonplanar']} of {checked['nonplanar']} nonplanar molecules, whose frame the "
      f"workbench rule fixes; that rule was written after the probe, so those agreements show "
      f"consistency and are not independent checks.")
