## GPU layer

The GPU layer holds GPU4PySCF 1.9.2, its Libxc wheel gpu4pyscf-libxc-cuda12x 0.9.0, CuPy 13.4.1 and cuTENSOR 2.2.0, built for NVIDIA GPUs. Its folder `/opt/qcw/licenses/gpu` holds these files:

- `NVIDIA-Deep-Learning-Container-License.txt` is NVIDIA's licence for the CUDA base image (`nvidia/cuda:12.6.3-devel-ubuntu24.04`), copied from the base image's `/NGC-DL-CONTAINER-LICENSE`. Its terms apply to the CUDA components of this image.
- `CUTLASS-LICENSE.txt` is the BSD-3-Clause licence of CUTLASS v3.6.0 (commit bf9da7b76c766d7ee7d536afc77880a4ef1f1156), which GPU4PySCF compiles into `gpu4pyscf/lib/libcupy_helper.so`.
- `CCCL-LICENSE.txt` is the licence of CUDA's C++ core libraries 2.7.0 (commit b5fe509fd11a925f90d6495176707cc1184eed9d of https://github.com/NVIDIA/cccl). GPU4PySCF compiles Thrust (Apache-2.0) and CUB (BSD-3-Clause) from them into `gpu4pyscf/lib/libpbc.so`.

GPU4PySCF's wheel ships only its own Apache-2.0 licence. Its libraries link NVIDIA's CUDA runtime statically, which the CUDA EULA (https://docs.nvidia.com/cuda/eula/index.html) lets applications redistribute. The wheel also bundles libgfortran 5, libgomp and libquadmath in `gpu4pyscf_cuda12x.libs`, which its SBOM (`gpu4pyscf_cuda12x-1.9.2.dist-info/sboms/auditwheel.cdx.json`) names as the CentOS 7 packages libgfortran5 8.3.1-2.1.1.el7, libgomp 4.8.5-44.el7 and libquadmath 4.8.5-44.el7. Their licences are `../core/GPL-3.0.txt` with `../core/GCC-RUNTIME-LIBRARY-EXCEPTION.txt` and `../core/LGPL-2.1.txt`, and their sources are https://vault.centos.org/7.9.2009/os/Source/SPackages/gcc-libraries-8.3.1-2.1.1.el7.src.rpm and https://vault.centos.org/7.9.2009/os/Source/SPackages/gcc-4.8.5-44.el7.src.rpm, which the source bundle holds in `upstream/gcc-libraries-8.3.1-el7` and `upstream/gcc-4.8.5-el7` (listed with the core layer).

CuPy's licence and its bundled code's notices are in `cupy_cuda12x-13.4.1.dist-info/license.rst`, and cuTENSOR's licence is `cutensor/LICENSE`, both in site-packages. cuTENSOR and the CUDA libraries are NVIDIA's proprietary software, redistributed unmodified.

This image's Libxc is a modified version of Libxc 7.1.2 under the MPL-2.0 (`../core/MPL-2.0.txt`), built with GPU4PySCF's `libxc_prune.patch` and the workbench's host-memory patch. `/opt/qcw/sources` keeps its unmodified source (`libxc-7.1.2-f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9.tar.gz`), both patches and Libxc's licence. The source bundle holds both patches in `upstream/libxc-gpu` and Libxc 7.1.2's source in `upstream/libxc`.

