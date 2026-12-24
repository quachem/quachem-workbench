# QM/MM engine probe

`probe.py` checks the behaviours of the pinned engine (PySCF 2.15.1, GPU4PySCF 1.9.2) that the QM/MM design relies on (QM/MM plan, Task 2). It ran on 2026-12-22 in the gpu-full engine-test image built from branch `qmmm` (`qcw-engine-test:qmmm`).

## CPU checks (`probe-output-cpu.txt`)

The file holds the run on a Slurm cluster's CPU node on 2026-12-23; an earlier local run gave the same values. The CPU timing of items 6 and 7 is still to run.

- **1.** `pyscf.qmmm.mm_charge` wraps PySCF's `dft3c` object for r2SCAN-3c: a single distant charge of 0 changes the energy by 1e-13 hartree, and `scf_summary` keeps the dispersion and gCP terms.
- **4.** `dft.RKS(mol, xc="pbe0-d3zero")` is accepted, and its dispersion energy for water (-4.65e-6 hartree in def2-SVP) differs from PBE0-D3(BJ)'s (-2.77e-4 hartree).
- **5.** HF/6-31G* water with Psi4 `tests/extern1`'s three TIP3P charges (commit `f2492db1`) gives -76.0194110539 hartree, 1.75e-7 hartree from Psi4's -76.0194112285529968, when it uses Psi4's settings: 6-31G* with Cartesian d functions (the basis file's `cartesian` header) and density fitting with cc-pVDZ-JKFIT, which `psi4/driver/qcdb/basislistother.py` at that commit names as the fitting basis of 6-31G* (`basis_631gs.add_jkfit('cc-pvdz-jkfit')`). Without density fitting the energy is 2.56e-5 hartree away, so validation tier Q0 must use the fitting basis.

## GPU checks (`probe-output-gpu.txt`)

These ran on 2026-12-23 on an RTX 3070 with `probe.py gpu`, in `qcw-engine-test:qmmm` with the branch sources mounted, 2 CPU threads and CuPy's memory capped at half the card.

- **2.** `gpu4pyscf.qmmm.mm_charge` wraps the ωB97X-3c GPU object, and its energy for water with Psi4 extern1's three TIP3P charges matches the CPU to 2.07e-12 hartree.
- **3.** The gradient on the point charges, `grad_hcore_mm(dm) + grad_nuc_mm()`, matches central differences (1e-4 bohr) to 5.8e-10 hartree/bohr on the CPU and 3.1e-10 hartree/bohr on the GPU.
- **6 and 7.** A 60-atom quantum region (20 waters, ωB97X-3c) with 5,000 point charges 8 Å or more away took 586 s for the SCF, the gradient and the charge gradient on the GPU, and with 20,000 charges 1,142 s; CuPy's memory pool held 0.37 and 0.40 GiB. The cost grows with the number of charges, so a 20,000-atom system costs about twice as much per step as a 5,000-atom one on this card.
- **8, metals.** An open-shell zinc(I) doublet, [Zn(H2O)]+, converged on both devices, and the energies agree to 3.3e-11 hartree with ωB97X-3c and 2.2e-10 hartree with PBE0-D3(BJ)/def2-SVP; the charge gradients agree to 6e-8 hartree/bohr. A high-spin iron(II) quintet, [Fe(H2O)]2+, converged on neither device with the default SCF settings (100 cycles); the unconverged energies differ by 1.5e-2 hartree with ωB97X-3c and 2.5e-3 hartree with PBE0-D3(BJ). The workbench therefore warns about a high-spin transition metal in the quantum region (core/qmmm.py, `open_shell_metal_note`) and fails such a job plainly when its SCF does not converge; it does not change the SCF settings without evidence that a change converges these states.

The runner and `probe.py` pass an unrestricted SCF's total density to `grad_hcore_mm`, which takes one density matrix.

## Engine tests on a cluster's CPUs

On 2026-12-23 the QM/MM engine test files (`test_engine_qmmm_mm.py`, `_qm.py`, `_total.py`, `_optimise.py`, `_run_bundle.py` and `test_engine_prepare_protein.py`) passed, 37 of 37, on a Slurm cluster's CPU nodes. The whole engine suite without the GPU tests passed 257 of 258 there; the one failure, `test_a_script_job_cannot_open_a_network_connection`, checks the engine container's `--network none`, which the cluster environment does not have. On the RTX 3070, `test_embedded_energy_on_gpu_matches_cpu` and the PBE0-D3(0) GPU test passed.
