# Sources and licences of this engine image

This image is the Quachem engine, built from `container/engine/Dockerfile` in https://github.com/quachem/quachem-workbench. The image's label `org.opencontainers.image.revision` names the commit, and the Dockerfile at that commit rebuilds the image. Every download in the build is fetched by git commit or checked against a pinned SHA-256, the base images are pinned by digest, the Ubuntu packages come from a fixed snapshot and the Python packages install from hashed locks. You can rebuild the image with your own version of any LGPL library in it.

Each layer of the image keeps its licence files in its own folder under `/opt/qcw/licenses`: `core` in every image, `gpu` in the gpu images, and `qmmm` and `materials` in the full images. The licence files that each Python package ships are kept in its `.dist-info` folder in `/opt/venv/lib/python3.12/site-packages`, and each Ubuntu package's copyright file is in `/usr/share/doc/<package>/copyright`.

The section "Source links" below gives the exact source of every component under the GPL, the LGPL or the MPL that the build adds to its base image: the source package of each Ubuntu package that the build installs, at the snapshot of Ubuntu's archive that the build installs it from, and each other component at a fixed commit or as a file with its SHA-256. The packages of the base images (`ubuntu:24.04`, and `nvidia/cuda:12.6.3-devel-ubuntu24.04` for the gpu images) are those images' own, and Ubuntu publishes the source of each of its packages at https://launchpad.net/ubuntu/+source/<source>.

After that section come the `SOURCES.md` files of the layers this image holds. Each describes its components and names their entries in the source links.

## Source links

Written by `scripts/engine_sources.py index` from `container/engine/source-debs.txt` and `container/engine/sources.json`.

### Ubuntu packages

The build installs these Ubuntu packages on the base image from the snapshot 20261124T000000Z of Ubuntu's archive (https://snapshot.ubuntu.com), which keeps every file it has published. Each link is the `.dsc` of the exact source version at that snapshot, and the source files it names are in the same folder. Each package's licence is in `/usr/share/doc/<package>/copyright`.

