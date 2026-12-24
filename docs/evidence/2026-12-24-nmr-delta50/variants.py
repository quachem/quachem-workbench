"""Tier C statistics under the corrections made after the first results, from a runs folder.

    python docs/evidence/2026-12-24-nmr-delta50/variants.py RUNS > variants.md

Versions: "first" as first gathered (no geometry rules: the amide and alkene methyls and the vinyl
hydrogens labelled by the SMILES order or by shielding order, every compound from its lowest
MMFF conformer); "labels" with the geometry rules for labels only; "final" with every rule (the
corrected conformers of N-methylpiperidine and nitroethane); and "final, DMF as in the SI" with
DMF's methyls labelled by the SI coordinates instead of the NOE assignment. A version whose jobs
have not all run lists the compounds it leaves out.
"""

import sys
from dataclasses import replace

from qchem_workbench.validation.batch import BatchRunner
from qchem_workbench.validation.delta50 import (
    WORKSTATION_LEVELS,
    CisRule,
    load_delta50,
    run_nmr_c,
)


def versions(compounds):
    dmf_si = (CisRule(5, 4, 2, (1, 3)),)
    yield "first", [replace(c, cis=(), cis_h=(), conformer=()) for c in compounds]
    yield "labels", [replace(c, conformer=()) for c in compounds]
    yield "final", compounds
    yield "final, DMF as in the SI", [replace(c, cis=dmf_si) if c.id == "n-n-dimethylformamide"
                                      else c for c in compounds]


def main(runs: str) -> None:
    compounds = load_delta50()
    print("| Version | Level | Nucleus | n | LOO RMSD | LOO MAE | LOO largest | Left out |")
    print("|---|---|---|---|---|---|---|---|")
    for name, chosen in versions(compounds):
        section = run_nmr_c(BatchRunner(runs).run, chosen, WORKSTATION_LEVELS)
        left = sorted({x["compound"] for x in section["left_out"]})
        for r in section["rows"]:
            if "problem" in r:
                continue
            print(f"| {name} | {r['level']} | {r['nucleus']} | {r['n']} | "
                  f"{r['loo_rmsd_ppm']:.3f} | {r['loo_mae_ppm']:.3f} | {r['loo_max_abs_ppm']:.2f} "
                  f"| {', '.join(left) or 'none'} |")


if __name__ == "__main__":
    main(sys.argv[1])
