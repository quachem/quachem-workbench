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
| GPU4PySCF 1.9.2 | Apache-2.0, [LICENSE](https://github.com/pyscf/gpu4pyscf/blob/ae888c631c748b377b1ec583cc3a927f511c3710/LICENSE). The x86-64 wheel in `gpu.lock` (read 2026-12-08) ships only that licence. Its libraries link NVIDIA's CUDA runtime statically, `libcupy_helper.so` holds CUTLASS v3.6.0 (BSD-3-Clause, row below) and `libpbc.so` holds Thrust and CUB 2.7.0 from CUDA's C++ core libraries (Apache-2.0 and BSD-3-Clause, [LICENSE](https://github.com/NVIDIA/cccl/blob/b5fe509fd11a925f90d6495176707cc1184eed9d/LICENSE) at tag v2.7.0). auditwheel bundled libgfortran 5, libgomp and libquadmath from CentOS 7 (its SBOM names libgfortran5 8.3.1-2.1.1.el7 and GCC 4.8.5-44.el7), under GPL-3.0-or-later with the GCC Runtime Library Exception ([COPYING.RUNTIME](https://github.com/gcc-mirror/gcc/blob/4c44b708f11eec6fc02456e8577708d01ca92327/COPYING.RUNTIME) at tag releases/gcc-8.3.0) and LGPL-2.1-or-later. | Needs exact CuPy and cuTENSOR pairings, which the lock pins. The GPU layer ships the CUTLASS and CCCL licences, and the core layer the GPL, LGPL and runtime-exception texts, with the CentOS source packages named in `SOURCES.md`. |
| gpu4pyscf-libxc-cuda12x 0.9.0 | Apache-2.0 (metadata); its Libxc 7.1.2 is MPL-2.0, [COPYING](https://gitlab.com/libxc/libxc/-/blob/7.1.2/COPYING) | The engine replaces its `libxc.so` with a patched build. |
| CuPy 13.4.1 | MIT, [LICENSE](https://github.com/cupy/cupy/blob/2f6285094a13335237864f09e074103af6a1053b/LICENSE) | |
| cuTENSOR and CUDA wheels | NVIDIA proprietary, [cuTENSOR](https://docs.nvidia.com/cuda/cutensor/latest/license.html), [CUDA EULA](https://docs.nvidia.com/cuda/eula/index.html) | Redistributable only unmodified inside an application, never under an open-source licence. |
| `nvidia/cuda` base image | NVIDIA Deep Learning Container License, [PDF](https://developer.download.nvidia.com/licenses/NVIDIA_Deep_Learning_Container_License.pdf) | A published image carries NVIDIA's terms. |
| `ubuntu:24.04` base image (arm64 CPU image) | Canonical's image, built from [ubuntu-base](https://git.launchpad.net/cloud-images/+oci/ubuntu-base) at revision `0816ddea`; each package under its own licence in `/usr/share/doc/*/copyright`; Canonical's [IP rights policy](https://canonical.com/legal/intellectual-property-policy), read 2026-12-08 | The packages' copyright files stay in the image. The policy lets anyone redistribute unmodified Ubuntu, and asks that modified versions remove Canonical's trademarks or have its approval. The published image is named and described as the Quachem engine, never as Ubuntu. The `nvidia/cuda` base is also built on Ubuntu, so this applies to every variant. |
| geomeTRIC 1.1.1 | BSD 3-clause Non-AI License, [LICENSE](https://github.com/leeping/geomeTRIC/blob/30a7a809352be1ad26570e9ab47d9bc7cb9be90c/LICENSE) | Not OSI-approved. Clause 4 bars machine-learning training use and passes on to recipients. |
| pyscf-dispersion 1.7.0 (bundles dftd4, simple-dftd3, gCP) | Apache-2.0; the bundled libraries are LGPL-3.0 ([dftd4](https://github.com/dftd4/dftd4), [simple-dftd3](https://github.com/dftd3/simple-dftd3), [gcp](https://github.com/grimme-lab/gcp)). Its build at tag v1.7.0 compiles `libdftd4.so` from dftd4 v4.3.1 (commit `1107ea7c`) and `libs-dftd3.so`, which holds gCP, from simple-dftd3 v1.7.0 (commit `84cb7cdd`), read 2026-12-08 | Ship the LGPL text; the rebuildable image lets users replace them. |
| basis-set-exchange 0.12 | BSD-3-Clause, [repository](https://github.com/MolSSI-BSE/basis_set_exchange) | Requires Unidecode 1.4.0 (GPL-2.0-or-later, below). |
| pyscf-properties `4eee5a43` | Apache-2.0, [repository](https://github.com/pyscf/properties) | |
| numpy 2.2.6, scipy 1.18.1, h5py 3.16.0 | BSD-3-Clause, bundling OpenBLAS, LAPACK, HDF5, the GCC runtime (GPL-3.0 with the runtime exception) and libquadmath (LGPL-2.1-or-later) | Keep the bundled licence files. |
| Other engine packages | MIT, BSD-3-Clause, PSF-2.0, Apache-2.0 (argcomplete, trove-classifiers; regex adds CNRI-Python) or MPL-2.0 (pathspec, a build tool), from metadata | Keep argcomplete's NOTICE. |
| OpenMM 8.6.1 (QM/MM layer of the full images) | MIT for the API and the Reference and CPU platforms; LGPL-3.0 for the OpenCL platform, which the wheel ships as plugins; SFMT, Hilbert curve, AsmJit, irrXML, L-BFGS and VkFFT under BSD, zlib or MIT terms; PdbxReader under CC-BY-3.0 ([Licenses.txt](https://github.com/openmm/openmm/blob/b399af4725573963b46d6c1083fdcf7a37615857/docs-source/licenses/Licenses.txt), [LGPL.txt](https://github.com/openmm/openmm/blob/b399af4725573963b46d6c1083fdcf7a37615857/docs-source/licenses/LGPL.txt)), read 2026-12-08; approved by the developer 2026-12-08 | Ship `Licenses.txt` and the LGPL and GPL texts. The OpenCL plugins are separate shared libraries, so users can replace them. Installed without the CUDA plugin extra. The force field XML files come with it; their AmberTools origin is checked before code (QM/MM plan Task 1). |
| ASE 3.30.0 (Materials layer) | LGPL-2.1-or-later, [LICENSE](https://gitlab.com/ase/ase/-/blob/473e514041b602a7eb8e79710121bdf8e558a7a5/LICENSE) and [COPYING.LESSER](https://gitlab.com/ase/ase/-/blob/473e514041b602a7eb8e79710121bdf8e558a7a5/COPYING.LESSER) at the commit of tag 3.30.0, read 2026-12-08 | Ship the LGPL text and a source pointer; ASE is pure Python, so users can replace it. |
| matplotlib 3.11.2 (required by ASE) | Matplotlib licence (PSF-style, permissive), [LICENSE](https://github.com/matplotlib/matplotlib/blob/d3ca9172e392048ec242b90e8423e88d1a3000b2/LICENSE/LICENSE); its fonts and bundled code are under OFL-1.1, the Bitstream Vera, BaKoMa and Courier 10 font terms, BSD, MIT, Apache-2.0 and the FreeType licence (the other files in that folder), read 2026-12-08 | The wheel keeps only its own licence and the DejaVu and STIX font licences, so the Materials layer ships the other files of that folder. |
| Pillow 13.0.0 (required by matplotlib) | MIT-CMU, [LICENSE](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/LICENSE); the wheel bundles libjpeg, libpng, libtiff, libwebp, libavif, OpenJPEG, LittleCMS, FreeType, HarfBuzz, Brotli, zstd, liblzma, libxcb and libXau, whose licences the wheel's LICENSE lists, all permissive, read 2026-12-08 | FreeType is used under the FreeType licence, which asks for a credit in the documentation; the credit is in `NOTICE` and the Materials layer's `SOURCES.md`. |
| contourpy 1.4.0, cycler 0.12.1, kiwisolver 1.5.1, fonttools 4.69.1, pyparsing 3.3.3, python-dateutil 4.0.0, tzdata 2026.6 | BSD-3-Clause ([contourpy](https://github.com/contourpy/contourpy/blob/ae4126a0ff3e853f538a95a2911171952e8aacff/LICENSE), [cycler](https://github.com/matplotlib/cycler/blob/6115d5c55d66cdedb67ec5a0d6b52b6df52fd9d2/LICENSE), [kiwisolver](https://github.com/nucleic/kiwi/blob/166899b656d8caa3b2444f5ab2464e55a50b9554/LICENSE)), MIT ([fonttools](https://github.com/fonttools/fonttools/blob/ff8c937ebb9184b7b6223dcc7ebd006de14927f3/LICENSE), [pyparsing](https://github.com/pyparsing/pyparsing/blob/d90d38b283efaece7ac7cace7050ba55cb82abe5/LICENSE)), Apache-2.0 or BSD-3-Clause ([python-dateutil](https://github.com/dateutil/dateutil/blob/a78cbd81d5d03b5f126eb36edb92bca78972c804/LICENSE)), Apache-2.0 (tzdata, above), read 2026-12-08 | Dependencies of matplotlib. legacy-cgi (PSF-2.0) is in `qmmm.lock` for Python 3.13 only and is not installed. |
| asyncssh 2.24.1 | EPL-2.0 OR GPL-2.0-or-later, [LICENSE](https://github.com/ronf/asyncssh/blob/0e562d2c113b24df9e7cc43a9159c74618d4c6e1/LICENSE) | EPL-2.0 does not reach modules that import it unmodified. bcrypt is Apache-2.0 ([LICENSE](https://github.com/pyca/bcrypt/blob/dd5083bacbc01b64e907f0d87735bd98a6f37b40/LICENSE)). |
| cryptography, cffi, pycparser | Apache-2.0 OR BSD-3-Clause, MIT-0, BSD-3-Clause ([1](https://github.com/pyca/cryptography/blob/b2c7c9e825640173e43b5a9aaf6174667152753a/LICENSE), [2](https://github.com/python-cffi/cffi/blob/aa7584b5a3fab435cfc412d04804a3b2e06c3fd4/LICENSE), [3](https://github.com/eliben/pycparser/blob/c1f7fe5a5902d8d1d23bb9151f50712e885fd50e/LICENSE)) | cryptography bundles OpenSSL (Apache-2.0). |
| RDKit 2026.9.2 | BSD-3-Clause, [license.txt](https://github.com/rdkit/rdkit/blob/4ce8a0636f9b8ef28d6c3f4af4f502392c997d6b/license.txt) | Its `External/` code is not yet audited. |
| PDBFixer 1.12 | MIT, [LICENSE](https://github.com/openmm/pdbfixer/blob/94cfa4c0ca551cdc5f13320f9a658efd59f2b881/LICENSE), read 2026-12-08; approved 2026-12-08 | Pure Python. PyPI has only the sdist, which the image builds with the core's setuptools. |
| openff-forcefields 2026.11.0.post1 (PyPI's release of 2026.11.0) | CC BY 4.0, [LICENSE](https://github.com/openforcefield/openff-forcefields/blob/546e0bc0432105968ae04efc1e41ddc84439f492/LICENSE), read 2026-12-08; approved 2026-12-08 | Data only (Sage 2.3.0 van der Waals parameters); attribution goes in NOTICE. |
| gemmi 0.7.5 | MPL-2.0, [LICENSE.txt](https://github.com/project-gemmi/gemmi/blob/5cc1c23c6007e0e6cbd69289c6f7c0bff50e943e/LICENSE.txt), read 2026-12-08; approved by the developer 2026-12-08 | Used unmodified from its wheel, as with Libxc and XCFun. Its bundled headers in `include/gemmi/third_party` (fast_float, half, pocketfft, PEGTL, tinydir) are recorded one by one when the dependency is added. |
| spglib 2.8.0 | BSD-3-Clause, [COPYING](https://github.com/spglib/spglib/blob/3ebd8ac3318793932baeee90b44f453a7c35b5b4/COPYING), read 2026-12-08; approved 2026-12-08 | |
| PDB2PQR 3.8.0 | BSD-3-Clause, [LICENSE.md](https://github.com/Electrostatics/pdb2pqr/blob/2535e52a9bf7d8fab27e828a9b197efe98c238f5/LICENSE.md), read 2026-12-08; approved 2026-12-08 | Requires mmcif-pdbx, numpy, propka, requests and typing-extensions. |
| PROPKA 3.5.1 | LGPL-2.1, [LICENSE](https://github.com/jensengroup/propka/blob/94142ffc0433ed1095e8160b3531a43bca0340b0/LICENSE), read 2026-12-08; approved 2026-12-08 | Imported unmodified; ship the LGPL text. |
| mmcif-pdbx 2.1.0 | CC0-1.0, [repository](https://github.com/Electrostatics/mmcif_pdbx/tree/3f7259c19bc0ce597e1acf0221cfdc1f71c09e61), read 2026-12-08; approved 2026-12-08 | Required by PDB2PQR. |
| FastAPI, Starlette, uvicorn, httpx | MIT, BSD-3-Clause ([FastAPI](https://github.com/fastapi/fastapi/blob/05e6df7e906c3decba377c37548019973f40bf15/LICENSE), [Starlette](https://github.com/Kludex/starlette/blob/63d868e1b89063fa1059dafe239e41f924c33805/LICENSE.md), [uvicorn](https://github.com/Kludex/uvicorn/blob/27ec37f3d35db884f2016e9cd3838e998c3bdba6/LICENSE.md), [httpx](https://github.com/encode/httpx/blob/7cff5f79bc78649bbcd3fd9aa7a74c86e0f63016/LICENSE.md)) | |
| platformdirs, desktop-notifier, keyring | MIT ([1](https://github.com/tox-dev/platformdirs/blob/131607b6871c19a3228c9d553c73f6bd56fb8d19/LICENSE), [2](https://github.com/samschott/desktop-notifier/blob/dfc1be7da7ae83808a7b6ac1240333c3838ce9ad/LICENSE), [3](https://github.com/jaraco/keyring/blob/99f7ed9850aef2296352234a9ae6298129f350f9/pyproject.toml)) | keyring has no LICENSE file, so its `pyproject.toml` is the source. |
| Other host packages in `uv.lock`, and pypdf | MIT, ISC, BSD, MIT-CMU, PSF-2.0 or Apache-2.0 from metadata; certifi and bidict MPL-2.0; [tzdata](https://github.com/python/tzdata/blob/0d4342c29e1f64211181cf8ad2276cfa59c094ce/LICENSE) Apache-2.0 | |
| PubChem PUG REST | US government service, [NCBI policies](https://www.ncbi.nlm.nih.gov/home/about/policies/) | See "Molecule name lookup". |
| Apptainer | BSD-3-Clause plus LBNL, [LICENSE.md](https://github.com/apptainer/apptainer/blob/264417fc7e6ed2e2392de72c7f8ad7bf11c5fb1c/LICENSE.md) | Run on remote targets, never distributed. |
| Pyxis, enroot | Apache-2.0 ([pyxis](https://github.com/NVIDIA/pyxis/blob/0acccbe437027aa9b068362d8b475ecef5f0c7ee/LICENSE), [enroot](https://github.com/NVIDIA/enroot/blob/93864d643c67275b496088b5864a22fd309d5139/LICENSE)), read 2026-12-03 | The site's own software on remote targets, never distributed. |
| squashfs-tools | GPL-2.0, [COPYING](https://github.com/plougher/squashfs-tools/blob/401c5785a8a7c0e5dddcb8ac31ae15304c3edf33/COPYING), read 2026-12-03 | Runs on remote targets, and in the Slurm test cluster's image (test infrastructure only, never distributed). |
| CUTLASS v3.6.0 | BSD-3-Clause, [LICENSE.txt](https://github.com/NVIDIA/cutlass/blob/bf9da7b76c766d7ee7d536afc77880a4ef1f1156/LICENSE.txt), read 2026-12-04 | Header code compiled into GPU4PySCF: in the x86-64 wheel, and in the arm64 image's own build in Phase 2 of the arm64 plan. The GPU layer ships its licence text. |
| Docker buildx | Apache-2.0, [LICENSE](https://github.com/docker/buildx/blob/c50d72e5c7474323ce579173263956fafa6921de/LICENSE), read 2026-12-04 | Preinstalled on GitHub's runners and used only in CI to build and publish the engine image, never distributed. |
| BuildKit v0.35.1 (`moby/buildkit`) | Apache-2.0, [LICENSE](https://github.com/moby/buildkit/blob/a8968b7a0ed010b1db5a65e09f1b1990c205cbe3/LICENSE), read 2026-12-09 | The release workflow's image builder, pinned by digest; used only in CI, never distributed. |

**Unidecode.** basis-set-exchange imports Unidecode whenever it loads, so r2SCAN-3c and ωB97X-3c jobs load a GPL module they never call. Its pull request [#386](https://github.com/MolSSI-BSE/basis_set_exchange/pull/386) drops Unidecode; move the pin to the first release that includes it.

**Publishing an engine image** (decided: see "Published engine images on GHCR"). Each layer of an image carries its licence files in its own folder, `/opt/qcw/licenses/<layer>`, so a shared layer stays byte-identical in every image; the files come from `container/engine/licenses/<layer>` and from the image itself. The core folder holds the workbench's LICENSE and NOTICE, geomeTRIC's licence (with its clause 4), Ubuntu's GPL-2.0, GPL-3.0, LGPL-2.1, LGPL-3.0 and MPL-2.0 texts and the GCC Runtime Library Exception. The GPU folder holds NVIDIA's container licence from the CUDA base and the CUTLASS and CCCL licences. The QM/MM folder holds OpenMM's `Licenses.txt` and the openff-forcefields licence with its attribution, and the Materials folder holds the licences of matplotlib's bundled fonts and code that its wheel leaves out, with the FreeType credit. Each folder's `SOURCES.md` describes the GPL, LGPL and MPL components of its layer and names each one's entry in the source links, and the metadata layer joins them after `SOURCES-index.md` in `/opt/qcw/licenses/SOURCES.md`. On 2026-12-09 the developer decided that the images link to the exact source of each such component and that the project does not re-host it, in place of a written offer of source. snapshot.ubuntu.com is a permanent archive pinned to the exact versions the images ship, so a link to a source package's `.dsc` at the build's snapshot names the corresponding source exactly, and upstream sources are linked at fixed tags and commits or as files with their SHA-256. The section "Source links" of `SOURCES-index.md` is written by `scripts/engine_sources.py index` from two manifests: `container/engine/source-debs.txt`, the source package of every package in the `apt-debs` lists with its files and SHA-256 (written by `scripts/apt-debs.sh` from the snapshot's signed Sources indexes), and `container/engine/sources.json`: the repositories of dftd4, simple-dftd3, Libxc, XCFun and OpenMM at their commits, the gpu images' two Libxc patches, the Unidecode, pathspec, PROPKA, ASE and PDBFixer source distributions, and the source RPMs of the bundled GCC runtime libraries. The wheels' auditwheel hashes and SBOMs identify those libraries as CentOS 7's GCC 4.8.5-44.el7 and gcc-libraries 8.3.1-2.1.1.el7 (PySCF, pyscf-dispersion, NumPy, SciPy, GPU4PySCF, on both architectures) and AlmaLinux 8's GCC 8.5.0-28.el8_10.alma.1 (SciPy), so the links name those distributions' source RPMs, which hold the GNU release with the distributions' patches. `tests/invariants/test_engine_source_manifest.py` fails when a pinned package has no `.dsc` link at the snapshot with its source version, when a link names no commit or SHA-256, or when the section differs from the manifests, and the pull-request image job requests every link: a 4xx fails it, and a 5xx that remains after retries gives a warning, because the snapshot service is often unavailable. Open limit: the packages of the base images (`ubuntu:24.04`, and the Ubuntu packages of `nvidia/cuda:12.6.3-devel-ubuntu24.04`, among them GCC, binutils, glibc and the Linux headers) have no pinned links; `SOURCES-index.md` points to Ubuntu's archive for them. The CUDA base dates from 2024, so its versions predate the build's snapshot and need links at an earlier one. The images carry the OCI labels `source`, `revision` (build argument `REVISION`), `version` (`ENGINE_VERSION`) and `licenses` (an SPDX expression per variant). `tests/engine/test_engine_image.py` checks the folders of each variant.

### Browser dependencies

`npm run check-licences` (`web/scripts/licences.ts`) fails a build that ships a package outside MIT, ISC, BSD-2-Clause, BSD-3-Clause, Apache-2.0, 0BSD, CC0-1.0, Zlib, BlueOak-1.0.0 and OFL-1.1, apart from the reviewed exceptions in `web/licence-exceptions.json`. OFL-1.1 is allowed because it permits bundling fonts with software when the licence goes with them, and `web/vendored.json` records the font files with SHA-256.

| Shipped package | Licence and source |
|---|---|
| react, react-dom 19.3.1; @tanstack/react-query and react-router; openapi-fetch 0.17.0; three 0.187.0; events, clsx, tailwind-merge, tailwindcss; @radix-ui/react-slot, react-tooltip and react-popover 1.3.1, react-radio-group 1.5.1, with @floating-ui | MIT: [react](https://github.com/facebook/react/blob/edae846a9a17442c00429f2b15375afbfa0376c9/LICENSE), [Query](https://github.com/TanStack/query/blob/18b1aded329058c074cda6b1c1a08aba73fdc914/LICENSE), [Router](https://github.com/TanStack/router/blob/61d5cdda2fe99f661fdf5a0070294d3fe92f97b1/LICENSE), [openapi-fetch](https://github.com/openapi-ts/openapi-typescript/blob/d46a319ae2efab30e135ba9b223a3cffd1a67eab/packages/openapi-fetch/LICENSE), [three](https://github.com/mrdoob/three.js/blob/dev/LICENSE), [events](https://github.com/browserify/events/blob/48e3d18659caf72d94d319871106f089bb40002d/LICENSE), [clsx](https://github.com/lukeed/clsx/blob/v2.1.1/license), [tailwind-merge](https://github.com/dcastil/tailwind-merge/blob/1dc547b084a599f7dfece1fa0cdcdc2b0f7b8cb7/LICENSE.md), [tailwindcss](https://github.com/tailwindlabs/tailwindcss/blob/v4.3.5/LICENSE), [slot](https://github.com/radix-ui/primitives/blob/e46b65900b0c8243dad96dae0f1d44321fa1ff72/LICENSE), [tooltip](https://github.com/radix-ui/primitives/blob/925c88b773bb32aecf1b52a296a1a21ba7a720b9/LICENSE), [popover](https://github.com/radix-ui/primitives/blob/eb3a2b7091293e27df8f9ba906632d8daa3d81a3/LICENSE) (read 2026-12-03), [radio-group](https://github.com/radix-ui/primitives/blob/eb3a2b7091293e27df8f9ba906632d8daa3d81a3/LICENSE) (MIT, read 2026-12-03), [floating-ui](https://github.com/floating-ui/floating-ui/blob/12d94738472e922e1b3fa31b02b2b61b9ed77e6a/LICENSE) |
| Ketcher 3.21.0, indigo-ketcher 1.49.0, class-variance-authority 0.7.1 | Apache-2.0: [Ketcher](https://github.com/epam/ketcher/blob/8a595dadbecd29515c32ed9c06662d81694e7285/LICENSE), [Indigo](https://github.com/epam/Indigo/blob/0359b1758fbf3151a080526b9b8dd9b0724f106b/LICENSE), [cva](https://github.com/joe-bell/cva/blob/v0.7.1/LICENSE) |
| lucide-react 1.80.0 | ISC, with Feather icons under MIT: [LICENSE](https://github.com/lucide-icons/lucide/blob/1.80.0/LICENSE) |
| CodeMirror 6 for the script editor (approved by the developer on 2026-12-08): @codemirror/state 6.7.6, view 6.44.2, commands 6.11.2, language 6.13.1, lang-python 6.2.1, with autocomplete 6.20.4 and streamparser 6.0.0; @lezer/common 1.5.7, lr 1.4.13, highlight 1.2.5, python 1.1.21; style-mod 4.1.5, w3c-keyname 2.2.8, crelt 1.0.7, @marijn/find-cluster-break 1.0.4 | MIT, each read from the LICENSE file of its GitHub repository on 2026-12-08: [state](https://github.com/codemirror/state/blob/9c801279cb83011e6f92af778f4443406e8f1200/LICENSE), [view](https://github.com/codemirror/view/blob/fbff59ba004d80d8c914f64c42586387b08706ac/LICENSE), [commands](https://github.com/codemirror/commands/blob/5b9bac974f2c4af3e20b045adef949667872ecad/LICENSE), [language](https://github.com/codemirror/language/blob/8e9700018446d46f23267f6e31da56628d5117c0/LICENSE), [lang-python](https://github.com/codemirror/lang-python/blob/a3220f0eb8ef0eb4568e625f4cc92ad4665ccd3b/LICENSE), [autocomplete](https://github.com/codemirror/autocomplete/blob/9a01794def6f9f12468805dce2d687b7548ff469/LICENSE), [streamparser](https://github.com/codemirror/stream-parser/blob/db9b283102b38581a1d2187bf2e752c9385ad506/LICENSE), [@lezer/common](https://github.com/lezer-parser/common/blob/d87b56cbe3d6f54edb5b8343ee794f8f96f9c86c/LICENSE), [lr](https://github.com/lezer-parser/lr/blob/ed59b8b9c0c26164d6483f4c881a8c200184894e/LICENSE), [highlight](https://github.com/lezer-parser/highlight/blob/8b4907f3cb5b258e056e13dded092550b3043836/LICENSE), [python](https://github.com/lezer-parser/python/blob/fce24bff34d8ec63c64bb005d2d0af854d75362f/LICENSE), [style-mod](https://github.com/marijnh/style-mod/blob/b81da5faab1717c362e57749752a4f8084ff2201/LICENSE), [w3c-keyname](https://github.com/marijnh/w3c-keyname/blob/8c3c678f421d1c7fe8d1acd2d5f6c9368bd90865/LICENSE), [crelt](https://github.com/marijnh/crelt/blob/9d235d13ba1f0188e9d544da8c01afd3e00488da/LICENSE), [find-cluster-break](https://github.com/marijnh/find-cluster-break/blob/8f34e1c3b65a1ce0e2222eb79c5308ec4b81ab73/LICENSE). The packages now name code.haverbeke.berlin as their repository; the GitHub repositories are their mirrors. The build replaces style-mod with a stand-in, so its code does not ship |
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

### The engine image backports GPU4PySCF's r2SCAN-3c support

GPU4PySCF 1.9.2 runs only ωB97X-3c from its xc name and raises "Only wb97x-3c is supported" for r2SCAN-3c, because its copy of PySCF's dispersion module lacks the 3c entries and it never applies gCP. So r2SCAN-3c, the default, ran on the CPU on every target. [pyscf/gpu4pyscf#1032](https://github.com/pyscf/gpu4pyscf/pull/1032) fixes this upstream and is merged on master, but neither 1.9.2 nor 1.9.3 includes it, because both were cut from a release branch. `container/engine/patches/gpu4pyscf-3c-gcp-1.9.2.patch` applies its runtime files to the installed 1.9.2 wheel. It adds r2SCAN-3c's D4 dispersion with its EEQ charge model, and it adds PySCF's gCP correction to the energy, gradient and Hessian. The gCP correction depends only on the geometry, so PySCF computes it on the CPU while the SCF runs on the GPU. The Dockerfile checks each file's SHA-256 before and after, and the patch record lists every changed file.

- **Coulomb fitting.** PySCF's `dft3c` sets def2-mTZVPP-RIJ, but GPU4PySCF's `density_fit` picks its own default, which changed the water energy by 5.5e-4 hartree. `build_scf` now sets the fitting basis on both devices.
- **Agreement.** Through `build_scf` on an RTX 3070 at SCF tolerance 1e-10, the GPU and CPU energies differ by 8e-13 hartree for water and 2e-11 for aspirin (21 atoms), and the gradients by 4e-8 and 3e-6 hartree/bohr. The D4 and gCP terms are identical (`docs/evidence/2026-12-08-r2scan3c-gpu/`; engine tests in `tests/engine/test_engine_r2scan3c_gpu.py`).
- **Licence.** GPU4PySCF is Apache-2.0. Each changed file carries a notice of the change, and the image keeps the patch in `/opt/qcw/sources`.
- **Removal condition.** Remove the patch when a GPU4PySCF release that includes #1032 is pinned and the engine tests pass without it.

### A CPU fallback on a target with a GPU is a warning

An auto job whose method or UV-Vis step is not enabled on the GPU, or whose container finds no usable GPU, runs on the CPU. Before, the result said only "CPU", and the reason was written to the engine log. The executors now set `QCW_GPU_ASSIGNED=1` in every container they give a GPU. When such a job runs a part on the CPU, the runner records the reason in `provenance.device_warning`, and the result summary lists it with the other warnings in the interface and in `qcw jobs result`. A job on a target without a GPU runs on the CPU as expected and gets no warning. `provenance.device_reason` records the reason for every job.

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
| L7, Sedlak et al., J. Chem. Theory Comput. 2013, 9, 3364 ([BEGDB dataset 40](http://www.begdb.org/index.php?action=oneDataset&id=40)) | Queued tier B, 48 to 112 atoms | BEGDB's [terms](http://www.begdb.org/index.php?action=license) release the data free of copyright restrictions, to be redistributed only with full reference. Served over HTTP only; the domain begdb.com now holds an unrelated site. BEGDB builds its archive on request, so `l7.toml` pins each XYZ file's SHA-256 and holds the transcribed reference energies. |
| S30L, Sure and Grimme, J. Chem. Theory Comput. 2015, 11, 3785 ([repository](https://github.com/grimme-lab/benchmark-S30L/tree/71dadff95584512c864e6b2c3d8d09ea676a6b9d), commit `71dadff9`) | Queued tier B, 69 to 205 atoms | No licence stated. Fetched from the pinned commit and cited. The publisher's supporting information refuses automated downloads. |
| GPU4PySCF's [Psi4 comparison](https://github.com/pyscf/gpu4pyscf/blob/master/benchmarks/df/df_pyscf_psi4.md) | Basis of the cross-code DFT tolerance | Apache-2.0. |

For a chemist checking the numbers:

- **GMTKN55 r2SCAN-3c pages corrected.** The project reported two problems on the r2SCAN-3c results pages, and the GMTKN55 maintainers corrected both pages on 2026-11-30. The ACONF page's "Ref." column had held r2SCAN-3c's own energies and now holds the `.res` reference values. The Amino20x4 page had printed −0.92 kcal/mol for reaction 1, which its own summary rows contradicted, and now prints −0.02. The corrected Amino20x4 page also prints −0.26 for reaction 26, where it printed −0.27 before. `sources.toml` pins the corrected pages' checksums.
- **Page reading.** Tier A1 takes each published value as `.res` plus the page's deviation (`A1_SCORING = 2`). `check_reference_column` (`gmtkn55.py`) accepts a "Ref." column that matches `.res` or holds the method's own results, and fails a subset whose page fits neither pattern.
- **Errata.** `validation/data/gmtkn55_page_errata.toml` can record a cell that a page's own summary rows contradict, keyed to the page's SHA-256, and the suite then leaves that reaction out of the per-reaction A1 comparison. The file has no entries since the Amino20x4 correction. The suite keeps the mechanism so that a further bad cell can be recorded with its evidence while a report to the maintainers is open.
- **Rescored A1.** Scored against the corrected pages, the published run passes all seven A1 comparisons, with Amino20x4 at 80 of 80 reactions ([`a1-rescored-2026-11-30`](evidence/2026-11-28-validation-workstation/a1-rescored-2026-11-30/README.md)).
- **PBE0 basis.** The six subsets used plain def2-QZVP, by the paper's computational details.
- **Shimanouchi flags.** The transcription follows what the table prints, so allene ν4 enters the fit though IR-inactive in D2d, CO2 ν1 (a deperturbed Fermi-resonance value) stays, and dimethyl ether ν16 (liquid Raman only) is excluded. Methylamine and acetaldehyde have no CCCBDB coordinates and compare no geometry.

### Large-molecule validation is queued

So far, the published tiers cover molecules of up to 36 atoms (GMTKN55 Amino20x4). The developer approved on 2026-12-08 a larger tier B, defined in `validation/large.py` and `QUEUED_LARGE` in `profiles.py` but run by no profile yet. The registry entry "Molecules of more than 36 atoms" lists it as queued, and a job on a larger molecule carries that note.

| Set | Atoms | Reactions | Reference |
|---|---|---|---|
| GMTKN55 PCONF21 | 37 to 43 | 18 | GMTKN55 reference energies (peptide conformers) |
| GMTKN55 MCONF | 33 | 51 | GMTKN55 reference energies (melatonin conformers) |
| L7 | 48 to 112 | 7 | QCISD(T)/CBS, and CCSD(T)/CBS for GCGC, counterpoise-corrected interaction energies |
| S30L | 69 to 205 | 30 | Empirical gas-phase association energies, back-corrected from experiment with computed thermostatistical and solvation terms; charges −1 to +4 |

- **Suited to a GPU.** In the GPU benchmark of pull request #43 (`docs/evidence/2026-12-08-gpu-benchmarks`), a 168-atom ωB97X-3c single point ran in 7.3 minutes on one H100, using 3 GB of GPU memory with the GPU 98% busy. These sets will run on a rented data-centre GPU, each run approved by the developer.
- **Checked on 2026-12-08.** The atom counts were counted from the downloaded files. The suite's loaders read all four sets, and the MCONF PBE0 results page needed one parser fix for a stray line of empty cells.
- **For the chemist.** BEGDB does not list the L7 fragments; `l7.toml` splits each complex after its first monomer, which matches an independent compilation's fragment files atom for atom. S30L's references are back-corrected from measured free energies in solution, so they carry the error of the computed correction terms as well as the measurement. MCONF is below 36 atoms and is queued with PCONF21 because the specification named them together.

### Unvalidated features ship with a note

The developer decided on 2026-12-08 that validation no longer gates a feature (`docs/principles.md`). A capability that no published validation report covers ships with the note "<Feature> is unvalidated. Please check your work." wherever a researcher uses it, and its entry in `core/validation_status.py` names the reference data, tier and status of the run that will validate it. [validation-status.md](validation-status.md) is written from that registry, and a test fails when the page differs from it.

- **The seed is conservative.** Validated today: the six methods in their default basis sets and PBE0-D3(BJ)/def2-QZVP single points (tiers A0, A1, B and C of the [workstation run](evidence/2026-11-28-validation-workstation/README.md)), on neutral molecules of H, C, N, O, F, S and Cl. Unvalidated: any other method and basis set, metals, other elements, charged molecules, molecules of more than 36 atoms, thermochemistry, IR intensities, UV-Vis spectra, solvent models and custom script jobs.
- **Metals.** The closed-shell check no longer refuses the d block and the lanthanides. A molecule with a metal carries "Metals are unvalidated. Please check your work."
- **Custom script jobs** carry "Your own scripts are unvalidated. Please check your work." (`custom_script_capabilities`).
- **Frozen at submission.** The job record keeps the notes it was submitted with, so a later validation run does not change what an earlier job said. A job recorded before the notes existed has its notes worked out from its record when it is shown.
- **Limits.** The registry looks at what a job computes. It does not flag a changed numerical setting, such as a coarser grid, and the form's check reads SMILES and XYZ text without building 3D structures.

### Tier A0 comparison rules

`TOLERANCES` in `validation/tier_a0.py` and the A1 constants in `tier_gmtkn.py` are provisional until a pilot run and the chemist's review (spec section 6). CPU against GPU allows 1e-6 hartree, 1e-5 hartree/bohr and 0.5 cm⁻¹. Psi4 references allow 1e-8 hartree in nuclear repulsion, 1e-6 for Hartree-Fock and 5e-5 for DFT. Tier A1 allows 0.10 kcal/mol per reaction and 0.02 kcal/mol on a subset's MAD. Comparisons are inclusive and absolute, and the gradient metric is the largest Cartesian component. Each Psi4 case scales its coordinates by PySCF's bohr radius over the one its reference used (`psi4_bohr_angstrom` in `a0.toml`), because `dft-b3lyp`'s output used an older constant.

### Validation jobs run through the workbench service

Every validation job goes through `qcw run --json` to a workbench service, because the suite exists to show that the researchers' path computes correct results. That service uses its own data folder (`validation-runs/service-home`). A job whose image digest differs from the pinned one stops the suite. The resume key leaves out the GPU model, which provenance records.

### UV-Vis references and their programs

Tier A1 for UV-Vis compares the workbench with the published TD-DFT excitation energies and oscillator strengths of Sarkar et al. 2021 for B3LYP, PBE0 and CAM-B3LYP in aug-cc-pVTZ. The authors computed these values with Gaussian 16 (Revision A.03), using a frozen core and the ultrafine grid, and the suite compares length-gauge oscillator strengths; the program is recorded as provenance only. Gaussian's B3LYP uses VWN functional III, the RPA fit ([gaussian.com/dft](https://gaussian.com/dft/)), which is the correlation in the workbench's B3LYP (Libxc 402, spec section 4), so tier A1 needs no VWN5 method. PySCF does not freeze the core by default, so the comparison either matches the paper's frozen core or states the difference.

Geometries and state labels come from QUESTDB at commit `dc2ce7b5b26f9763c808cd06d7abd3de06974b6f`, which its `LICENSE` file licenses as CC BY-SA 4.0. The suite downloads the files at run time and does not redistribute them. The ten XYZ files below are CC3(Full)/aug-cc-pVTZ structures, the level the paper states. Figure 1 of the paper prints each state's symmetry without its spin, so the singlet valence assignments come from matching those labels in order to QUESTDB's singlet states.

| Molecule | Singlet valence states | QUESTDB XYZ |
|---|---|---|
| Formaldehyde (smoke profile) | 1¹A₂ nπ*; second A₁ unconfirmed (QUESTDB's ππ* ¹A₁ only if the paper skips the ¹A₂ and ¹B₁ states between) | `formaldehyde_1.xyz` |
| Ethylene | ¹B₁u ππ* | `ethylene.xyz` |
| Ketene | 1¹A₂ ππ*, ¹A₁ ππ* | `ketene_1.xyz` |
| Diazomethane | ¹A₂ ππ*, ¹A₁ ππ* | `diazomethane_1.xyz` |
| Carbon monoxide | ¹Π nπ*, ¹Σ⁻ ππ*, ¹Δ ππ* | `carbon_monoxide.xyz` |
| Diazirine | ¹B₁ nπ*, ¹A₂ σπ* | `diazirine.xyz` |
| Difluorocarbene (CF2) | ¹B₁ | `CF2.xyz` |
| Silylidene (H2CSi) | ¹A₂ ππ*, ¹B₂ nπ* | `silylidene.xyz` |
| Hydrogen chloride | ¹Π | `hydrogen_chloride.xyz` |
| Boron monofluoride | ¹Π nπ* | `BF.xyz` |

The spectrum's absorptivity constant is 4.318999 × 10⁻⁹ in f = C ∫ε dν̃, with ε in L mol⁻¹ cm⁻¹ and ν̃ in cm⁻¹. It is derived as 1000 ln 10 / (N_A π r_e) with CODATA 2022 from the definition of f as the integrated absorption cross-section divided by a classical oscillator's (Hilborn 1982).

The following items are open and must be confirmed from the supporting information before transcription:

- The Sarkar et al. energies are in SI Table S6 and the oscillator strengths in SI Tables S10–S12, as the main text states. Each state's assignment, including formaldehyde's second A₁, must be confirmed there.
- The QUESTDB coordinates must be checked against the SI coordinates.
- The table in Jacquemin et al. 2009 or its SI that holds the experimental band maxima and solvents is not yet identified.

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

A script job's download holds its script, input files, structure, log, result and the output files its result lists, with a `README.txt` that carries the label "Computed by your script", the job's notes, the methods sentence and a `docker run` line for the engine image's ID. The download and the project archive read an output file only while its size and SHA-256 match the result's record, and never through a link (`storage/output_files.py`). A job set of script jobs has no download for a paper.

### UV-Vis display defaults

The UV-Vis curve broadens each computed excitation with a Gaussian of 0.3 eV FWHM on the energy axis, shows 190 to 800 nm, pairs a measured band with a state only when the state's oscillator strength is at least 0.01, lists an orbital pair when its weight in the state is at least 0.1, and applies no energy shift unless you set one. A pair's weight is its positive X² − Y² term divided by the sum of the state's positive terms (X² for TDA), because X² − Y² terms can be negative and normalising them as they are can give a single pair a weight above 1. Each value is a workbench display choice, provisional until the chemist collaborator reviews it (design section 2.5, `docs/superpowers/specs/2026-11-28-spectroscopy-and-transition-states-design.md`). The arithmetic is in `core/spectrum.py`, with its constant sourced from Hilborn, Am. J. Phys. 1982, 50, 982, and tested against `tests/fixtures/uvvis-spectrum.json`.

The width and the shift you choose are saved with the job in `researcher/uv-vis.json`, with any measured bands and trace. The job's methods paragraph, the job set's methods text and every UV-Vis export (`GET /jobs/{job_id}/spectrum`, `qcw jobs spectrum` and the download for a paper) use the saved values and state them. The job set's methods text describes jobs with different widths or shifts in separate paragraphs. A result whose UV-Vis step failed has no UV-Vis export, and asking for one gives the reason (404 from the API).

### A failed UV-Vis step

The step fails with `ground_state_unstable` when the restricted ground state is unstable for the spin and approximation it computes. PySCF 2.15.1 and GPU4PySCF 1.9.2 drop such roots without an error: full response (TDDFT, TDHF) keeps only roots with ω² > 0, and TDA keeps only roots above `positive_eig_threshold`, 1e-3 hartree. Before this check, a TDHF triplet job on ethylene reported 8.642 eV as its lowest triplet where CIS gives 3.585 eV.

The check depends on the approximation:

- TDA: the step runs the TD calculation with the engines' filter turned off, so its own Davidson solve reports the lowest eigenvalue of A. A root below zero shows that the restricted ground state is unstable, and the job fails. A root from zero up to 1e-3 hartree is too close to zero for the step to report reliably, and the job fails with a message that says so. The 1e-3 hartree limit is a workbench choice that keeps the engines' value, provisional.
- TDDFT and TDHF: the step reads the subspace solve of the TD calculation itself. While the calculation runs, the step replaces the engines' `TDDFT_subspace_eigen_solver` with a wrapper that asks for every root of the subspace, records any root that the ω² > 0 filter drops, and returns the roots the engine would have returned, so the spectrum does not change. The matrix whose eigenvalues are ω² is congruent to the projection of A + B, the stability matrix of the restricted ground state for real rotations of that spin (Bauernschmitt and Ahlrichs, J. Chem. Phys. 1996, 104, 9047), so by Sylvester's law of inertia a dropped root proves that A + B has a direction with a non-positive value. The job fails on any dropped root. The check uses the TD calculation's own matrix-vector product on the step's device, with the step's non-equilibrium solvent response and exchange-correlation kernel, and it adds no solve of its own.
- A − B: when it is not positive definite, the ground state is unstable toward complex orbital rotations and the Cholesky factorisation of its projection fails. PySCF 2.15.1 catches the LinAlgError inside its solver and then raises a RuntimeError on a fresh start, or restarts from the previous Ritz vectors without an error. GPU4PySCF 1.9.2 raises a RuntimeError, or continues with NaN when the lowest eigenvalue is above -1e-4. A singular trial subspace fails the same way, so the wrapper computes the eigenvalues of the small projected matrix a − b and reports `ground_state_unstable` only when the lowest is below -1e-5 hartree (a fixed workbench choice equal to the default TD `conv_tol`, provisional), which proves the complex instability. Otherwise the engine handles its own error, and a non-finite result on the GPU ends as an engine error. The wrapper raises a private exception at the first dropped root or proven complex instability, so the TD calculation stops early.

The workbench uses this check in place of PySCF's wavefunction stability analysis (`mf.stability`), which uses the equilibrium solvent response and has no test for the TDA matrix. A singlet job checks only the singlet matrices, so HF singlet spectra of molecules whose restricted ground state is triplet-unstable, such as ethylene, still run. A TDA job fails only when A itself has a low eigenvalue, so the failure for a full-response triplet or complex instability suggests TDA (Peach, Williamson and Tozer, J. Chem. Theory Comput. 2011, 7, 3578). The check sees only the directions that the TD calculation's Davidson solve reaches, so an instability in a direction that the solve never reaches goes undetected, the same limit as a root that the solve misses, which the step's three extra roots address. The probes and engine tests are in `docs/evidence/2026-12-01-uv-vis-stability`.

When the ground-state task finishes and only the UV-Vis step fails, the job is failed with the step's reason, and its result keeps everything the ground-state task produced (the structure, energies, dipole, orbitals, frequencies and thermochemistry), plus the converged excited states when the reason is `excited_states_not_converged` (`runner/run.py`).

The runner sets `ground_state_complete` on the result, and a failed result carries ground-state fields only when it is true, which the result model enforces. The readers show what the failed result kept (`Result.keeps_ground_state`, `ground_state_kept` in the result summary). The job page shows the failure as "The UV-Vis step failed" and lists the kept energies, frequencies and thermochemistry under it, with the IR spectrum, Structure and Export tabs. The job's paper ZIP and the project archive include the kept data with a line that says the UV-Vis step failed and the ground-state results are complete. A job set's spectrum match and its predicted spectra use the kept frequencies. The set comparison never ranks the job, because its energy belongs to a job that did not complete, and its row says so.

## Design choices with non-obvious reasons

### Executor layer built on asyncssh

The workbench builds its own executors on asyncssh, which runs on all three systems, multiplexes channels and lets the app answer Duo prompts. PSI/J cannot submit remotely, AiiDA needs PostgreSQL and RabbitMQ and cannot answer an interactive prompt, Parsl removed SSH channels, and ControlMaster does not work on native Windows ([Win32-OpenSSH#405](https://github.com/PowerShell/Win32-OpenSSH/issues/405)).

### The engine image and the local executor

- `container/engine/Dockerfile` builds two images from shared layers: `engine-cpu` (plain Ubuntu, the core layer and a metadata layer) and `engine-gpu` (the CUDA devel base, the same core layer, the GPU layer and a metadata layer). The core layer is `/opt/venv`, built once on the Ubuntu base from `build.lock` and `requirements.lock` with PySCF's patch and the job runner, and copied into both images with `COPY --link`. The GPU layer is `gpu.lock` (GPU4PySCF, its Libxc wheel with the patched `libxc.so`, CuPy and cuTENSOR) installed with `pip install --target` into an empty folder and copied into the core's site-packages. Both bases run the same operating-system step (`container/engine/os-packages.sh`), so the core venv finds the same Python on either. The metadata layer holds `/opt/qcw`: the variant (`cpu` or `gpu`), the patch record of the layers present and the sources the licences ask for.
- The gpu image is built for amd64 only until the GH200 work; on arm64 its stages stop the build with a plain message. `qcw engine build` chooses the gpu image on an x86-64 computer where `nvidia-smi` is found and the cpu image otherwise, both for the download and for `--from-source`.
- Ubuntu packages are pinned to a fixed snapshot and Python packages install with `--require-hashes`, so no build step fetches an unpinned package. `container/engine/apt-packages.txt` pins the four packages the image asks for, and `scripts/apt-debs.sh` writes `apt-debs-<base>-<arch>.txt`: every `.deb` file apt installs for those pins on each pinned base, by pool path and SHA-256, read from the snapshot's signed indexes. The amd64 lists come from apt's install plan in each base. The arm64 list uses the same versions as the amd64 cpu list and reads their arm64 files from the same snapshot, because the snapshot service refuses `ubuntu-ports` and its snapshot of the primary archive serves arm64 (`docs/evidence/2026-12-04-arm64-inputs`). The lists install `patch`, which the plain Ubuntu base lacks and the PySCF patch step needs.
- The build installs those files with `dpkg` and reads no package index, because the snapshot service answered 500, 502 and 503 to most requests for hours on 9 December 2026 and CI failed on both architectures even with apt's retries. `os-packages.sh` tries each file from the snapshot's pool, then Launchpad's copy of the primary archive, then the live archive's pool, and `apt-helper` refuses any file whose SHA-256 differs from the list. TLS peer verification is off for the snapshot and Launchpad hosts during that step only, because the base has no CA certificates until the step installs them; the pinned SHA-256 carries the integrity check.
- The engine's home and CuPy cache folders have mode 1777, because on Linux the container runs as the researcher's UID. A cpu image reports that it has no GPU support and that GPU jobs need the gpu image.
- `docker run` names the image by the ID the runner records, so a moved tag cannot make a result name the wrong image.
- A GPU job waits for a free GPU and never moves to the CPU, so a batch's results come from one numerical path.
- No job fails because Docker or a connection is down; the target reports `UNKNOWN`. Run windows never stop a running job, because version 1 has no checkpoints.

### The service and the command line

- The service listens before it rebuilds its index and reconciles, and answers 503 `not_ready` meanwhile, because a large rebuild outlasts the command line's 30-second start wait. It probes Docker only when a job could start.
- Autostart passes `--if-not-running`, which exits 0 when a service already runs, so launchd and systemd do not restart it in a loop.
- Every child process starts with `hidden_window_options()` (`CREATE_NO_WINDOW`, without `DETACHED_PROCESS`, beside which Windows ignores it), or each docker call opens a console window.
- `qcw` writes UTF-8, because Windows writes pipes in cp1252.
- A command never asks a question when an actor label, `--no-input`, `QCW_NO_INPUT` or `--json` is set, or a stream is not a console, because agents cannot answer. Windows checks `GetConsoleMode`, because `isatty()` is true for the null device.
- In that same non-interactive mode, `qcw run` and `qcw jobs wait` exit 9 once every job they follow waits for the researcher's approval, and the jobs stay queued. Every script an agent submits waits for approval by default, and an agent's tool call that blocked until a person approved would run into the agent's own time limit. `--wait-for-approval` keeps waiting; a person at a console sees the message and the command waits.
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

Apptainer builds run in a Slurm job, because login nodes are shared. The build job asks for 4 CPUs, 8 GB of memory and 2 hours (`BUILD_CPUS, BUILD_MEMORY, BUILD_TIME` in `remote/images.py`, provisional), and neither the code nor its history records a reason for these values. The image file (a SIF, or a `.sqsh` for enroot) is named by the Docker image ID, so a cluster result names the same image as a local one, and its size, time and SHA-256 are checked before each job.

`qcw targets image build` puts the published image of the target's architecture and variant (`--variant`, or the target's `image_variant`) on the target. A Docker workstation whose probe reached GHCR pulls it by manifest digest, and the workbench checks the image ID against the release record and tags it `qcw-engine:<ENGINE_VERSION>-<variant>-<arch>`; a failed pull falls back to the upload, and an ID that differs from the record fails the build (`test_remote_images.py`). The upload sends the local image when its architecture and variant match, and otherwise pulls the published image to this computer first. The docker pull time limit is 1 hour (`PULL_TIMEOUT_SECONDS`, provisional). An Apptainer target whose login node did not report GHCR as unreachable gets a build job that runs `apptainer pull` by manifest digest and writes the record's image ID as the SIF's digest, with nothing uploaded. The job exits 75 when the node's `curl` gets no answer from GHCR within 10 s or the pull fails with a network error, and the workbench then uploads the image once instead (`test_remote_images.py`, and on the Slurm test cluster, whose nodes have no registry access).

### Published engine images on GHCR

The developer approved on 2026-12-04 that the project publishes built engine images on the GitHub Container Registry under the quachem organisation, and on 2026-12-08 that the engine is published as layered images. GitHub Actions builds them from tagged releases on native amd64 and arm64 runners. Four images share layers: `ghcr.io/quachem/engine:<ENGINE_VERSION>-cpu` (Ubuntu and the core layer, with PySCF and the job runner), `-gpu` (the CUDA base, the core layer and the GPU layer with GPU4PySCF and the patched Libxc), and `-cpu-full` and `-gpu-full`, which add the QM/MM layer (OpenMM, PDBFixer, openff-forcefields) and the Materials layer (ASE, spglib). The CPU images hold amd64 and arm64, and the GPU images amd64, with arm64 GH200 to follow. The name leaves out the app's name, so the rename does not move it.

- Four images are the smallest set that covers every target: the add-ons together are small next to the GPU layer, and Docker downloads only the layers a computer lacks, so separate QM/MM and Materials images would double the build matrix for little saving.
- The core and add-on layers are built once per architecture and copied into every image with `COPY --link`, so they are byte-identical and every image computes with the same pinned PySCF. A CI check compares the layer digests.
- The workbench gives a target without a usable NVIDIA GPU a CPU image. A job that needs an add-on gets a `full` image, or the workbench says which layer the target's image lacks. Results record the image ID and the variant.
- The developer approved the add-on packages as engine dependencies on 2026-12-08; their licences are recorded under "Dependency licences" before they enter the image.
- The builds use the runners' own `docker buildx` with registry layer caching and push with the workflow's token, so no third-party action and no new runtime dependency is added.
- A published tag is never replaced. Each release attaches `engine-images.json` with every image's manifest digest and image ID, and lists the images in its notes. `qcw engine build` pulls by digest and checks the image ID; `--from-source` builds locally.
- Each image names the exact source of its GPL, LGPL and MPL components as links in `/opt/qcw/licenses/SOURCES.md`, and the project does not re-host the sources (decided by the developer on 2026-12-09, in place of a written offer of source; see "Publishing an engine image").
- Remote targets pull from GHCR where they can reach it (`docker pull`, `apptainer pull`, or a checked layer download in the enroot build job) and fall back to the upload from the researcher's computer.
- Design and plan: `docs/superpowers/specs/2026-12-04-arm64-engine-design.md`, `docs/superpowers/plans/2026-12-04-arm64-engine.md`.

### Pyxis and enroot on Slurm

Some university Slurm clusters run containers only through Pyxis and enroot (`srun --container-image=<file>.sqsh`), so a Slurm target's `runtime` may be `enroot`. SSH workstations keep Docker or Apptainer, because Pyxis runs containers only through `srun`. Probes on such a cluster set the design ([evidence](evidence/2026-12-03-pyxis-enroot-probes/README.md)):

- `enroot import` fails on the compute nodes, so the workbench exports the engine image as one flat root filesystem (`docker create`, `docker export`), and a Slurm build job packs it with `mksquashfs -all-root -comp zstd` on the node's local disk. The job empties `etc/fstab`, because enroot mounts its entries, and writes the image's environment to `etc/environment`, which enroot reads. `-all-root` makes every file root-owned and jobs run as the user, so the image's files must be world-readable, as the engine image's are, and `-comp zstd` needs squashfs-tools built with zstd. A `trap` removes the unpacked root, the partial files and the uploads when `scancel` or the time limit stops the job.
- The image's environment leaves out `NVIDIA_VISIBLE_DEVICES`, `NVIDIA_DRIVER_CAPABILITIES` and `NVIDIA_REQUIRE_CUDA`, so Pyxis and enroot decide GPU access from the job's allocation and a CPU-only node never runs enroot's NVIDIA hook. `HOME` is `/tmp`, because `/etc/environment` overrides the job's `HOME` and the image is read-only, while the container's `/tmp` is a private writable tmpfs. Every other value must be a plain word, checked on this computer and again in the build job.
- A job's `srun` asks for the job's CPUs with `--cpus-per-task`, because since Slurm 22.05 a step inside a batch job does not take them from the job. It mounts `/etc/slurm` when the node has it, because the site's task prolog runs inside the container. It runs the image read-only and without the home folder, and adds `--container-unshare=net` when `isolate_network` is on.
- When the container fails to start, Pyxis runs the command on the node itself, so the job checks that `/qcw-image` names the image ID and exits 97 otherwise, which the workbench reports as a failure of its own. For a `.sqsh` named in the settings, which the workbench did not build, the job checks only that `/qcw-image` exists, so a hand-built image must contain that file.
- The target check reports `srun`, `enroot` and `mksquashfs` without requiring them, because login nodes may lack them.
- Where the login node did not report GHCR as unreachable, the build job downloads the image itself with `qcw-fetch-image.sh` (curl, tar, sha256sum and POSIX tools only) instead of an upload: it gets an anonymous pull token, checks the manifest's SHA-256 against the manifest digest the release records, the config's against the image ID, and each gzip layer's before unpacking it on the node's local disk. It refuses absolute paths and `..` entries, applies whiteouts, and writes the environment from the image config with the same rules as above, which the job checks again. A download failure exits 75 and the workbench then uploads the image once; a failed check exits 1 (`test_fetch_image_script.py`, `test_remote_images.py`; the fallback on the Slurm test cluster, whose node has no curl). The download from GHCR on a real enroot cluster is untested until a cluster whose compute nodes reach the internet is available. Trust in a layer's contents comes from its pinned digest, so `tar` following a symbolic link that an earlier layer made is a documented limit.

Documented limits: old images are not deleted, and each engine version adds a file of about 4–5 GB. GPUs through enroot are untested until a cluster with supported GPUs is available. A site whose compute nodes lack `mksquashfs` cannot build the image, and the image state says so. The real engine ran through enroot on a Pyxis cluster on 2026-12-03 (manual check 10): a water single point and an optimisation with frequencies matched the same jobs run locally to 6e-14 Eh ([evidence](evidence/plan-3-manual-checks.md)).

### Job memory

A water job on a Slurm cluster with Pyxis failed after 23 s on 2026-12-03. Its target set no `mem_per_job`, so Slurm gave it the site's default of 500 MB, and PySCF planned for its own default of 4000 MB. Three changes follow from it.

- **Out-of-memory kills are reported.** When a job step is killed for its memory use, sacct can show the job as `FAILED` and only the step (`<id>.0`) as `OUT_OF_MEMORY`. The poll's `sacct` therefore lists steps (no `-X`), and a job with any step in `OUT_OF_MEMORY` fails with `scheduler_out_of_memory` (`tests/unit/test_slurm_parsing.py`). The automation guard allows this `sacct` from version 3. An older guard refuses it, so the workbench sends the `-X` form to that host, marks the guard outdated and names the reinstall command.
- **PySCF plans for the job's real memory (provisional).** The runner sets PySCF's `max_memory` to 75% of the memory the job can use: the cgroup limit (v2 `memory.max`, else v1 `memory.limit_in_bytes`, the smallest on the path to the root), else `SLURM_MEM_PER_NODE` or `SLURM_MEM_PER_CPU` times `SLURM_CPUS_ON_NODE`, else `MemAvailable`. PySCF counts only its own large arrays against `max_memory`, so the other 25% covers the interpreter and libraries, NumPy temporaries, BLAS and Libxc buffers, and file pages that the cgroup charges to the job. The project chose 75% as a margin and has not measured peak use against it. The result's provenance records the value, the limit and its source as `memory` (`runner/memory.py`, `tests/unit/test_runner_memory.py`).
- **New Slurm targets ask for 16G per job (provisional).** `DEFAULT_MEM_PER_JOB` in `jobs/targets.py` is the default of `qcw targets add-slurm --mem` and the targets page. By the project's estimate, the largest arrays of an analytic Hessian for 50 atoms in a triple-zeta basis (about 1,500 basis functions) take a few GB, so 16 GB leaves room. With the default 8 CPUs it is 2 GB per CPU, below the memory per core of typical cluster nodes, so it should not lengthen the wait. `--no-mem`, or an empty field, sends no `--mem`. Targets saved before this change keep their setting; one with no `mem_per_job` shows a warning in `qcw targets show` and on the targets page with the command `qcw targets set <name> --mem 16G`.

### Live progress of running jobs

The runner appends progress to `output/progress.jsonl`, because the engine container has no network and a file survives restarts and reads the same over SSH. The writer catches every error, so progress never changes a result (`test_progress_recording_never_changes_a_result_or_fails_a_job`). Remote executors read it only after their own polls. A script job's records use the stage `script` with an optional `message` of at most 200 characters, which `qcw_script.progress` writes at most once every five seconds. The record stays at schema version 1, because the app and the engine image ship together and a preset job's lines are unchanged.

### Script jobs

A script job runs the researcher's own PySCF script (design: `docs/superpowers/specs/2026-12-03-custom-script-jobs-design.md`, decided by the developer on 2026-12-03 and 2026-12-08).

- **Isolation on every runtime.** A script can do anything Python can do in its container, so every script job runs with no network whatever the target's `isolate_network` says, the bundle mounted read-only with only `output/` writable, no `/cache` mount, `HOME=/tmp` and `CUPY_CACHE_DIR=/tmp/qcw-cupy`. Without the shared kernel cache a script cannot change what later jobs compile. Docker, locally and on a workstation, adds `--network none --read-only --tmpfs /tmp:rw,exec,size=8g --pids-limit 4096 --cap-drop ALL --security-opt no-new-privileges` (`executors/base.py`, `script_docker_isolation`); a GPU script still runs with these flags (`docs/evidence/2026-12-03-script-jobs-probe`). The process limit of 4096 is provisional, chosen to stop a fork bomb while leaving room for a script's own worker processes. Apptainer and enroot get no extra flags. Apptainer starts every process with `PR_NO_NEW_PRIVS` set and disallows setuid files by default, and `--no-privs` and `--drop-caps` apply only to a container started as root ([security](https://apptainer.org/docs/user/latest/security.html), [security options](https://apptainer.org/docs/user/latest/security_options.html)). Its `--pids-limit` needs cgroups v2 with controllers delegated to the user ([cgroups](https://apptainer.org/docs/user/latest/cgroups.html)), which many clusters lack, so a job would fail to start there. Pyxis offers no capability or process-count option ([README](https://github.com/NVIDIA/pyxis)), and Slurm's own cgroup bounds a job on both runtimes. Apptainer runs with `--containall --cleanenv --net --network none` and the two binds. Pyxis with enroot runs with `--container-readonly --no-container-mount-home --no-container-remap-root --container-unshare=net` and the two mounts (`remote/jobscript.py`). Preset jobs keep their commands unchanged. The Docker settings were probed in `docs/evidence/2026-12-03-script-jobs-probe`. Whether `/tmp` stays writable under enroot's `--container-readonly` is not verified, because the containerised test cluster's `srun` shim checks only the options; it needs a run on a real Pyxis cluster.
- **Limits.** A script may be at most 256 KiB of UTF-8 text, with at most 20 input files of at most 10 MiB together, so that a script and its inputs fit the HTTP API's 16 MB request limit as base64 text. Names have 1 to 100 letters, digits, `.`, `_` or `-` and no folders, a script name ends in `.py`, and an input cannot be called `structure.xyz` or `structure.json` (`core/script.py`). The time limit is 1440 minutes by default (provisional, a safety stop rather than a measured figure) and 1 to 10080 minutes when set. At the limit or on a cancel, the runner sends SIGTERM to the script's process group, waits 30 seconds, then kills the group and any process that left it (`runner/script.py`). The runner reads at most 10,000 report lines of at most 1 MiB each and 32 MiB in all, keeps at most 100 structures and labels of at most 120 characters, and lists at most 10,000 output files without following links, so a result file stays small enough to read whole. Memory and CPUs follow the target as for a preset job.
- **The switch and the policy file.** Script jobs are on by default (`Settings.script_jobs`). Any credential can switch them off (`qcw settings script-jobs off`), and only a browser session can switch them on, as with the approval limits, so an agent can stop scripts but never start them. While they are off, the service refuses a script submission (409 `script_jobs_off`) and holds queued script jobs; running ones continue. An administrator's policy file overrides the researcher's settings. It is JSON at `C:\ProgramData\Quachem\policy.json` on Windows (the folder comes from the known-folder API `SHGetKnownFolderPath(FOLDERID_ProgramData)`, never from the `ProgramData` environment variable, which a caller can change), `/Library/Application Support/Quachem/policy.json` on macOS and `/etc/quachem/policy.json` elsewhere, and the service reads it when it starts (`service/policy.py`). `"script_jobs": false` switches script jobs off, and `"agent_script_approval": true` requires the approval of agent scripts. A missing file restricts nothing, and unknown keys are ignored. A file that cannot be read or is not a valid policy makes both restrictions, because an administrator who wrote one meant to restrict something, and the service log and `GET /service` give the reason. The policy file is an administrative default rather than a security boundary, because a program running as the researcher can start its own copy of the workbench.
- **The approval of agent scripts.** A script submitted with an actor label waits for approval on every route while `Settings.agent_script_approval` is on, its default (`jobs/approval.py`, `script_reasons`). The developer made it a setting on 2026-12-08, so a researcher who trusts their agent can let its scripts run. The researcher turns it off in Settings or with "Don't ask again for scripts from my agents" beside Approve, which sends `stop_asking_for_agent_scripts` with the approval. The service allows that only to a browser session without an actor label (403 otherwise, and 409 `agent_script_approval_forced_by_policy` while the policy file requires the approval), and a refused change approves nothing. Any credential can turn the approval back on (`qcw settings agent-script-approval on`). A labelled job that starts with no approval reason while the setting is off records `approval_skipped = "agent_script_approval_off"`. `ApprovalLimits.scripts_from_cli`, off by default, holds every script from the command line, labelled or not, for agents that set no label. Only a browser session approves, and the approval shows the whole script. `POST /auth/browser-code` refuses a request with an actor label (403), so a labelled agent that holds the token cannot sign a browser in, and `qcw open` sends its actor label. Each browser session also records the actor label of the request whose code made it, and a session made through a labelled request cannot turn the approval off. A program that runs as the researcher and sets no actor label can still use the token as the researcher does, as the trust model of the token says (`api/security.py`): it can sign a browser in, approve scripts and turn the approval off. `ApprovalLimits.scripts_from_cli` holds its scripts until the researcher approves them, but it cannot stop such a program from approving them itself. In non-interactive mode `qcw run` and `qcw jobs wait` exit 9 while jobs wait for approval ("The service and the command line").
- **The result model.** A script job's `output/result.json` is a `ScriptResult` (`core/script_result.py`), a separate model with `kind = "script"` and `schema_version = 1`; preset results keep schema version 2 and have no `kind`, and `parse_job_result` tells the two apart. The result is completed when the script exits with code 0, and failed otherwise with the reason, the exit code and the last 20 lines of the log. It lists the output files with their sizes and SHA-256, the reported values, and warnings for reports the runner could not read; an unreadable report never fails a job. A script that creates, replaces or links a name the runner reserves fails with `script_wrote_reserved_file`. On every way out, a cancel and an error included, the runner removes a `result.json` it did not write. The service reads every job's `result.json`, and a running job's `progress.jsonl`, only when it is a regular file reached without a link, opens it so that a FIFO never blocks, reads at most 64 MiB of a result (provisional), and describes an unreadable result by its position or schema location without repeating its content (`core/safe_files.py`, `core/result.py`). A script job's result counts only when the target saw the runner exit 0 or 2, or cannot say how it ended (a removed container); otherwise the job fails with `engine_crashed`, because a script that kills its runner could have written the file. Every place that shows, prints or exports a script result labels it "Computed by your script" with the validation-status note, and its energies never enter a set comparison, a minimum marking or a methods sentence's method. Progress records stay at version 1 ("Live progress of running jobs"), and the download for a paper is described under "The download for a paper (provisional)".

### The containerised Slurm test cluster

In `container/slurm-test/` the compute node has `CAP_SYS_ADMIN`, AppArmor unconfined and a writable `/sys/fs/cgroup`, because slurmd creates its own cgroup scope without systemd, and Docker's init is PID 1, because Slurm reads PID 1's cgroup as the root. The image also has squashfs-tools, pinned like the other packages, and an `srun` shim beside the `apptainer` shim: for a call with `--container-image` it checks the options a job script writes, records them, and either stands in for the container start or, when the image's `/qcw-image` marker differs, runs the command on the node as Pyxis does after a failed start; any other `srun` call goes to Slurm's own. The image installs the exact `.deb` files of `apt-debs-amd64.txt`, which `scripts/apt-debs.sh slurm-test` writes from the pins in `apt-packages.txt`, with the engine's fallback sources and SHA-256 checks, eight files at a time and for up to seven rounds (`install-debs.sh`), because the snapshot service's outage of 9 December 2026 also stopped this image's build. Slurm, munge, MariaDB and squashfs-tools are GPL; the project publishes only the Dockerfile and reaches the cluster over SSH, so its licence is unaffected ([GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#MereAggregation)).

### Interface styles, components and bundle budgets

- The page policy blocks run-time styles, so the interface uses Radix Slot, Tooltip and Popover only. Radix Select always renders a `<style>` element and wraps its list in react-remove-scroll, so the select (`components/ui/select.tsx`) is the workbench's own listbox in shadcn's Select look, built on Popover. Popover uses react-remove-scroll only in modal mode, so `popover.tsx` opens every popover non-modal and the build replaces react-remove-scroll with a stand-in that adds no styles (`vite.config.ts`). Radix Dialog and the menus stay out for the same reason (`components.test.ts`, `scripts/check-bundle.mjs`).
- The script editor (`submit/ScriptEditor.tsx`) is CodeMirror 6. CodeMirror adds its themes at run time through style-mod, as a `<style>` element in a page's head, which the page policy refuses. The build replaces style-mod with a stand-in that mounts nothing (`src/lib/no-style-mod.ts`), and the editor's styles are a stylesheet of its own (`submit/script-editor.css`): the layout rules of the view package's base theme in the workbench's colours, with syntax colours for `@lezer/highlight`'s `classHighlighter`, whose class names are fixed. `components.test.ts` checks that style-mod is the only package of the editor that adds styles. The New job form loads the editor with `import()`, so its 359 kB chunk and stylesheet load only when the researcher chooses "Your script", and the interface page stays under its 550,000-byte budget.
- `theme.css` clears Tailwind's palette, so every colour is a token in `tokens.ts` that `tokens.test.ts` checks against WCAG 2.2.
- The interface keeps its own "Instrument" colours (slate neutrals, four accents with teal the default); the brand palette of quachem.org was tried on 2 December 2026 and withdrawn at the developer's request. The focus ring is drawn in the accent, so a focused control never looks like an error, and `tokens.test.ts` checks it on every surface.
- Controls have depth instead of flat outlines: fields, selects, checkboxes and segmented tracks use a recessed fill (`field`) with an inset shadow, and their 3:1 `control` border is tested against that fill as well as every surface. Secondary buttons use a soft fill (`button`) with a hairline edge, because their text label identifies them (WCAG 1.4.11), and the label is tested at 4.5:1 on the fill. A chosen segment and a chosen option card carry an accent border, which meets 3:1. `#/design` shows every component in development builds only.
- The type scale matches the website: Inter with its cv11 and ss01 features, a 14 px body, 22 px page titles and 16 px section titles with slight negative tracking, and JetBrains Mono with tabular figures for data. Panels are cards with a hairline border, a 12 px radius and a soft shadow in the light theme, and controls are 36 px high (32 px small). The table header is not sticky, because the tables scroll sideways in their own box on narrow windows, and a sideways-scrolling box cannot keep a header fixed against the page as it scrolls.
- Routes are in the URL fragment with relative asset paths, so one `index.html` serves under any prefix, such as Open OnDemand.
- The event stream uses `fetch`, because `EventSource` cannot send the session-key header.
- React is overridden to one version, because Ketcher asks for React 18 and two copies break hooks. TypeScript stays at 5 for openapi-typescript 7.
- A bundle budget is the measured size rounded up to 10 kB plus 20 kB (550,000 bytes for the interface page since the Radix Popover was added, 900,000 for the editor page).
- Under `npm run dev` the sketcher never loads, because its sandboxed frame has origin "null", and allowing that origin would let any page read the dev server.
- Spectrum charts draw at their shown width (`ui/chart.tsx`), so text keeps one size on a wide screen. On 2 December 2026 the developer found the set chart's 1.25 px dashed lines hard to see, so the job's IR curve is 1.5 px and the set's series 1.75 px; sticks and measured marks keep 1.25 px and 1 px.
- Okabe–Ito and the colour-blind-safe states are the only palette, so every reader gets the same distinguishable colours: finished is blue, running violet and waiting for approval magenta, and chart series use the Okabe–Ito colours (Okabe and Ito, "Color Universal Design", 2008) with their dash patterns. Every state also has a text label, so colour is never the only cue.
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
