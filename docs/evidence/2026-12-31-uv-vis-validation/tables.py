"""Prints the tier B and tier C tables of README.md from the CSV files beside this script."""

import csv
from pathlib import Path

HERE = Path(__file__).parent


def rows(name):
    return list(csv.DictReader((HERE / name).open(encoding="utf-8")))


def stats(deviations):
    n = len(deviations)
    return (n, sum(deviations) / n, sum(map(abs, deviations)) / n,
            (sum(d * d for d in deviations) / n) ** 0.5)


b = [r for r in rows("tier-b-states.csv") if r["safe"] == "yes"]
for method in dict.fromkeys(r["method"] for r in b):
    for kind in ("valence singlets", "valence triplets", "Rydberg"):
        d = [float(r["deviation_ev"]) for r in b if (r["method"], r["kind"]) == (method, kind)]
        print("B {:10} {:17} n {:3}  MSD {:+.3f}  MAD {:.3f}  RMSD {:.3f}".format(
            method, kind, *stats(d)))
for phase in ("gas", "pcm"):
    d = [float(r[f"{phase}_deviation_ev"]) for r in rows("tier-c.csv")]
    print("C {:28} n {:3}  MSD {:+.3f}  MAD {:.3f}  RMSD {:.3f}".format(phase, *stats(d)))
