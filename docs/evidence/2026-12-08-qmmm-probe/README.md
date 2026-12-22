# QM/MM engine probe

`probe.py` checks the behaviours of the pinned engine (PySCF 2.15.1, GPU4PySCF 1.9.2) that the QM/MM design relies on (QM/MM plan, Task 2). It ran on 2026-12-22 in the gpu-full engine-test image built from branch `qmmm` (`qcw-engine-test:qmmm`).

## CPU checks (`probe-output-cpu.txt`)

- **1.** `pyscf.qmmm.mm_charge` wraps PySCF's `dft3c` object for r2SCAN-3c: a single distant charge of 0 changes the energy by 1.85e-13 hartree, and `scf_summary` keeps the dispersion and gCP terms.
- **4.** `dft.RKS(mol, xc="pbe0-d3zero")` is accepted, and its dispersion energy for water (-4.65e-6 hartree in def2-SVP) differs from PBE0-D3(BJ)'s (-2.77e-4 hartree).
- **5.** HF/6-31G* water with Psi4 `tests/extern1`'s three TIP3P charges (commit `f2492db1`) gives -76.0194110539 hartree, 1.75e-7 hartree from Psi4's -76.0194112285529968, when it uses Psi4's settings: 6-31G* with Cartesian d functions (the basis file's `cartesian` header) and density fitting with cc-pVDZ-JKFIT, which `psi4/driver/qcdb/basislistother.py` at that commit names as the fitting basis of 6-31G* (`basis_631gs.add_jkfit('cc-pvdz-jkfit')`). Without density fitting the energy is 2.56e-5 hartree away, so validation tier Q0 must use the fitting basis.

## GPU checks

Items 2, 3, 6, 7 and 8 need the GPU and run with `python docs/evidence/2026-12-08-qmmm-probe/probe.py` in the same image under the shared GPU lock. They had not run when this README was written, because another worktree held the GPU lock; the engine tests `tests/engine/test_engine_qmmm_qm.py` cover item 3 on the CPU (the gradient on the charges matches finite differences to 1e-5 hartree/bohr) and item 2's CPU-against-GPU comparison (`test_embedded_energy_on_gpu_matches_cpu`).
