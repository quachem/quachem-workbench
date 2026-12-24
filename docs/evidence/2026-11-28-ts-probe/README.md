# Transition-state routes probe

Run on 2026-12-23 in the engine-test image `sha256:72d669417f0ec2d997a9a2a7c8c1467f012cd4d1373300026ccd7778ef88bb46` (PySCF 2.15.1, GPU4PySCF 1.9.2, geomeTRIC 1.1.1) on an NVIDIA GeForce RTX 3070 (8 GB, driver 610.88), with `bash scripts/ts-probe.sh`. HF/def2-SVP, SCF `conv_tol` 1e-9. This is a probe, not a validation run. The output is `probe-gpu.txt`.

- **(a) Hessian file.** A search from the guess of 2026-11-27 with a Hessian file converged in 6 evaluations to −92.72140066 hartree ("converged=True evaluations=6"). PySCF's `kernel` passes the file through `_make_hessian`, which computes the Hessian again and overwrites the file, so the workbench calls `run_optimizer` with `PySCFEngine` itself (`runner/geometric_call.py`).
- **(b) IRC path.** `run_optimizer` returned a geomeTRIC `Molecule` of 50 frames. Its energies run from the forward end (HNC, −92.7858172) through the saddle point (−92.7214007) to the backward end (HCN, −92.8013888): geomeTRIC reverses the forward path when it turns to the backward direction.
- **(c) Thermochemistry and modes.** `thermo.thermo` gave the same zero-point energy with the imaginary mode in its input as without it (0.0117770 hartree), so PySCF leaves imaginary modes out itself; the workbench passes only the real modes either way. `norm_mode` has shape (modes, atoms, 3) and is not normalised (norms 0.92, 0.29 and 0.97).
- **(d) Constraints.** A `$set` distance, angle and dihedral reached 1.05000 Å, 95.00000° and 150.00000° (the first run of this probe printed −30° for the dihedral because of a sign error in its own measuring function, fixed before this run).
- **(e) NEB.** geomeTRIC's `ElasticBand` and `OptimizeChain` run with PySCF's engine, but a 7-image chain from HCN to HNC did not converge in 50 cycles (853 s): its highest image was at −92.6225 hartree, 0.1 hartree above the saddle point, so it gives no usable guess. The workbench does not offer interpolation (docs/decisions.md, "Transition-state engine routes").
- **(f) GPU.** A search on the GPU from the same guess with `hessian=True` converged in 124 s.

`probe-cpu` runs of the same script before this one found the same values for (a) to (d).
