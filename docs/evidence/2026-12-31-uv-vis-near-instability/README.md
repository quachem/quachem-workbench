# UV-Vis: a missing lowest state near an instability, and repeated states in labelled jobs (31 December 2026)

Two faults of the UV-Vis step, found while checking validation tier B. Both are fixed in 0.10.1. All runs used PySCF 2.15.1 on a university cluster, on 4 CPU cores, with def2-TZVP and exact Coulomb and exchange unless a line says otherwise.

## A missing lowest state

Nitrosomethane, PBE0 triplets, full TDDFT. The job completed with the lowest state at 4.476 eV, and it gave no warning.

- The projected A + B has one negative eigenvalue, about -7e-6 hartree, in a trial space that is orthonormal to about 1e-6. The ground state is therefore just unstable toward triplet excitations.
- The step ignored negative eigenvalues above -1e-5 hartree as rounding error of a dependent trial space, and left out the state that belongs to this one.
- With density fitting, plain PySCF gives the lowest eigenvalue of A + B as +5e-6 hartree and the lowest triplet at 0.014 eV. TDA gives 0.752 eV. The molecule is at the edge of stability for this method.
- The limit is now -1e-7 hartree. The job ends with `ground_state_unstable` and suggests TDA.

Versions 0.9.0 to 0.10.0 have the wide limit. It applies to full TDDFT and TDHF, for singlets and triplets, on the CPU and the GPU. TDA jobs do not use it.

## Repeated states

Diazirine, CAM-B3LYP triplets, with the state labels that only validation jobs ask for. The job listed 2.988, 4.114, 5.663 and 8.231 eV three times each and 6.569 eV four times.

- With symmetry labels, PySCF solves each irreducible representation apart. The coordinates of diazirine are asymmetric in the last digit, and vectors of different representations lost their orthogonality during the solve: the largest overlap was 7e-5 after 41 subspace solves, 0.1 after 81 and 1 after 146.
- Without the labels, the same job converges in 33 solves for 11 states and lists each state once: 2.988, 4.114, 5.663, 6.569, 8.231, 8.851, 8.907 and 9.477 eV.
- The step now runs the TD calculation without the labels, as every other job does, and labels the states afterwards. GPU4PySCF never used the labels.
- A search of 1,971 saved results found repeated states of one symmetry in this result only. 498 of them have no labels, so the search could not judge those.

## Reruns with the fix

The 12 tier B jobs that had completed with the wide limit ran again:

- Nitrosomethane PBE0 ends with `ground_state_unstable`.
- Diazirine CAM-B3LYP lists each state once.
- The other ten give the same energies to 1e-4 eV. None of the 11 completed jobs needed a retry; five needed one or two before.

The engine tests `test_engine_state_labels.py`, `test_engine_excited_stability.py` and `test_engine_excited.py` pass on the CPU (40 tests). `trace.py` prints each subspace solve of a job's bundle.