- `ca-certificates` 20260816ubuntu0.24.04.2, the source of ca-certificates=20260816ubuntu0.24.04.2, in cpu, cpu-full (amd64); cpu, cpu-full (arm64); gpu, gpu-full (amd64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/c/ca-certificates/ca-certificates_20260816ubuntu0.24.04.2.dsc
- `expat` 2.6.1-2ubuntu0.6, the source of libexpat1=2.6.1-2ubuntu0.6, in cpu, cpu-full (amd64); cpu, cpu-full (arm64); gpu, gpu-full (amd64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/e/expat/expat_2.6.1-2ubuntu0.6.dsc
- `media-types` 10.1.0, the source of media-types=10.1.0, in cpu, cpu-full (amd64); cpu, cpu-full (arm64); gpu, gpu-full (amd64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/m/media-types/media-types_10.1.0.dsc
- `netbase` 6.4, the source of netbase=6.4, in cpu, cpu-full (amd64); cpu, cpu-full (arm64); gpu, gpu-full (amd64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/n/netbase/netbase_6.4.dsc
- `openssl` 3.0.13-0ubuntu3.16, the source of openssl=3.0.13-0ubuntu3.16, in cpu, cpu-full (amd64); cpu, cpu-full (arm64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/o/openssl/openssl_3.0.13-0ubuntu3.16.dsc
- `patch` 2.7.6-7build3, the source of patch=2.7.6-7build3, in cpu, cpu-full (amd64); cpu, cpu-full (arm64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/p/patch/patch_2.7.6-7build3.dsc
- `python-pip` 24.0+dfsg-1ubuntu1.3, the source of python3-pip-whl=24.0+dfsg-1ubuntu1.3, in cpu, cpu-full (amd64); cpu, cpu-full (arm64); gpu, gpu-full (amd64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/universe/p/python-pip/python-pip_24.0+dfsg-1ubuntu1.3.dsc
- `python3-defaults` 3.12.3-0ubuntu2.1, the source of libpython3-stdlib=3.12.3-0ubuntu2.1, python3-minimal=3.12.3-0ubuntu2.1, python3-venv=3.12.3-0ubuntu2.1, python3=3.12.3-0ubuntu2.1, in cpu, cpu-full (amd64); cpu, cpu-full (arm64); gpu, gpu-full (amd64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/p/python3-defaults/python3-defaults_3.12.3-0ubuntu2.1.dsc
- `python3.12` 3.12.3-1ubuntu0.17, the source of libpython3.12-minimal=3.12.3-1ubuntu0.17, libpython3.12-stdlib=3.12.3-1ubuntu0.17, python3.12-minimal=3.12.3-1ubuntu0.17, python3.12-venv=3.12.3-1ubuntu0.17, python3.12=3.12.3-1ubuntu0.17, in cpu, cpu-full (amd64); cpu, cpu-full (arm64); gpu, gpu-full (amd64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/p/python3.12/python3.12_3.12.3-1ubuntu0.17.dsc
- `readline` 8.2-4build1, the source of libreadline8t64=8.2-4build1, readline-common=8.2-4build1, in cpu, cpu-full (amd64); cpu, cpu-full (arm64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/r/readline/readline_8.2-4build1.dsc
- `setuptools` 68.1.2-2ubuntu1.2, the source of python3-setuptools-whl=68.1.2-2ubuntu1.2, in cpu, cpu-full (amd64); cpu, cpu-full (arm64); gpu, gpu-full (amd64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/s/setuptools/setuptools_68.1.2-2ubuntu1.2.dsc
- `sqlite3` 3.45.1-1ubuntu2.9, the source of libsqlite3-0=3.45.1-1ubuntu2.9, in cpu, cpu-full (amd64); cpu, cpu-full (arm64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/s/sqlite3/sqlite3_3.45.1-1ubuntu2.9.dsc
- `tzdata` 2026f-0ubuntu0.24.04.1, the source of tzdata=2026f-0ubuntu0.24.04.1, in cpu, cpu-full (amd64); cpu, cpu-full (arm64); gpu, gpu-full (amd64): https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/t/tzdata/tzdata_2026f-0ubuntu0.24.04.1.dsc

### Other components

Each layer's section below names its components by these names. A link to a repository names the commit, and a link to a file gives its SHA-256.

- `unidecode`: Unidecode 1.4.0. GPL-2.0-or-later; core layer, in cpu, gpu, cpu-full, gpu-full.
  - source distribution: https://files.pythonhosted.org/packages/94/7d/a8a765761bbc0c836e397a2e48d498305a865b70a8600fd7a942e85dcf63/Unidecode-1.4.0.tar.gz, SHA-256 ce35985008338b676573023acc382d62c264f307c8f7963733405add37ea2b23
- `pathspec`: pathspec 1.1.1. MPL-2.0; core layer, in cpu, gpu, cpu-full, gpu-full.
  - source distribution: https://files.pythonhosted.org/packages/5a/82/42f767fc1c1143d6fd36efb827202a2d997a375e160a71eb2888a925aac1/pathspec-1.1.1.tar.gz, SHA-256 17db5ecd524104a120e173814c90367a96a98d07c45b2e10c2f3919fff91bf5a
- `dftd4`: dftd4 4.3.1 (libdftd4.so in pyscf-dispersion 1.7.0). LGPL-3.0-or-later; core layer, in cpu, gpu, cpu-full, gpu-full.
  - repository at tag v4.3.1: https://github.com/dftd4/dftd4/tree/1107ea7c7c2131719e306fd57a5f4a1579e2577e
- `simple-dftd3`: simple-dftd3 1.7.0 with gCP (libs-dftd3.so in pyscf-dispersion 1.7.0). LGPL-3.0-or-later; core layer, in cpu, gpu, cpu-full, gpu-full.
  - repository at tag v1.7.0: https://github.com/dftd3/simple-dftd3/tree/84cb7cddd8d6669c4ecd59b06d53e0d373656239
- `libxc`: Libxc 7.1.2 (libxc.so in PySCF 2.15.1). MPL-2.0; core layer, in cpu, gpu, cpu-full, gpu-full.
  - repository at tag 7.1.2: https://gitlab.com/libxc/libxc/-/tree/f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9
- `xcfun`: XCFun (libxcfun_itrf.so in PySCF 2.15.1). MPL-2.0; core layer, in cpu, gpu, cpu-full, gpu-full.
  - repository at the commit that PySCF 2.15.1's build fetches: https://github.com/dftlibs/xcfun/tree/a89b783497d4fe146b477ac7a053303ce4189e9a
- `gcc-4.8.5-el7`: GCC 4.8.5-44.el7 of CentOS 7: libgfortran 3, libgomp and libquadmath bundled in the PySCF, pyscf-dispersion, NumPy, SciPy and GPU4PySCF wheels. GPL-3.0-or-later WITH GCC-exception-3.1, LGPL-2.1-or-later (libquadmath); core layer, in cpu, gpu, cpu-full, gpu-full.
  - source RPM gcc 4.8.5-44.el7: https://vault.centos.org/7.9.2009/os/Source/SPackages/gcc-4.8.5-44.el7.src.rpm, SHA-256 642c4085f6af9565e39583e54a9d7a5d9e6b93dd8c8e9474aec8a892d6c7aa36
- `gcc-libraries-8.3.1-el7`: gcc-libraries 8.3.1-2.1.1.el7 of CentOS 7: libgfortran 5 bundled in the PySCF, pyscf-dispersion, NumPy, SciPy and GPU4PySCF wheels. GPL-3.0-or-later WITH GCC-exception-3.1; core layer, in cpu, gpu, cpu-full, gpu-full.
  - source RPM gcc-libraries 8.3.1-2.1.1.el7: https://vault.centos.org/7.9.2009/os/Source/SPackages/gcc-libraries-8.3.1-2.1.1.el7.src.rpm, SHA-256 cf2a1d2c2e5a56eb2e495c2638e64769b73db07555e1f7ce34cbd9feff6891f5
- `gcc-8.5.0-el8`: GCC 8.5.0-28.el8_10.alma.1 of AlmaLinux 8: libgfortran 5 and libquadmath bundled in the SciPy wheel. GPL-3.0-or-later WITH GCC-exception-3.1, LGPL-2.1-or-later (libquadmath); core layer, in cpu, gpu, cpu-full, gpu-full.
  - source RPM gcc 8.5.0-28.el8_10.alma.1: https://vault.almalinux.org/8.10/BaseOS/Source/Packages/gcc-8.5.0-28.el8_10.alma.1.src.rpm, SHA-256 c94dbbd2cd6d5d01a5a6822ea18f8ce34942c25a80e17b4682d547d5e652dbd0
- `libxc-gpu`: The gpu images' Libxc 7.1.2 (gpu4pyscf/lib/deps/lib/libxc.so), built with GPU4PySCF's prune patch and the workbench's host-memory patch. MPL-2.0; gpu layer, in gpu, gpu-full.
  - Libxc repository at tag 7.1.2: https://gitlab.com/libxc/libxc/-/tree/f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9
  - GPU4PySCF's prune patch: https://raw.githubusercontent.com/pyscf/gpu4pyscf/ec51bd32dcac670abf01a41001239c6b968d6381/gpu4pyscf/lib/libxc_prune.patch, SHA-256 e99235ecd9c6fb19d8de9d105de7dfc588135441d637e5eb9210fe15d838feda
  - the host-memory patch, in https://github.com/quachem/quachem-workbench at the image's revision: `container/engine/patches/libxc-host-memory-7.1.2.patch`, SHA-256 65d5a04d0f356d508fdbcbbcb60c1e927db15aec14e60229d1d61e81198ee225
- `openmm`: OpenMM 8.6.1, whose OpenCL platform plugins are under the LGPL. LGPL-3.0 (OpenCL platform), MIT (the rest); qmmm layer, in cpu-full, gpu-full.
  - repository at tag 8.6.1: https://github.com/openmm/openmm/tree/b399af4725573963b46d6c1083fdcf7a37615857
- `propka`: PROPKA 3.5.1. LGPL-2.1; qmmm layer, in cpu-full, gpu-full.
  - source distribution: https://files.pythonhosted.org/packages/76/6e/b409bfd37fbbcbaf41e485d2c6117027394cee12b7d6128b4e01b29c4843/propka-3.5.1.tar.gz, SHA-256 d8083b58d8c4c553ff8704c706190fe37ff82253adcd6e53b31d8ad7d6d52257
- `pdbfixer`: PDBFixer 1.12.0, which the image builds from this source distribution. MIT; qmmm layer, in cpu-full, gpu-full.
  - source distribution: https://files.pythonhosted.org/packages/da/bd/394c3185e4b9fbacf803651a374e99e597d3411d316784f8ea6d8fc17af5/pdbfixer-1.12.0.tar.gz, SHA-256 82e54074b33eb00270e9a439c8633fcf82cd3ab7a36561b01425a260c0fc4143
- `ase`: ASE 3.30.0. LGPL-2.1-or-later; materials layer, in cpu-full, gpu-full.
  - source distribution: https://files.pythonhosted.org/packages/a4/39/16ec32472c121d801aa079b0cf9bd7ab770c131d708680c6d99ce2ab5a5e/ase-3.30.0.tar.gz, SHA-256 59e1b1e5aa208775a6eb845d4d163450015fa7390851f3e7b73dee020cd830ff
