## Core layer

The core layer holds the Python environment `/opt/venv` with PySCF, the packages it uses and the Quachem job runner. Its folder `/opt/qcw/licenses/core` holds these files:

- `LICENSE` and `NOTICE` are the workbench's Apache License 2.0 and its notice.
- `geomeTRIC-LICENSE` is geomeTRIC 1.1.1's BSD 3-clause Non-AI License. Its clause 4 bars the use of geomeTRIC to train machine-learning models, and the clause passes on to everyone who receives this image.
- `GPL-2.0.txt`, `GPL-3.0.txt`, `LGPL-2.1.txt`, `LGPL-3.0.txt` and `MPL-2.0.txt` are the licence texts, copied from Ubuntu's `/usr/share/common-licenses`.
- `GCC-RUNTIME-LIBRARY-EXCEPTION.txt` is version 3.1 of the exception, GCC's `COPYING.RUNTIME` at the tag `releases/gcc-8.3.0` (commit 4c44b708f11eec6fc02456e8577708d01ca92327).

PySCF's notice is kept in `pyscf-2.15.1.dist-info/licenses/NOTICE` and argcomplete's in `argcomplete-3.8.0.dist-info/licenses/NOTICE`.

The core's components under the GPL, the LGPL or the MPL, and their sources:

- Unidecode 1.4.0 is under the GPL-2.0-or-later, and basis-set-exchange imports it. It is pure Python, so its installed `.py` files are its source. Its source distribution is https://files.pythonhosted.org/packages/94/7d/a8a765761bbc0c836e397a2e48d498305a865b70a8600fd7a942e85dcf63/Unidecode-1.4.0.tar.gz with the SHA-256 ce35985008338b676573023acc382d62c264f307c8f7963733405add37ea2b23.
- pyscf-dispersion 1.7.0 (Apache-2.0) bundles two libraries under the LGPL-3.0-or-later in `pyscf/lib`. `libdftd4.so` is built from dftd4 v4.3.1, https://github.com/dftd4/dftd4/archive/1107ea7c7c2131719e306fd57a5f4a1579e2577e.tar.gz, and `libs-dftd3.so`, which also holds the gCP correction, from simple-dftd3 v1.7.0, https://github.com/dftd3/simple-dftd3/archive/84cb7cddd8d6669c4ecd59b06d53e0d373656239.tar.gz. Both also hold mctc-lib, and `libdftd4.so` holds multicharge (both Apache-2.0), at the versions that the build of each commit fetches. pyscf-dispersion's build is at https://github.com/pyscf/dispersion/tree/ad9de5f720321ce769c5238c966174b4ceb2f07f (tag v1.7.0). Each is a separate shared library, so you can replace it with your own build.
- PySCF 2.15.1's wheel holds Libxc 7.1.2 (`pyscf/lib/deps/lib/libxc.so`) and XCFun, both under the MPL-2.0. PySCF's build at its tag v2.15.1 (https://github.com/pyscf/pyscf/tree/643c127ea6f86811de060a7845184bf51235e5be, `pyscf/lib/CMakeLists.txt`) fetches them from https://gitlab.com/libxc/libxc/-/archive/7.1.2/libxc-7.1.2.tar.gz and from https://github.com/dftlibs/xcfun/archive/a89b783497d4fe146b477ac7a053303ce4189e9a.tar.gz. The image changes one PySCF file; the patch is kept in `/opt/qcw/sources`.
- The GCC runtime libraries that the Python wheels bundle are under the GPL-3.0-or-later with the GCC Runtime Library Exception (libgfortran, libgomp) or the LGPL-2.1-or-later (libquadmath). numpy and scipy list theirs, and their sources, in their `.dist-info` licence files. The libraries in `pyscf_dispersion.libs` come from CentOS 7, the base of the manylinux2014 build image: libgfortran 3 and libquadmath of GCC 4.8.5, https://vault.centos.org/7.9.2009/os/Source/SPackages/gcc-4.8.5-44.el7.src.rpm, and libgfortran 5 of GCC 8.3.1, https://vault.centos.org/7.9.2009/os/Source/SPackages/gcc-libraries-8.3.1-2.1.1.el7.src.rpm. Its OpenBLAS is under the BSD-3-Clause licence.

