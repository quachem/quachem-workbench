# Decisions

This file records the decisions in force that a contributor could otherwise get wrong, with their reasons and sources. Superseded decisions and their history are in this file's git history. The licence notes are an engineering record, not legal advice.

## Licences

### Project licence: Apache-2.0

The workbench is under the Apache License 2.0, as PySCF and GPU4PySCF are. It carries a patent grant that institutional legal teams favour and lets computing centres deploy or fork the workbench without a copyleft review. A copyleft licence does not fit, because NVIDIA's terms forbid putting its components under an open-source licence. The wheel's licence expression is `Apache-2.0 AND LicenseRef-IUPAC-InChI-Trust-1.0`, because it ships the 2D sketcher (see "The 2D sketcher (Ketcher)").

### Dependency licences

Each licence was read from the project's repository or the package metadata (`docs/evidence/2026-11-23-licences`). Links name a commit or tag, so their text cannot change (`tests/invariants/test_decision_links.py`).

| Component | Licence and source | Obligations and notes |
|---|---|---|
| PySCF 2.15.1 | Apache-2.0, [LICENSE](https://github.com/pyscf/pyscf/blob/e0ab8634cdc3ef0aa7c04b1cd2e7cd61a933afc0/LICENSE) | Ship its NOTICE. Its wheels bundle libcint (Apache-2.0) and XCFun (MPL-2.0). |
| GPU4PySCF 1.9.2 | Apache-2.0, [LICENSE](https://github.com/pyscf/gpu4pyscf/blob/ae888c631c748b377b1ec583cc3a927f511c3710/LICENSE) | Needs exact CuPy and cuTENSOR pairings, which the lock pins. |
| gpu4pyscf-libxc-cuda12x 0.9.0 | Apache-2.0 (metadata); its Libxc 7.1.2 is MPL-2.0, [COPYING](https://gitlab.com/libxc/libxc/-/blob/7.1.2/COPYING) | The engine replaces its `libxc.so` with a patched build. |
| CuPy 13.4.1 | MIT, [LICENSE](https://github.com/cupy/cupy/blob/2f6285094a13335237864f09e074103af6a1053b/LICENSE) | |
| cuTENSOR and CUDA wheels | NVIDIA proprietary, [cuTENSOR](https://docs.nvidia.com/cuda/cutensor/latest/license.html), [CUDA EULA](https://docs.nvidia.com/cuda/eula/index.html) | Redistributable only unmodified inside an application, never under an open-source licence. |
| `nvidia/cuda` base image | NVIDIA Deep Learning Container License, [PDF](https://developer.download.nvidia.com/licenses/NVIDIA_Deep_Learning_Container_License.pdf) | A published image carries NVIDIA's terms. |
| geomeTRIC 1.1.1 | BSD 3-clause Non-AI License, [LICENSE](https://github.com/leeping/geomeTRIC/blob/30a7a809352be1ad26570e9ab47d9bc7cb9be90c/LICENSE) | Not OSI-approved. Clause 4 bars machine-learning training use and passes on to recipients. |
| pyscf-dispersion 1.7.0 (bundles dftd4, simple-dftd3, gCP) | Apache-2.0; the bundled libraries are LGPL-3.0 ([dftd4](https://github.com/dftd4/dftd4), [simple-dftd3](https://github.com/dftd3/simple-dftd3), [gcp](https://github.com/grimme-lab/gcp)) | Ship the LGPL text; the rebuildable image lets users replace them. |
| basis-set-exchange 0.12 | BSD-3-Clause, [repository](https://github.com/MolSSI-BSE/basis_set_exchange) | Requires Unidecode 1.4.0 (GPL-2.0-or-later, below). |
| pyscf-properties `4eee5a43` | Apache-2.0, [repository](https://github.com/pyscf/properties) | |
| numpy 2.2.6, scipy 1.18.1, h5py 3.16.0 | BSD-3-Clause, bundling OpenBLAS, LAPACK, HDF5, the GCC runtime (GPL-3.0 with the runtime exception) and libquadmath (LGPL-2.1-or-later) | Keep the bundled licence files. |
| Other engine packages | MIT, BSD-3-Clause, PSF-2.0, Apache-2.0 (argcomplete, trove-classifiers; regex adds CNRI-Python) or MPL-2.0 (pathspec, a build tool), from metadata | Keep argcomplete's NOTICE. |
| asyncssh 2.24.1 | EPL-2.0 OR GPL-2.0-or-later, [LICENSE](https://github.com/ronf/asyncssh/blob/0e562d2c113b24df9e7cc43a9159c74618d4c6e1/LICENSE) | EPL-2.0 does not reach modules that import it unmodified. bcrypt is Apache-2.0 ([LICENSE](https://github.com/pyca/bcrypt/blob/dd5083bacbc01b64e907f0d87735bd98a6f37b40/LICENSE)). |
| cryptography, cffi, pycparser | Apache-2.0 OR BSD-3-Clause, MIT-0, BSD-3-Clause ([1](https://github.com/pyca/cryptography/blob/b2c7c9e825640173e43b5a9aaf6174667152753a/LICENSE), [2](https://github.com/python-cffi/cffi/blob/aa7584b5a3fab435cfc412d04804a3b2e06c3fd4/LICENSE), [3](https://github.com/eliben/pycparser/blob/c1f7fe5a5902d8d1d23bb9151f50712e885fd50e/LICENSE)) | cryptography bundles OpenSSL (Apache-2.0). |
| RDKit 2026.9.2 | BSD-3-Clause, [license.txt](https://github.com/rdkit/rdkit/blob/4ce8a0636f9b8ef28d6c3f4af4f502392c997d6b/license.txt) | Its `External/` code is not yet audited. |
| FastAPI, Starlette, uvicorn, httpx | MIT, BSD-3-Clause ([FastAPI](https://github.com/fastapi/fastapi/blob/05e6df7e906c3decba377c37548019973f40bf15/LICENSE), [Starlette](https://github.com/Kludex/starlette/blob/63d868e1b89063fa1059dafe239e41f924c33805/LICENSE.md), [uvicorn](https://github.com/Kludex/uvicorn/blob/27ec37f3d35db884f2016e9cd3838e998c3bdba6/LICENSE.md), [httpx](https://github.com/encode/httpx/blob/7cff5f79bc78649bbcd3fd9aa7a74c86e0f63016/LICENSE.md)) | |
| platformdirs, desktop-notifier, keyring | MIT ([1](https://github.com/tox-dev/platformdirs/blob/131607b6871c19a3228c9d553c73f6bd56fb8d19/LICENSE), [2](https://github.com/samschott/desktop-notifier/blob/dfc1be7da7ae83808a7b6ac1240333c3838ce9ad/LICENSE), [3](https://github.com/jaraco/keyring/blob/99f7ed9850aef2296352234a9ae6298129f350f9/pyproject.toml)) | keyring has no LICENSE file, so its `pyproject.toml` is the source. |
| Other host packages in `uv.lock`, and pypdf | MIT, ISC, BSD, MIT-CMU, PSF-2.0 or Apache-2.0 from metadata; certifi and bidict MPL-2.0; [tzdata](https://github.com/python/tzdata/blob/0d4342c29e1f64211181cf8ad2276cfa59c094ce/LICENSE) Apache-2.0 | |
| PubChem PUG REST | US government service, [NCBI policies](https://www.ncbi.nlm.nih.gov/home/about/policies/) | See "Molecule name lookup". |
| Apptainer | BSD-3-Clause plus LBNL, [LICENSE.md](https://github.com/apptainer/apptainer/blob/264417fc7e6ed2e2392de72c7f8ad7bf11c5fb1c/LICENSE.md) | Run on remote targets, never distributed. |
| Pyxis, enroot | Apache-2.0 ([pyxis](https://github.com/NVIDIA/pyxis/blob/0acccbe437027aa9b068362d8b475ecef5f0c7ee/LICENSE), [enroot](https://github.com/NVIDIA/enroot/blob/93864d643c67275b496088b5864a22fd309d5139/LICENSE)), read 2026-12-03 | The site's own software on remote targets, never distributed. |
| squashfs-tools | GPL-2.0, [COPYING](https://github.com/plougher/squashfs-tools/blob/401c5785a8a7c0e5dddcb8ac31ae15304c3edf33/COPYING), read 2026-12-03 | Runs on remote targets, and in the Slurm test cluster's image (test infrastructure only, never distributed). |

**Unidecode.** basis-set-exchange imports Unidecode whenever it loads, so r2SCAN-3c and ωB97X-3c jobs load a GPL module they never call. Its pull request [#386](https://github.com/MolSSI-BSE/basis_set_exchange/pull/386) drops Unidecode; move the pin to the first release that includes it.

**Publishing an engine image** (undecided, spec section 8) needs NVIDIA's terms, the NOTICE files, the LGPL texts with the rebuildable image definition, Unidecode's GPL text with an offer of source, geomeTRIC's clause 4, the bundled licence files and the Libxc sources. GPU4PySCF's wheel contents are not yet verified.

### Browser dependencies

`npm run check-licences` (`web/scripts/licences.ts`) fails a build that ships a package outside MIT, ISC, BSD-2-Clause, BSD-3-Clause, Apache-2.0, 0BSD, CC0-1.0, Zlib, BlueOak-1.0.0 and OFL-1.1, apart from the reviewed exceptions in `web/licence-exceptions.json`. OFL-1.1 is allowed because it permits bundling fonts with software when the licence goes with them, and `web/vendored.json` records the font files with SHA-256.

| Shipped package | Licence and source |
|---|---|
| react, react-dom 19.3.1; @tanstack/react-query and react-router; openapi-fetch 0.17.0; three 0.187.0; events, clsx, tailwind-merge, tailwindcss; @radix-ui/react-slot and react-tooltip with @floating-ui | MIT: [react](https://github.com/facebook/react/blob/edae846a9a17442c00429f2b15375afbfa0376c9/LICENSE), [Query](https://github.com/TanStack/query/blob/18b1aded329058c074cda6b1c1a08aba73fdc914/LICENSE), [Router](https://github.com/TanStack/router/blob/61d5cdda2fe99f661fdf5a0070294d3fe92f97b1/LICENSE), [openapi-fetch](https://github.com/openapi-ts/openapi-typescript/blob/d46a319ae2efab30e135ba9b223a3cffd1a67eab/packages/openapi-fetch/LICENSE), [three](https://github.com/mrdoob/three.js/blob/dev/LICENSE), [events](https://github.com/browserify/events/blob/48e3d18659caf72d94d319871106f089bb40002d/LICENSE), [clsx](https://github.com/lukeed/clsx/blob/v2.1.1/license), [tailwind-merge](https://github.com/dcastil/tailwind-merge/blob/1dc547b084a599f7dfece1fa0cdcdc2b0f7b8cb7/LICENSE.md), [tailwindcss](https://github.com/tailwindlabs/tailwindcss/blob/v4.3.5/LICENSE), [slot](https://github.com/radix-ui/primitives/blob/e46b65900b0c8243dad96dae0f1d44321fa1ff72/LICENSE), [tooltip](https://github.com/radix-ui/primitives/blob/925c88b773bb32aecf1b52a296a1a21ba7a720b9/LICENSE), [floating-ui](https://github.com/floating-ui/floating-ui/blob/12d94738472e922e1b3fa31b02b2b61b9ed77e6a/LICENSE) |
| Ketcher 3.21.0, indigo-ketcher 1.49.0, class-variance-authority 0.7.1 | Apache-2.0: [Ketcher](https://github.com/epam/ketcher/blob/8a595dadbecd29515c32ed9c06662d81694e7285/LICENSE), [Indigo](https://github.com/epam/Indigo/blob/0359b1758fbf3151a080526b9b8dd9b0724f106b/LICENSE), [cva](https://github.com/joe-bell/cva/blob/v0.7.1/LICENSE) |
| lucide-react 1.80.0 | ISC, with Feather icons under MIT: [LICENSE](https://github.com/lucide-icons/lucide/blob/1.80.0/LICENSE) |
| shadcn/ui components, copied as source | MIT: [LICENSE.md](https://github.com/shadcn-ui/ui/blob/6ea6856f5a1082d4d9c231559b6bc3ee73827493/LICENSE.md) |
| Inter 4.1, JetBrains Mono 2.304 | OFL-1.1: [Inter](https://github.com/rsms/inter/blob/v4.1/LICENSE.txt), [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono/blob/v2.304/OFL.txt) |

### The 2D sketcher (Ketcher)

The sketcher uses Indigo's no-render JavaScript build (`ketcher-standalone/dist/jsNoRender`), because the rendering build statically links cairo, FreeType and pixman, and the JavaScript build makes its worker from a blob: URL that the sandboxed frame allows.

**The InChI exception.** Indigo 1.49.0 compiles in InChI 1.06, under the LGPL 2.1 with a modification. The developer accepted it as the one exception to the rule that no GPL-style code ships. Its licence text is `web/licences/inchi-1.06-LICENCE.txt`, and the Settings page links to its source. The bundle check (`web/scripts/bundled.ts`) fails on any WebAssembly module whose SHA-256 is not in `web/bundled-components.json`. **Removal condition:** Indigo has agreed to move to InChI 1.07, which is MIT ([epam/Indigo#4075](https://github.com/epam/Indigo/issues/4075)). When a release ships it, upgrade Ketcher and Indigo and delete the registry entry, the licence file and the Settings notice.

### Website dependencies

The website ([quachem/quachem-website](https://github.com/quachem/quachem-website)) is built with Astro 7.4.11 ([MIT](https://github.com/withastro/astro/blob/astro%407.4.11/LICENSE)) and Starlight 0.42.11 ([MIT](https://github.com/withastro/starlight/blob/%40astrojs/starlight%400.42.11/LICENSE)).

## Engine patches and workarounds

Each engine patch applies only when its input matches a pinned SHA-256, so a new upstream version stops the image build until someone redoes or removes the patch. The build records each patch and the SHA-256 of the patched file in `/opt/qcw/engine-patches.json`. The runner checks the installed file against that record before each job (`engine_patch_record_invalid` on a mismatch), and every result lists the patches in `Provenance.engine_patches`.

### The engine image builds Libxc with the host-memory patch

Libxc 7.1.2 in gpu4pyscf-libxc-cuda12x 0.9.0 keeps functional data in CUDA managed memory that the host reads between kernel launches. On a GPU without concurrent managed access (WSL2, Windows) GPU DFT then segfaults, or runs only with synchronous launches at half the speed. `container/engine/patches/libxc-host-memory-7.1.2.patch` keeps the data in host memory with device copies (evidence in `docs/evidence/2026-11-26-libxc-engine-patch`).

- **Build.** The `libxc` stage builds Libxc commit `f1eb21e8` (tag 7.1.2) with gpu4pyscf's prune patch at `ec51bd32`, in the digest-pinned image that built the wheel.
- **Launch mode.** `launch_mode()` (`core/gpu.py`) chooses normal launches on such a GPU only when the patch record names `libxc-host-memory`, never from a version string.
- **Licence.** The patch is MPL-2.0. The image keeps the Libxc source, both patches and `COPYING` in `/opt/qcw/sources`, and NOTICE states the change.
- **Limits.** Tested on sm_86 and sm_80, with one GPU per job.
- **Removal condition.** Reported as [Libxc issue 647](https://gitlab.com/libxc/libxc/-/issues/647) and [gpu4pyscf#1067](https://github.com/pyscf/gpu4pyscf/issues/1067). The Libxc maintainer replied on 2026-11-27 that Libxc 8 rewrites GPU support, so a 7.x fix is unlikely. Remove the patch when a GPU4PySCF Libxc 8 build is pinned and the engine tests pass in normal launch mode on a GPU without concurrent managed access.

### The engine image patches PySCF's per-root Krylov fallback

`pyscf.lib.krylov`'s fallback, `_per_rhs_refine`, solves each root's projected system with a plain `numpy.linalg.solve`. A stalled root can repeat a trial vector, so CPU frequency jobs failed with `LinAlgError: Singular matrix` depending on rounding. `container/engine/patches/pyscf-krylov-per-rhs-lindep-2.15.1.patch` solves above `lindep` in the overlap's eigenvectors, as the main solve does (diagnosis in `docs/evidence/2026-11-28-pyscf-cphf-patch/`).

- **Removal condition.** Reported as [pyscf/pyscf#3688](https://github.com/pyscf/pyscf/issues/3688) with the fix in [#3689](https://github.com/pyscf/pyscf/pull/3689). Remove the patch when a PySCF release with the fix is pinned and the engine tests pass without it.

### GPU IR intensities use the workbench's own dipole derivatives

GPU4PySCF 1.9.2's `eval_ir_freq_intensity` looks up masses by ECP-reduced charges, so it gives vDZP oxygen the mass of carbon. `_gpu_dipole_derivatives` in `runner/frequencies.py` ports only its mass-independent part, and PySCF's `harmonic_analysis` gives the modes. **Removal condition:** when a GPU4PySCF release that fixes [gpu4pyscf#1074](https://github.com/pyscf/gpu4pyscf/issues/1074) is pinned and GPU and CPU ωB97X-3c intensities agree through its own function.

## Validation reference data

### Validation reference data

The suite downloads each file from its source when it runs, checks it against the SHA-256 in `validation/data/sources.toml`, and caches it in `validation-cache/`, which git ignores. Committed extracts cite their sources. Published reference values are used whatever program produced them, and each is cited to its source; the project never runs Gaussian (`docs/principles.md`, "Independent identity").

| Source | Use | How the suite reads it |
|---|---|---|
| GMTKN55, Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184 ([site](https://www.chemie.uni-bonn.de/grimme/de/software/gmtkn/gmtkn55)) | Tiers A1 and B | No terms stated. Fetched over HTTP, because the HTTPS host refused connections; checksums protect the files. |
| Psi4 v1.10 tests, commit `f2492db1` (Smith et al., J. Chem. Phys. 2020, 152, 184108) | Tier A0 | LGPL-3.0 ([COPYING.LESSER](https://github.com/psi4/psi4/blob/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/COPYING.LESSER)). Four geometries are copied into `a0.toml`. |
| Shimanouchi, NSRDS-NBS 39, 1972 ([PDF](https://nvlpubs.nist.gov/nistpubs/Legacy/NSRDS/nbsnsrds39.pdf)) | Tier C fundamentals | A committed transcription with table and page per value, checked against the PDF's text by `check-shimanouchi`. |
| NIST CCCBDB, SRD 101, Release 22 ([doi:10.18434/T47C7Z](https://doi.org/10.18434/T47C7Z)) | Tier C geometries and dipoles | No bulk download. Pages are read 15 s apart, because Cloudflare blocked 2 s, and cached with checksums. |
| Tikhonov et al., ChemPhysChem 2024, 25, e202400547 ([PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC11614367/)) | Published scale factors | CC BY 4.0, computed with ORCA 5. |
| GPU4PySCF's [Psi4 comparison](https://github.com/pyscf/gpu4pyscf/blob/master/benchmarks/df/df_pyscf_psi4.md) | Basis of the cross-code DFT tolerance | Apache-2.0. |

For a chemist checking the numbers:

- **GMTKN55 r2SCAN-3c pages corrected.** The project reported two problems on the r2SCAN-3c results pages, and the GMTKN55 maintainers corrected both pages on 2026-11-30. The ACONF page's "Ref." column had held r2SCAN-3c's own energies and now holds the `.res` reference values. The Amino20x4 page had printed −0.92 kcal/mol for reaction 1, which its own summary rows contradicted, and now prints −0.02. The corrected Amino20x4 page also prints −0.26 for reaction 26, where it printed −0.27 before. `sources.toml` pins the corrected pages' checksums.
- **Page reading.** Tier A1 takes each published value as `.res` plus the page's deviation (`A1_SCORING = 2`). `check_reference_column` (`gmtkn55.py`) accepts a "Ref." column that matches `.res` or holds the method's own results, and fails a subset whose page fits neither pattern.
- **Errata.** `validation/data/gmtkn55_page_errata.toml` can record a cell that a page's own summary rows contradict, keyed to the page's SHA-256, and the suite then leaves that reaction out of the per-reaction A1 comparison. The file has no entries since the Amino20x4 correction. The suite keeps the mechanism so that a further bad cell can be recorded with its evidence while a report to the maintainers is open.
- **Rescored A1.** Scored against the corrected pages, the published run passes all seven A1 comparisons, with Amino20x4 at 80 of 80 reactions ([`a1-rescored-2026-11-30`](evidence/2026-11-28-validation-workstation/a1-rescored-2026-11-30/README.md)).
- **PBE0 basis.** The six subsets used plain def2-QZVP, by the paper's computational details.
- **Shimanouchi flags.** The transcription follows what the table prints, so allene ν4 enters the fit though IR-inactive in D2d, CO2 ν1 (a deperturbed Fermi-resonance value) stays, and dimethyl ether ν16 (liquid Raman only) is excluded. Methylamine and acetaldehyde have no CCCBDB coordinates and compare no geometry.

### Tier A0 comparison rules

`TOLERANCES` in `validation/tier_a0.py` and the A1 constants in `tier_gmtkn.py` are provisional until a pilot run and the chemist's review (spec section 6). CPU against GPU allows 1e-6 hartree, 1e-5 hartree/bohr and 0.5 cm⁻¹. Psi4 references allow 1e-8 hartree in nuclear repulsion, 1e-6 for Hartree-Fock and 5e-5 for DFT. Tier A1 allows 0.10 kcal/mol per reaction and 0.02 kcal/mol on a subset's MAD. Comparisons are inclusive and absolute, and the gradient metric is the largest Cartesian component. Each Psi4 case scales its coordinates by PySCF's bohr radius over the one its reference used (`psi4_bohr_angstrom` in `a0.toml`), because `dft-b3lyp`'s output used an older constant.

### Validation jobs run through the workbench service

Every validation job goes through `qcw run --json` to a workbench service, because the suite exists to show that the researchers' path computes correct results. That service uses its own data folder (`validation-runs/service-home`). A job whose image digest differs from the pinned one stops the suite. The resume key leaves out the GPU model, which provenance records. The resume key also leaves out the CPU thread count, so a job is reused whether it ran alone or beside others with `--parallel`.

### UV-Vis references and their programs

Tier A1 for UV-Vis compares the workbench with the published TD-DFT excitation energies and oscillator strengths of Sarkar et al. 2021 for B3LYP, PBE0 and CAM-B3LYP in aug-cc-pVTZ. The authors computed these values with Gaussian 16 (Revision A.03), using a frozen core and the ultrafine grid, and the suite compares length-gauge oscillator strengths; the program is recorded as provenance only. Gaussian's B3LYP uses VWN functional III, the RPA fit ([gaussian.com/dft](https://gaussian.com/dft/)), which is the correlation in the workbench's B3LYP (Libxc 402, spec section 4), so tier A1 needs no VWN5 method. PySCF 2.15.1's TDDFT classes accept frozen orbitals on the CPU (`pyscf/tdscf/__init__.py`, `TDDFT(mf, frozen=None)`), GPU4PySCF 1.9.2's `tdscf` package has no frozen-orbital option, and the engine's UV-Vis step (`runner/excited.py`) passes none on either device. Freezing the core for tier A1 would therefore need an engine change and a new `ENGINE_VERSION`, so tier A1 correlates all electrons and its report states the difference from the reference. The first run that has reference data measures the size of the difference; the integration grid (the reference's ultrafine grid against the workbench's level 3) is reported as a second unmeasured difference. A tier A1 reference state that names its irreducible representation is matched within that representation, from labels the UV-Vis step computes for validation jobs; a state without one is matched by order within the singlets, and the report says which rule applies.

Geometries and state labels come from QUESTDB at commit `dc2ce7b5b26f9763c808cd06d7abd3de06974b6f`, which its `LICENSE` file licenses as CC BY-SA 4.0. The suite downloads the files at run time and does not redistribute them. The tests keep unchanged copies of four XYZ files (`tests/engine/data/quest/`) and of `Acetaldehyde.json` (in `tests/validation/test_quest.py`), each with the commit, the licence and the citation beside it, as CC BY-SA 4.0 allows.

The tier A1 values are transcribed from the paper's supporting information (`ct0c01228_si_001.pdf`, free on the publisher's site, read 2026-12-03, SHA-256 recorded in `validation/data/uvvis_sarkar_a1.toml`): energies from Table S6 and length-gauge oscillator strengths from Table S12, both in aug-cc-pVTZ. The SI's Cartesian coordinates (section S7) agree with the QUESTDB XYZ files below to 1.3e-6 Å in every interatomic distance. The ten molecules are those of Tables S6 and S12 whose point group is abelian, so the engine can label their states; the linear molecules (BF, BH, CO, N2, HCl) are left out, because the engine does not label states in linear groups and matching by position would have to count degenerate components. Every state the tables list for the ten molecules is transcribed, Rydberg states included (79 values over the three methods). Each state's representation and position within it come from QUESTDB's labels of the same states. Table S12 omits dipole-forbidden states (A₂ in C2v), which are entered with f = 0. Two values are corrections or omissions: Tables S6 and S12 label thioformaldehyde's n→3s state B1 where QUESTDB and Mulliken's frame give B2, and the file uses B2; formaldehyde's 1¹B₂ with B3LYP (printed 4.483 eV) and ethylene's 1¹B₁u with PBE0 (printed 5.507 eV) lie about 2 eV below the other functionals' values for the same state, so they are taken as misprints and left out.

| Molecule | Singlet states (QUESTDB labels) | QUESTDB XYZ |
|---|---|---|
| Formaldehyde (smoke profile) | 1¹A₂, 1¹B₂, 2¹B₂, 2¹A₁, 3¹A₁ | `formaldehyde_1.xyz` |
| Ethylene | 1¹B₃u, 1¹B₁u | `ethylene.xyz` |
| Ketene | 1¹A₂, 1¹B₁, 2¹A₂, 2¹A₁ | `ketene_1.xyz` |
| Diazomethane | 1¹A₂, 1¹B₁, 2¹A₁ | `diazomethane_1.xyz` |
| Diazirine | 1¹B₁, 1¹A₂, 1¹B₂, 2¹A₁ | `diazirine.xyz` |
| Difluorocarbene (CF2) | 1¹B₁ | `CF2.xyz` |
| Silylidene (H2CSi) | 1¹A₂, 1¹B₂ | `silylidene.xyz` |
| Cyclopropene | 1¹B₁, 1¹B₂ | `cyclopropene.xyz` |
| Thioformaldehyde | 1¹A₂, 1¹B₂, 2¹A₁ | `thioformaldehyde_1.xyz` |
| HCF | 1¹A″ | `HCF.xyz` |

Tier B compares each UV-Vis method with QUESTDB's theoretical best estimates (TBE/AVTZ) for the 65 closed-shell molecules of QUESTDB's MAIN set with at most 6 non-hydrogen atoms whose point group is abelian (`validation/data/uvvis_quest.toml`). Each job computes one spin's states with their irreducible representations, and the n-th QUESTDB state of a spin and representation is paired with the n-th computed one. Genuine double excitations (GD) are not paired, because linear-response TDDFT has no counterpart for them, and fluorescence states (FL) are left out, because they belong to another structure. A state flagged as charge transfer (wCT or sCT) counts as charge transfer even when it is also flagged PD.

The engine names the B representations of C2v and D2h molecules in the axis convention of R. S. Mulliken, J. Chem. Phys. 23, 1997 (1955), which fixes the axes from the structure alone (`validation/symmetry_labels.py`). Recommendation 5a puts z along the C2 axis of a C2v molecule and x perpendicular to the plane of a planar one; recommendation 5b puts x perpendicular to the plane of a planar D2h molecule and z along the in-plane axis that passes through the most atoms or, if that does not decide, cuts the most bonds. Mulliken's report states that its recommendations do not fix the B labels of nonplanar C2v and D2h molecules and leaves them to an explicit statement of the axes (recommendation 4), so for them the workbench takes as the molecular plane the symmetry plane with the most non-hydrogen atoms and then the most bonds. This rule is a provisional workbench choice: it counts atoms and then bonds as recommendation 5d does for the reflection planes of a nonplanar C4v or C6v molecule, but no recommendation states it, and it was written after the probe below had shown the frames of diazirine and difluorodiazirine. QUESTDB's XYZ files do not all follow the convention (ethylene's has the C=C bond along y), so labels in the coordinates' frame would misname the states of diazirine, difluorodiazirine, pyridinium, ethylene and tetrazine. The engine test `tests/engine/test_engine_state_labels.py` checks the first singlet's label for formaldehyde and pyridine (C2v) and for ethylene and tetrazine (D2h). A probe of every C2v and D2h molecule (`docs/evidence/2026-11-28-uv-vis-validation/label-frames.txt`) paired CAM-B3LYP/def2-SVPD states with QUESTDB's valence states under each relabelling of the B representations, and `mulliken-frames.txt` in the same folder sets the convention's frame beside the probe's best frame: they agree for all 27 molecules whose frame the rules fix and the probe can tell apart. For the 23 planar molecules among them, Mulliken's recommendations 5a and 5b fix the frame without reference to the probe, so those agreements are independent checks. For the 4 nonplanar molecules (cyclopentadiene, cyclopropene, diazirine and difluorodiazirine), the workbench rule fixes the frame, and because that rule was written after the probe, those agreements show only that the rule is consistent with it. The first three have all their non-hydrogen atoms in one symmetry plane; difluorodiazirine has three in each plane, and only the bond count decides it. Tier B leaves out cyclobutadiene, because no atom lies on its in-plane axes and each axis cuts two bonds, so the convention does not fix its frame. Water and hydrogen sulfide have only Rydberg states in QUESTDB, so the probe could not check them, and Cs, C2 and C2h labels do not depend on the axes. PySCF 2.15.1's CPU solver for full TDDFT stops with an error for tetrazine when the molecule is built with symmetry (a broadcast mismatch in `pyscf/tdscf/_lr_eig.py`, inside the solver's symmetry sectors), so a CPU job with `validation_symmetry` and full TDDFT can fail on such a molecule; the `validation_symmetry` field description says so, and the engine test checks tetrazine with TDA, which runs. Tier B jobs run on the GPU with GPU4PySCF's solver, which the full tier B run will exercise for tetrazine.

A tier B job asks for one and a half times as many states of its spin as it pairs, plus two, and asks the step to add states until one lies 1.5 eV above the highest QUESTDB estimate it pairs, up to the step's limit of 50, because pairing is per representation and other representations' states can push one representation's last state past a fixed count. A QUESTDB state without a partner counts as not reached when the computed states stop below its estimate plus 1.5 eV, and as unmatched otherwise. Both values are provisional. A triplet job that stops with `ground_state_unstable` records that the restricted reference (RHF, or RKS for a functional) is unstable for triplets, which is a property of the method, so the report counts those states as not computed, lists the molecules by method, and keeps them out of the statistics and the errors (provisional, for the chemist's review). This applied only to Hartree-Fock until 9 December 2026, when the CPU run on a cluster found CAM-B3LYP triplets of CCl2 and the Criegee intermediate stopping the same way. The same failure for singlets stays an error.

Tier B covers the UV-Vis choices the workbench offers: each method of the step (CAM-B3LYP, PBE0, B3LYP, ωB97X-3c and Hartree-Fock) in the step's default basis set, def2-TZVP, with ωB97X-3c in its own vDZP, for singlets and for triplets. The developer decided this on 8 December 2026, because the validation covers every UV-Vis choice the workbench offers and other combinations are not claimed. The New job form and the job file offer these five methods, def2-TZVP as the basis set, and singlets, triplets or both. Any other basis set, def2-TZVPD included, is available only through the basis set search, so the workbench makes no claim for it. The design (section 2.2) planned def2-TZVPD as a named option with a note for Rydberg states, but the form does not name it. The earlier plan, every method in def2-TZVP and in def2-TZVPD, stays available as the optional profile `uv-vis-b-all-bases`, which runs only tier B and reuses the def2-TZVP jobs of a workstation run. Tier B now runs 600 jobs instead of 1080, about 17 hours instead of about 42 on the RTX 3070 (`docs/evidence/2026-11-28-uv-vis-validation/README.md`). Rydberg states need diffuse functions, so their deviations in def2-TZVP are large. The trim is provisional until the chemist's review (`docs/chemist-review.md`, F12). The state-count rules stay as they are.

Tier C compares the default UV-Vis step with measured band maxima in solution from the experimental set of Jacquemin, Wathelet, Perpète and Adamo, J. Chem. Theory Comput. 2009, 5, 2420, each value with the primary reference that paper gives (`validation/data/uvvis_experiment.toml`); the paper's TD-DFT values are not used. The values are in the column "Experiment" of the paper's supporting information (`ct900298e_si_001.pdf`, free on the publisher's site, read 2026-12-03, SHA-256 in the data file), which tabulates them in eV to two decimals beside each solvent and reference number, so the data file keeps the eV value and the report converts it to nm. The 30 molecules have at most 30 atoms and come from six families of that SI: anthraquinones (Table IX, 8), E-azobenzenes (Table VII, 6), neutral coumarins (Table X, 5), 1,4-naphthoquinones (Table XVI, 4), 1,8-naphthalimides (Table XV, 5) and acridines (Table VIII, 2), measured in eight solvents. Unsubstituted anthraquinone and naphthoquinone and their alkyl derivatives are left out, because their first significant band is weak and lies close to dark nπ* states; so are cations, anions, tautomer-prone hydroxy-amino quinones and the acridines measured in water, which are protonated near neutral pH. Each SMILES was checked against PubChem's structure for the name where PubChem lists one (25 of 30). The tier builds each structure from SMILES, optimises it once with the default ground-state method, and runs the default UV-Vis step at that structure in the gas phase and in the solvent of the measurement with IEF-PCM. It compares the lowest computed singlet state whose oscillator strength is at least 0.1 with the measured band maximum and reports MSD, MAD and RMSD in eV for each phase, with no pass or fail. The 0.1 threshold is a workbench rule, provisional. A molecule whose computed states include no such state is reported as "no bright state computed" and left out of the statistics. Measured band maxima include vibronic structure and specific solvent interactions that the step does not model, so the report states that they differ from vertical excitation energies.

The spectrum's absorptivity constant is 4.318999 × 10⁻⁹ in f = C ∫ε dν̃, with ε in L mol⁻¹ cm⁻¹ and ν̃ in cm⁻¹. It is derived as 1000 ln 10 / (N_A π r_e) with CODATA 2022 from the definition of f as the integrated absorption cross-section divided by a classical oscillator's (Hilborn 1982).


## Chemistry defaults (provisional)

Every default here is provisional until the chemist collaborator reviews it. The code records each source beside its value (`DEFAULTS`, `MethodSpec`, `PREPARATION_DEFAULTS`), and `docs/chemist-review.md` lists them.

### Calculation defaults

| Setting | Default | Source |
|---|---|---|
| Method | r2SCAN-3c | Grimme et al., J. Chem. Phys. 2021, 154, 064103 |
| Basis set | def2-TZVP; r2SCAN-3c and ωB97X-3c fix their own | spec section 4 |
| Density fitting | r2SCAN-3c only | workbench choice |
| Integration grid | level 3; level 5 for r2SCAN-3c frequencies | PySCF 2.15.1; its meta-GGA Hessian warning |
| SCF | 1e-9 hartree, 100 cycles | PySCF's tolerance; workbench cycle limit |
| Optimiser | geomeTRIC, 100 steps, its thresholds | GPU4PySCF requires it; pyberny is an open question |
| Temperature, pressure | 298.15 K, 101325 Pa | IUPAC; PySCF |
| Symmetry tolerance | 0.01 bohr | NWChem's `autosym` default |
| Energy conversion | 1 hartree = 2625.499639479 kJ/mol; R = 8.314462618 J/(mol K) | CODATA 2022, in `core/units.py` and `units.ts` |
| Curated basis sets | def2-SVP, -TZVP, -TZVPP, -QZVP, def2-mTZVPP, vDZP | workbench choice |

**Grid level 5 for r2SCAN-3c frequencies.** The analytic Hessians omit the grid response, to which meta-GGAs are sensitive. On water the analytic dipole derivatives differed from finite differences by 2.4e-3 au at level 3 and 8.6e-4 au at level 5. Level 5 doubles the cost.

**Range-separated hybrids.** The workbench offers ωB97X-3c (Müller et al., J. Chem. Phys. 2023, 158, 014103) and ωB97X-V. It does not offer PySCF's `wb97x-d3bj`, because Libxc resolves it to the 2008 ωB97X with D3(BJ) parameters marked `! TODO: find reference`, so no published method matches it. ωB97X-V has no CPU gradient, so its optimisations and frequencies need a GPU.

### Effective core potentials are assigned from the basis set's own definition

PySCF builds an ECP only when `mol.ecp` is set, so HI in def2-SVP once ran without one and with no error. `runner/ecp.py` assigns `ecp=<basis name>` to each element for which basis-set-exchange or PySCF's file defines one, or whose basis has fewer s functions than its occupied s shells (`lacks_valence_s`). A pair with no known ECP is refused, and no ECP is guessed for it. r2SCAN-3c's def2-mTZVPP beyond Kr is an ECP basis, but PySCF's setup sets none, so the runner assigns the def2 ECP (Gasevic et al., J. Phys. Chem. A 2022, 126, 3826). def2-mTZVPP-RIJ covers 19 elements, and the others get def2-universal-jfit. The chemist should check both choices against the r2SCAN-3c paper.

### Frequencies, thermochemistry and dipoles

- **Residual gradient.** A structure optimised at grid level 3 and analysed at level 5 meets a different surface, so each frequency task records its gradient. The structure is stationary only below the `opt_convergence` thresholds, with per-atom norms as geomeTRIC's `calcGradNorm` defines them.
- **Thermochemistry only at minima.** `Result` validation rejects thermochemistry unless the frequencies are real and the structure is stationary.
- **Rotational symmetry number.** PySCF detects symmetry at 1e-5 bohr, so noisy methane gets σ = 1 and G is off by RT ln 12. `runner/symmetry.py` finds σ at `symmetry_tolerance_bohr` and corrects PySCF's entropy.
- **Dipoles** are reported about the centre of mass, because an ion's dipole depends on the origin.
- **r2SCAN-3c on the GPU.** GPU4PySCF's gradient has no gCP term; check it before enabling r2SCAN-3c there.

### The basis set list

The host has no PySCF, so `scripts/basis_coverage.py` writes `core/basis_coverage.json` inside the engine image, and the host checks names and element coverage against it. The search leaves out auxiliary sets by name (`is_auxiliary` in `core/basis.py`): JFIT, JKFIT, XFIT, MP2FIT, RIFIT, OPTRI, CABS, a trailing RI or RIJ, and FIT anywhere, because PySCF names such as weigendcfit are fitting sets.

### Structure preparation and the project archive

- **Embedding.** RDKit's ETKDGv3 with a fixed seed (Wang et al., J. Chem. Inf. Model. 2020, 60, 2044), then MMFF94, or UFF where MMFF94 lacks parameters, for at most 2000 iterations. The workbench embeds one conformer and runs no search.
- **Separate molecules** without a shared 3D frame are prepared one by one and `PreparedOut.molecule` is null, because RDKit embeds the pieces of a flat structure on top of each other. A job input whose SMILES contains a dot is refused.
- **Overlap guard.** Atoms closer than 0.5 Å are refused (`core/spacing.py`), a workbench value below H2's 0.741 Å.
- **The project archive** never follows a link, leaves out files named like credentials, and refuses more than 2 GiB (provisional).

### Bond perception

Two atoms bond when they are farther apart than 0.4 Å and closer than their covalent radii plus 0.45 Å, the rule of Open Babel's `ConnectTheDots` ([src/mol.cpp](https://github.com/openbabel/openbabel/blob/master/src/mol.cpp)). Open Babel is GPL-2.0, so only the rule was taken. Radii (Pyykkö and Atsumi, Chem. Eur. J. 2009, 15, 186) come from the Blue Obelisk Data Repository ([CC0-1.0](https://github.com/BlueObelisk/bodr/blob/abff999b6bc6a893252eed7df0fae52ddfeed9dd/bodr/COPYING)).

### New atoms

`add` places an atom at the sum of the covalent radii from its anchor, away from the anchor's bonds, at the tetrahedral angle and trans to a second neighbour, so a drawn chain zigzags. The rule is the project's own.

### Fragments

The seven `fragment` groups are the project's own idealised templates (C-H 1.09, C-F 1.35, O-H 0.96, N-H 1.01, aromatic C-C 1.39, C=O 1.21, C-O 1.34, C≡N 1.16 Å; tetrahedral and 120° angles). A picked hydrogen is replaced, as PyMOL's `fuse` does. The lengths have not been compared with a published table such as Allen et al., J. Chem. Soc., Perkin Trans. 2, 1987, S1.

### Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks

`chem/rdmol.py` gives +1 to an N, P, O or S with one bond more than its lowest valence and −1 to a four-bonded B, then places the structure's remaining charge on atoms one bond short. `clean` uses MMFF94 or UFF, as PyMOL's does. `clean` and `addh` refuse more than 500 atoms, because RDKit has no time limit. Chemistry checks run after every command and never refuse an edit, because edits pass through such states (spec section 4).

### Symmetry tools in the 3D editor

The tools use the runner's search at the same 0.01 bohr. The app has no PySCF, so `chem/symmetry.py` names groups in PySCF's spelling, and an engine test checks the names against PySCF. A named `symmetrize` doubles its tolerance up to 1 bohr. `replicate` uses the textbook orientations (Cotton, Chemical Applications of Group Theory), and `higher_group` suggests groups from Altmann and Herzig's subgroup tables (Point-Group Theory Tables, 1994). They refuse more than 300 atoms, because the search time grows with the square of the atom count.

### Job-set comparison (provisional)

`core/isomers.py` compares energies only within one level of theory and one formula and charge, and G and H only between minima at the same conditions. Rows rank by ΔG when every job has one, otherwise by ΔE. Different spin states are compared with a warning, which the chemist should confirm. Boltzmann populations assume the isomers interconvert and leave out chiral pairs and conformer sums. A lowest structure that is not a minimum is never called "most stable".

### Spectrum match score (provisional)

`core/spectrum_match.py` scores a measured trace by cosine similarity on a 2 cm⁻¹ grid from 400 to 4000 cm⁻¹. A peak list is paired one to one with the strong bands (at least 5% of the strongest), closest first within 60 cm⁻¹, and scored with a 30 cm⁻¹ decay. A best match is named only with a lead of 0.10. The IR tab pairs peaks by the same rule, and an unpaired peak names the nearest mode within 15 cm⁻¹ as "weak".

### Scale factors on the IR tab (provisional)

The starting factor is the one saved with the job, else the workbench's fitted factor for the job's engine image, else the first published factor, else 1. The service and the interface apply this one rule, tested against `tests/fixtures/starting-factor.json`. `core/data/published_scale_factors.toml` records the program behind each factor as provenance and takes only factors from a published source that names its program. The Truhlar database's B3LYP/def2-TZVP factor is unpublished with no stated program, so it is left out. ORCA's B3LYP uses VWN5 and PySCF's VWN3, about 1 cm⁻¹ for fundamentals (`docs/chemist-review.md` E3).

### The download for a paper (provisional)

`spectra.csv` (`storage/paper.py`) uses one factor and line width per level of theory, so it never mixes scaled and unscaled curves at one level.

### UV-Vis display defaults

The UV-Vis curve broadens each computed excitation with a Gaussian of 0.3 eV FWHM on the energy axis, shows 190 to 800 nm, pairs a measured band with a state only when the state's oscillator strength is at least 0.01, lists an orbital pair when its weight in the state is at least 0.1, and applies no energy shift unless you set one. A pair's weight is its positive X² − Y² term divided by the sum of the state's positive terms (X² for TDA), because X² − Y² terms can be negative and normalising them as they are can give a single pair a weight above 1. Each value is a workbench display choice, provisional until the chemist collaborator reviews it (design section 2.5, `docs/superpowers/specs/2026-11-28-spectroscopy-and-transition-states-design.md`). The arithmetic is in `core/spectrum.py`, with its constant sourced from Hilborn, Am. J. Phys. 1982, 50, 982, and tested against `tests/fixtures/uvvis-spectrum.json`.

The width and the shift you choose are saved with the job in `researcher/uv-vis.json`, with any measured bands and trace. The job's methods paragraph, the job set's methods text and every UV-Vis export (`GET /jobs/{job_id}/spectrum`, `qcw jobs spectrum` and the download for a paper) use the saved values and state them. The job set's methods text describes jobs with different widths or shifts in separate paragraphs. A result whose UV-Vis step failed has no UV-Vis export, and asking for one gives the reason (404 from the API).

### UV-Vis step: solvent, model and device rules

The UV-Vis step runs in the gas phase unless the job names a solvent (`solvent = "ethanol"` in `[calculation.uv_vis]`), because the workbench cannot know which solvent the researcher measured in; the New job form asks for the solvent of the measurement. A named solvent uses IEF-PCM (Cancès, Mennucci and Tomasi, J. Chem. Phys. 1997, 107, 3032): the step's own SCF uses equilibrium solvation with the static dielectric constant, and the excitations use non-equilibrium solvation with the optical dielectric constant n² (Cossi and Barone, J. Chem. Phys. 2000, 112, 2427), the default of `TDDFT()` and `TDA()` in PySCF 2.15.1 and GPU4PySCF 1.9.2. The cavity, radii and discretisation are the engines' defaults: modified Bondi radii scaled by 1.2, Lebedev order 29 and SWIG (Lange and Herbert, J. Chem. Phys. 2010, 133, 244111). Each value is recorded with its source in `core/uvvis.py` and is provisional. The ground-state task stays a gas-phase calculation, so a result states the phase of each of its calculations.

The step chooses its device by its own rule (`choose_step_device` in `runner/device.py`). With `device = "auto"` it runs on the GPU only when a usable GPU is present and the method's GPU-against-CPU engine tests pass at the pinned versions, with a separate test for PCM, and otherwise on the CPU; the provenance records the reason. `device = "gpu"` is refused when either condition fails. The job chooses the ground state's and the step's devices before either runs, so a refused step refuses the job before any calculation, and it applies one GPU launch mode for the whole job before CuPy starts (`runner/run.py`).

### UV-Vis step: the Davidson solve

The step sets the engines' `MAX_SPACE_INC` for each TD calculation, so the Davidson solver follows and expands twice as many Ritz vectors as the roots it computes, and at least 20, on both devices (`davidson_space_inc` in `runner/excited.py`). Twenty is PySCF 2.15.1's own value, so CPU jobs of ten roots or fewer run as before. GPU4PySCF 1.9.2 sets `MAX_SPACE_INC` to None (pull request 704 in pyscf/gpu4pyscf, from version 1.7.0), and its solver then follows only the requested roots. A root whose Ritz value starts above them is never expanded, and the solver converges without it: GPU jobs of benzene missed the bright E1u pair at 7.33 eV (B3LYP/def2-SVP) that the CPU found, and PySCF on the CPU misses it too with `MAX_SPACE_INC = None`. Twice the roots is a workbench choice, provisional; the step's three extra roots address a root missed at the top of the list and not one missed in the middle. The evidence is in `docs/evidence/2026-12-09-uv-vis-davidson-space`.

Known limit: neither engine bounds the trial space of `real_eig` by the roots it follows. PySCF 2.15.1 and GPU4PySCF 1.9.2 derive `max_space` from `max_memory`, so with ample memory the space grows until it nears the size of the problem. On a university Slurm cluster, diazirine B3LYP/def2-TZVP singlets reached 766 to 791 trial vectors for about a dozen roots, until the space was numerically rank-deficient. The step reads that correctly since engine 0.4.2 (only a negative projected A + B counts as an instability), and the roots no longer depend on the thread count. The growth still costs time and memory on large TD jobs. A bounded space with a restart that keeps every Ritz vector was tried and left all states unconverged in its first form; it is shelved, and the question comes back when a large-molecule job shows the cost (docs/evidence/2026-12-08-cluster-uv-vis).

### Retrying unconverged excited states

When a reported state of one spin does not converge within the step's `max_cycle` Davidson iterations (100 by default), the runner runs that spin's TD calculation again with three times as many iterations (300 by default). If a state still does not converge, it runs once more with three times the iterations and five more extra roots, because a root that will not settle is often close to one just above the computed window, and a larger window also widens the Davidson space (`davidson_space_inc`). It reports only the requested states. The factor of three and the five roots are workbench choices, provisional (`RETRY_CYCLE_FACTOR` and `RETRY_EXTRA_STATES` in `runner/excited.py`). In a tier B run of the UV-Vis validation, four jobs stopped with `excited_states_not_converged` after 100 iterations: diazirine with CAM-B3LYP and cyclopentadienethione with B3LYP and Hartree-Fock (singlets), and tetrazine with PBE0 (triplets). With the wider Davidson space above, diazirine's CAM-B3LYP singlets and cyclopentadienethione's Hartree-Fock singlets converged on the CPU without a retry on 2026-12-09.

The excited-states block records each retry (`retries`: the spin, the iterations, the roots computed, the reported states that did not converge and whether all converged), and the result's warnings say in plain words that the step ran again and how it ended, on the job page, in `qcw jobs result` and in the download for a paper (`retry_notes` in `core/methods_text.py`). When the retries fail too, the job fails with `excited_states_not_converged` as before, and the message names the last retry. Tests: `tests/unit/test_runner_excited.py`, `tests/unit/test_methods_text.py`, and on the CPU `tests/engine/test_engine_excited.py`, where formaldehyde's default step with `max_cycle` 6 converges on the first retry and with `max_cycle` 5 on the second.

### A failed UV-Vis step

The step fails with `ground_state_unstable` when the restricted ground state is unstable for the spin and approximation it computes. PySCF 2.15.1 and GPU4PySCF 1.9.2 drop such roots without an error: full response (TDDFT, TDHF) keeps only roots with ω² > 0, and TDA keeps only roots above `positive_eig_threshold`, 1e-3 hartree. Before this check, a TDHF triplet job on ethylene reported 8.642 eV as its lowest triplet where CIS gives 3.585 eV.

The check depends on the approximation:

- TDA: the step runs the TD calculation with the engines' filter turned off, so its own Davidson solve reports the lowest eigenvalue of A. A root below zero shows that the restricted ground state is unstable, and the job fails. A root from zero up to 1e-3 hartree is too close to zero for the step to report reliably, and the job fails with a message that says so. The 1e-3 hartree limit is a workbench choice that keeps the engines' value, provisional.
- TDDFT and TDHF: the step reads the subspace solve of the TD calculation itself. While the calculation runs, the step replaces the engines' `TDDFT_subspace_eigen_solver` with a wrapper that asks for every root of the subspace, records any root that the ω² > 0 filter drops, and returns the roots the engine would have returned, so the spectrum does not change. The matrix whose eigenvalues are ω² is congruent to the projection of A + B, the stability matrix of the restricted ground state for real rotations of that spin (Bauernschmitt and Ahlrichs, J. Chem. Phys. 1996, 104, 9047), so by Sylvester's law of inertia a dropped root shows that A + B has a direction with a non-positive value. The argument needs a well-conditioned trial space: a space that has grown linearly dependent gives the projected A + B eigenvalues of about +1e-15 hartree, and the engine drops their roots with no negative direction. On 11 December 2026, diazirine B3LYP/def2-TZVP singlets failed this way on a cluster at 4 threads and passed at 8. The job therefore fails on a dropped root only when the projected a + b has an eigenvalue below -1e-5 hartree (`A_PLUS_B_TOLERANCE`, the same fixed value as the A − B check, provisional). A root dropped without one is a zero mode of a dependent space; the record counts it, and the positive roots stand. The check uses the TD calculation's own matrix-vector product on the step's device, with the step's non-equilibrium solvent response and exchange-correlation kernel, and it adds no solve of its own.
- A − B: when it is not positive definite, the ground state is unstable toward complex orbital rotations and the Cholesky factorisation of its projection fails. PySCF 2.15.1 catches the LinAlgError inside its solver and then raises a RuntimeError on a fresh start, or restarts from the previous Ritz vectors without an error. GPU4PySCF 1.9.2 raises a RuntimeError, or continues with NaN when the lowest eigenvalue is above -1e-4. A singular trial subspace fails the same way, so the wrapper computes the eigenvalues of the small projected matrix a − b and reports `ground_state_unstable` only when the lowest is below -1e-5 hartree (a fixed workbench choice equal to the default TD `conv_tol`, provisional), which proves the complex instability. Otherwise the engine handles its own error, and a non-finite result on the GPU ends as an engine error. The wrapper raises a private exception at the first dropped root or proven complex instability, so the TD calculation stops early.

The workbench uses this check in place of PySCF's wavefunction stability analysis (`mf.stability`), which uses the equilibrium solvent response and has no test for the TDA matrix. A singlet job checks only the singlet matrices, so HF singlet spectra of molecules whose restricted ground state is triplet-unstable, such as ethylene, still run. A TDA job fails only when A itself has a low eigenvalue, so the failure for a full-response triplet or complex instability suggests TDA (Peach, Williamson and Tozer, J. Chem. Theory Comput. 2011, 7, 3578). The check sees only the directions that the TD calculation's Davidson solve reaches, so an instability in a direction that the solve never reaches goes undetected, the same limit as a root that the solve misses, which the step's three extra roots and its Davidson setting (above) address. The probes and engine tests are in `docs/evidence/2026-12-01-uv-vis-stability`.

When the ground-state task finishes and only the UV-Vis step fails, the job is failed with the step's reason, and its result keeps everything the ground-state task produced (the structure, energies, dipole, orbitals, frequencies and thermochemistry), plus the converged excited states when the reason is `excited_states_not_converged` (`runner/run.py`).

The runner sets `ground_state_complete` on the result, and a failed result carries ground-state fields only when it is true, which the result model enforces. The readers show what the failed result kept (`Result.keeps_ground_state`, `ground_state_kept` in the result summary). The job page shows the failure as "The UV-Vis step failed" and lists the kept energies, frequencies and thermochemistry under it, with the IR spectrum, Structure and Export tabs. The job's paper ZIP and the project archive include the kept data with a line that says the UV-Vis step failed and the ground-state results are complete. A job set's spectrum match and its predicted spectra use the kept frequencies. The set comparison never ranks the job, because its energy belongs to a job that did not complete, and its row says so.

## Design choices with non-obvious reasons

### Executor layer built on asyncssh

The workbench builds its own executors on asyncssh, which runs on all three systems, multiplexes channels and lets the app answer Duo prompts. PSI/J cannot submit remotely, AiiDA needs PostgreSQL and RabbitMQ and cannot answer an interactive prompt, Parsl removed SSH channels, and ControlMaster does not work on native Windows ([Win32-OpenSSH#405](https://github.com/PowerShell/Win32-OpenSSH/issues/405)).

### The engine image and the local executor

- Ubuntu packages come from a fixed snapshot and Python packages install with `--require-hashes`, so no build step fetches an unpinned package.
- The engine's home and CuPy cache folders have mode 1777, because on Linux the container runs as the researcher's UID.
- `docker run` names the image by the ID the runner records, so a moved tag cannot make a result name the wrong image.
- A GPU job waits for a free GPU and never moves to the CPU, so a batch's results come from one numerical path.
- No job fails because Docker or a connection is down; the target reports `UNKNOWN`. Run windows never stop a running job, because version 1 has no checkpoints.

### The service and the command line

- The service listens before it rebuilds its index and reconciles, and answers 503 `not_ready` meanwhile, because a large rebuild outlasts the command line's 30-second start wait. It probes Docker only when a job could start.
- Autostart passes `--if-not-running`, which exits 0 when a service already runs, so launchd and systemd do not restart it in a loop.
- Every child process starts with `hidden_window_options()` (`CREATE_NO_WINDOW`, without `DETACHED_PROCESS`, beside which Windows ignores it), or each docker call opens a console window.
- `qcw` writes UTF-8, because Windows writes pipes in cp1252.
- A command never asks a question when an actor label, `--no-input`, `QCW_NO_INPUT` or `--json` is set, or a stream is not a console, because agents cannot answer. Windows checks `GetConsoleMode`, because `isatty()` is true for the null device.
- After a release, removing, renaming or narrowing a field of a published schema raises its version.
- Result schema version 2 marks results that 0.1.0 and 0.2.x readers refuse because of their new fields (the model forbids unknown fields), such as `excited_states`; the reader accepts versions 1 and 2.

### The local HTTP API trusts the token file and browser sessions, and checks Host and Origin

The threat is other accounts on the computer and web pages in the researcher's browser. Software running as the researcher is out of scope, a documented limit.

- The token file must be private. On Windows the check compares binary SIDs, because SDDL text writes the built-in Administrator as `LA`, and it accepts the default owner (`TokenOwner`).
- A browser session needs its cookie and a key in `sessionStorage`, because cookies ignore ports and another user's server on 127.0.0.1 could collect the cookie. Each tab signs in separately, the accepted cost.
- `qcw open` writes a sign-in file, so the one-time code never appears in a process list.
- The service checks Host (DNS rebinding) and Origin, and the command line ignores proxies (`trust_env=False`), which httpx would otherwise use for 127.0.0.1.
- Only a browser session can approve jobs or change approval limits.

### The HTTP API contract and its request size limits

The contract is the OpenAPI document FastAPI builds from `api/models.py`, published as `docs/api/openapi.json` and tested against it. A 422 always means the caller's request, and a file the service cannot read back is a 500 that names the file. IDs outside `^[A-Za-z0-9_-]{1,64}$` are refused, so no caller's ID names a folder.

### Molecule name lookup

Only the typed name leaves the computer, sent to PubChem over HTTPS, and `Settings.name_lookup` turns it off; two invariant tests state both guarantees. The client follows PubChem's [rate rules](https://pubchem.ncbi.nlm.nih.gov/docs/programmatic-access) and `X-Throttling-Control`, and checks each answer field by field. Email notices name only IDs unless `include_names` is set, because some institutions restrict sending unpublished compound names by email.

### The demonstration target

The stub engine writes made-up, labelled results. The service offers the `stub` target only with `--demo`, because the New job form preselects it whenever the service reports it, and never saves it to `targets.json`.

### Remote commands

Remote commands are words from `A-Za-z0-9_@%+=:,./-` joined by single spaces (`remote/commands.py`), so no shell needs quoting and the guard script can check them word by word. Files move as tar over exec channels, because a forced `command=` key cannot allow SFTP command by command. Batch scripts carry `--no-requeue`, because a requeued job would run again over its own output. A transport error never fails a remote job, because the command may have taken effect. Workstations run the engine with Docker or Apptainer, and Slurm jobs run it with Apptainer or with Pyxis and enroot; Podman is not supported.

### Polling Slurm and reconciling after a drop

A poll is one `squeue -u` and one `sacct -j`, at most every 120 s and backing off to 600 s (provisional), because the Alliance asks programs not to run squeue often. Builds and job polls take turns at one gate per target. Priority becomes `Nice=min(10000, max(0, -p))`, because users cannot set negative Nice values. An adopted job's begin time comes from `qcw-state/begin_at`, because squeue's `%S` uses the cluster's time zone.

### Delayed starts on Slurm

`delayed_handover = "early"` (default) hands a job to Slurm with `--begin`, so it starts while the researcher's computer is off, but it holds a concurrency slot from handover. `at_start` needs the workbench running at the start time. On Slurm, run windows gate only the earliest start.

### Host keys, prompts and keepalive

- The workbench writes only its own private `known_hosts`, and refuses a changed or revoked key without a prompt.
- Login prompts go only to the browser, and answers are never stored or logged (`tests/invariants/test_login_secrets.py`). Only a login a person started may prompt.
- Keepalive is 30 s with 4 misses, and prompts expire after 300 s (provisional).
- Device-code URLs become links only on cilogon.org (`DEVICE_LOGIN_DOMAINS` and `LoginPrompt.tsx`).
- asyncssh fails for an account without a name, as in many containers, so `ensure_local_user_name()` sets `LOGNAME`.

### Agent-labelled jobs and automation hosts

A job with any actor label never uses the automation host, and a labelled request cannot start a login, because a login may put a Duo prompt in front of the researcher. The automation key runs only `qcw-remote-guard`, which `test_guard_script.py` keeps equal to `allowed_on_automation`. An agent that sets no label cannot be detected.

### Engine images on remote targets

Apptainer builds run in a Slurm job, because login nodes are shared. The build job asks for 4 CPUs, 16 GB of memory and 2 hours (`BUILD_CPUS, BUILD_MEMORY, BUILD_TIME` in `remote/images.py`, provisional). The CPUs and time have no recorded reason. The memory was 8 GB until an enroot build of the 6.4 GB engine image was killed at that limit on 8 December 2026: mksquashfs plans its caches from the node's physical memory, not the job's, so the build now caps it with `-mem 4G` (`MKSQUASHFS_MEMORY`) and asks for 16 GB (`docs/evidence/2026-12-08-cluster-uv-vis`). When a build fails, the workbench copies the last 64 KB of its output into the target's folder and names the copy in the failure message, so the log can be read without a login of one's own. The image file (a SIF, or a `.sqsh` for enroot) is named by the Docker image ID, so a cluster result names the same image as a local one, and its size, time and SHA-256 are checked before each job.

### Pyxis and enroot on Slurm

Some university Slurm clusters run containers only through Pyxis and enroot (`srun --container-image=<file>.sqsh`), so a Slurm target's `runtime` may be `enroot`. SSH workstations keep Docker or Apptainer, because Pyxis runs containers only through `srun`. Probes on such a cluster set the design ([evidence](evidence/2026-12-03-pyxis-enroot-probes/README.md)):

- `enroot import` fails on the compute nodes, so the workbench exports the engine image as one flat root filesystem (`docker create`, `docker export`), and a Slurm build job packs it with `mksquashfs -all-root -comp zstd` on the node's local disk. The job empties `etc/fstab`, because enroot mounts its entries, and writes the image's environment to `etc/environment`, which enroot reads. `-all-root` makes every file root-owned and jobs run as the user, so the image's files must be world-readable, as the engine image's are, and `-comp zstd` needs squashfs-tools built with zstd. A `trap` removes the unpacked root, the partial files and the uploads when `scancel` or the time limit stops the job.
- The image's environment leaves out `NVIDIA_VISIBLE_DEVICES`, `NVIDIA_DRIVER_CAPABILITIES` and `NVIDIA_REQUIRE_CUDA`, so Pyxis and enroot decide GPU access from the job's allocation and a CPU-only node never runs enroot's NVIDIA hook. `HOME` is `/tmp`, because `/etc/environment` overrides the job's `HOME` and the image is read-only, while the container's `/tmp` is a private writable tmpfs. Every other value must be a plain word, checked on this computer and again in the build job.
- A job's `srun` asks for the job's CPUs with `--cpus-per-task`, because since Slurm 22.05 a step inside a batch job does not take them from the job. It mounts `/etc/slurm` when the node has it, because the site's task prolog runs inside the container. It runs the image read-only and without the home folder, and adds `--container-unshare=net` when `isolate_network` is on.
- When the container fails to start, Pyxis runs the command on the node itself, so the job checks that `/qcw-image` names the image ID and exits 97 otherwise, which the workbench reports as a failure of its own. For a `.sqsh` named in the settings, which the workbench did not build, the job checks only that `/qcw-image` exists, so a hand-built image must contain that file.
- The target check reports `srun`, `enroot` and `mksquashfs` without requiring them, because login nodes may lack them.

Documented limits: old images are not deleted, and each engine version adds a file of about 4–5 GB. GPUs through enroot are untested until a cluster with supported GPUs is available. A site whose compute nodes lack `mksquashfs` cannot build the image, and the image state says so. The real engine ran through enroot on a Pyxis cluster on 2026-12-03 (manual check 10): a water single point and an optimisation with frequencies matched the same jobs run locally to 6e-14 Eh ([evidence](evidence/plan-3-manual-checks.md)).

### Job memory

A water job on a Slurm cluster with Pyxis failed after 23 s on 2026-12-03. Its target set no `mem_per_job`, so Slurm gave it the site's default of 500 MB, and PySCF planned for its own default of 4000 MB. Three changes follow from it.

- **Out-of-memory kills are reported.** When a job step is killed for its memory use, sacct can show the job as `FAILED` and only the step (`<id>.0`) as `OUT_OF_MEMORY`. The poll's `sacct` therefore lists steps (no `-X`), and a job with any step in `OUT_OF_MEMORY` fails with `scheduler_out_of_memory` (`tests/unit/test_slurm_parsing.py`). The automation guard allows this `sacct` from version 3. An older guard refuses it, so the workbench sends the `-X` form to that host, marks the guard outdated and names the reinstall command.
- **PySCF plans for the job's real memory (provisional).** The runner sets PySCF's `max_memory` to 75% of the memory the job can use: the cgroup limit (v2 `memory.max`, else v1 `memory.limit_in_bytes`, the smallest on the path to the root), else `SLURM_MEM_PER_NODE` or `SLURM_MEM_PER_CPU` times `SLURM_CPUS_ON_NODE`, else `MemAvailable`. PySCF counts only its own large arrays against `max_memory`, so the other 25% covers the interpreter and libraries, NumPy temporaries, BLAS and Libxc buffers, and file pages that the cgroup charges to the job. The project chose 75% as a margin and has not measured peak use against it. The result's provenance records the value, the limit and its source as `memory` (`runner/memory.py`, `tests/unit/test_runner_memory.py`).
- **New Slurm targets ask for 16G per job (provisional).** `DEFAULT_MEM_PER_JOB` in `jobs/targets.py` is the default of `qcw targets add-slurm --mem` and the targets page. By the project's estimate, the largest arrays of an analytic Hessian for 50 atoms in a triple-zeta basis (about 1,500 basis functions) take a few GB, so 16 GB leaves room. With the default 8 CPUs it is 2 GB per CPU, below the memory per core of typical cluster nodes, so it should not lengthen the wait. `--no-mem`, or an empty field, sends no `--mem`. Targets saved before this change keep their setting; one with no `mem_per_job` shows a warning in `qcw targets show` and on the targets page with the command `qcw targets set <name> --mem 16G`.

### Several jobs on one GPU

A target's `jobs_per_gpu` (default 1, `qcw targets set NAME --jobs-per-gpu N`) lets up to N GPU jobs share one GPU, because small molecules leave a large GPU mostly idle: on 2026-12-04 a rented A100 ran the UV-Vis validation jobs only 1.5 to 3.5 times faster than an RTX 3070. The scheduler gives a new GPU job the least-loaded GPU that has a free place, and a job started with every GPU still holds all of them (`tests/unit/test_scheduler.py`, `tests/invariants`). A Slurm target keeps 1, because the cluster allocates GPUs. CPU threads are split as before: without `cpus_per_job` each job gets the engine's CPUs divided by `max_concurrent`, as `OMP_NUM_THREADS` and `docker --cpus`.

**GPU memory (provisional).** The workbench sets no per-job GPU memory limit. GPU4PySCF 1.9.2 caps each process's CuPy memory pool at 90% of the card when it is imported (`gpu4pyscf/__config__.py`, `set_limit(fraction=0.9)`), which overrides CuPy's `CUPY_GPU_MEMORY_LIMIT`, and it plans its batches from the device memory that is free at that moment plus its own pool's free blocks (`gpu4pyscf/lib/cupy_helper.py`, `get_avail_mem`). Jobs on a shared GPU therefore size their batches around each other's use, and a job that still runs out of GPU memory fails with the engine's error; `run --retry-failed` runs it again. A hard share per job would need an engine change and a new image, so it waits for evidence that shared jobs fail this way. Host memory is shared the same way: a local container has no memory limit, so each job plans 75% of the memory available when it starts ("Job memory").

The validation suite's `run --parallel N` uses this: it sets its own service's local target to N jobs at once with N jobs per GPU and the CPUs shared, and runs the profile in waves (`validation/parallel.py`). A planning pass runs the tiers with a stand-in runner that notes each job without a saved outcome; the noted jobs run N at a time; a job that needs another job's result is noted in a later pass; and a last pass with the real runner reuses every job and writes the results with the same code as a sequential run. `--parallel 1` (the default) is the sequential run. The results match a sequential run to the engine's own run-to-run reproducibility, which is not bit for bit: two sequential smoke runs differed by up to 9e-14 hartree, and a run with `--parallel 2` by up to 2e-13 hartree (`docs/evidence/2026-11-28-uv-vis-validation`). Several `qcw run --out` commands for one new folder can start at once, so a command that the service refuses with 409 because another one has just created the project uses that project.

### Live progress of running jobs

The runner appends progress to `output/progress.jsonl`, because the engine container has no network and a file survives restarts and reads the same over SSH. The writer catches every error, so progress never changes a result (`test_progress_recording_never_changes_a_result_or_fails_a_job`). Remote executors read it only after their own polls.

### The containerised Slurm test cluster

In `container/slurm-test/` the compute node has `CAP_SYS_ADMIN`, AppArmor unconfined and a writable `/sys/fs/cgroup`, because slurmd creates its own cgroup scope without systemd, and Docker's init is PID 1, because Slurm reads PID 1's cgroup as the root. The image also has squashfs-tools, pinned like the other packages, and an `srun` shim beside the `apptainer` shim: for a call with `--container-image` it checks the options a job script writes, records them, and either stands in for the container start or, when the image's `/qcw-image` marker differs, runs the command on the node as Pyxis does after a failed start; any other `srun` call goes to Slurm's own. Slurm, munge, MariaDB and squashfs-tools are GPL; the project publishes only the Dockerfile and reaches the cluster over SSH, so its licence is unaffected ([GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#MereAggregation)).

### Interface styles, components and bundle budgets

- The page policy blocks run-time styles, so only Radix Slot and Tooltip are used, because Radix Dialog, Popover, Select and the menus create `<style>` elements (`components.test.ts`).
- `theme.css` clears Tailwind's palette, so every colour is a token in `tokens.ts` that `tokens.test.ts` checks against WCAG 2.2.
- The interface uses the brand palette of quachem.org (2 December 2026), so the app and the website read as one product. The neutrals are tinted toward teal: the light theme has a #eef2f2 page, white panels and #0a1a1c text, and the dark theme uses the website's ink-teal (#0a1517 page, #0f1f22 panels, #203538 dividers). The teal accent is the brand and the default, and its primary buttons use the logo's teal #0C7781. The logo's coral appears only in the brand mark. The focus ring is drawn in the accent, because a coral ring is close to the red of errors and a focused control must never look like one. The blue, violet and graphite accents keep their hues on the new neutrals. `tokens.test.ts` checks the focus colour (`focus` in `tokens.ts`) on every surface. Below 1280 px the connection chips show the icon and the name, and the state is announced and shown in the tooltip, so the header stays one row. The light theme's warning and error text moved toward brown and brick (#8a3d0b, #a32a17) to sit with the teal.
- The type scale matches the website: Inter with its cv11 and ss01 features, a 14 px body, 22 px page titles and 16 px section titles with slight negative tracking, and JetBrains Mono with tabular figures for data. Panels are cards with a hairline border, a 12 px radius and a soft shadow in the light theme, and controls are 36 px high. The table header is not sticky, because the tables scroll sideways in their own box on narrow windows, and a sideways-scrolling box cannot keep a header fixed against the page as it scrolls.
- Routes are in the URL fragment with relative asset paths, so one `index.html` serves under any prefix, such as Open OnDemand.
- The event stream uses `fetch`, because `EventSource` cannot send the session-key header.
- React is overridden to one version, because Ketcher asks for React 18 and two copies break hooks. TypeScript stays at 5 for openapi-typescript 7.
- A bundle budget is the measured size rounded up to 10 kB plus 20 kB (520,000 bytes for the interface page, 900,000 for the editor page).
- Under `npm run dev` the sketcher never loads, because its sandboxed frame has origin "null", and allowing that origin would let any page read the dev server.
- Spectrum charts draw at their shown width (`ui/chart.tsx`), so text keeps one size on a wide screen. On 2 December 2026 the developer found the set chart's 1.25 px dashed lines hard to see, so the job's IR curve is 1.5 px and the set's series 1.75 px; sticks and measured marks keep 1.25 px and 1 px.
- The colour-blind-safe colours (Settings, Colour vision; `CVD` in `tokens.ts`) show finished in blue, running in violet and waiting for approval in magenta, and draw chart series in the Okabe–Ito palette (Okabe and Ito, "Color Universal Design", 2008) with their dash patterns. They pass the same contrast checks as the standard colours. Every state also has a text label, so colour is never the only cue.
- Paragraphs, list items and hints are capped at 80 characters, and the methods paragraph at 100; charts, tables and panels use the full width.

### The 3D editor's command language runs on the service

The editor's command language is the Python package `qchem_workbench.editor`, so the window, `qcw edit` and agents share one parser. The browser previews drags and sends only committed edits. The editor page runs in a frame with the interface's origin, unlike the sandboxed sketcher, because it needs neither `'unsafe-eval'` nor inline styles. Display commands are not logged, because the log reproduces the structure.

### Editor limits

The limits bound what a script or a bad file can make the service do. A scene holds at most 20,000 atoms and 1,000 structures, a command line at most 4,096 characters, and a session at most 1,000 undo steps or 2,000,000 atom-steps. A replay stops at 10,000,000 atom-lines, with chemistry commands weighted by their measured cost.

### 3D editor conventions and their sources

Where tools differ, the editor accepts both forms (spec section 4). Aliases accept [PyMOL](https://pymol.org/pymol-command-ref.html) and [ChimeraX](https://www.cgl.ucsf.edu/chimerax/docs/user/commands/bond.html) names, and the Draw tool follows [Avogadro](https://avogadro.cc/docs/tools/draw-tool.html), except that browsers reserve Ctrl+1 to Ctrl+9.

#### Which side moves

The smaller side moves, as in ChimeraX's `bond length`, and a bond in a ring is refused.

#### Selection language

The editor uses PyMOL's [selection algebra](https://pymolwiki.org/index.php/Selection_Algebra), with a 1-based `index` and weak priority for "by" operators, so `bm. a or b` means `bm. (a or b)`.

#### Hotkeys

Ctrl+Z undoes and Ctrl+Y redoes, as [WAI-ARIA](https://www.w3.org/WAI/ARIA/apg/practices/keyboard-interface/) lists them. `]` and `[` move the atom focus, because Tab moves between controls.

### A structure's command log in the job record

An edited structure's history is kept in the job record and served in `provenance.edit`, never in the job bundle, because the `JobBundle` of every released engine image refuses unknown fields (`extra="forbid"`) and an edited job would fail on `qcw-engine:0.1.0`. Later provenance fields follow the same route. Submission checks only the log's start and end hashes, because replaying could take minutes. The editor writes XYZ with 9 decimals, the content hash's precision, and other XYZ keeps 10, because validation results are keyed by inputs written that way.
