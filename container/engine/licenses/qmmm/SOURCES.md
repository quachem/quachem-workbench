## QM/MM layer

The QM/MM layer holds OpenMM 8.6.1, PDBFixer 1.12.0, PROPKA 3.5.1 and the Open Force Field force fields (openff-forcefields 2026.11.0.post1). Its folder `/opt/qcw/licenses/qmmm` holds these files:

- `OpenMM-Licenses.txt` is OpenMM's licence file at its tag 8.6.1 (commit b399af4725573963b46d6c1083fdcf7a37615857), which OpenMM's wheel leaves out. The API and the Reference and CPU platforms are under the MIT licence, and the OpenCL platform, which the wheel ships as plugins in `OpenMM.libs`, is under the LGPL-3.0 (`../core/LGPL-3.0.txt` with `../core/GPL-3.0.txt`). Each plugin is a separate shared library, so you can replace it with your own build. The OpenCL platform's source is OpenMM's tag 8.6.1, https://github.com/openmm/openmm/archive/b399af4725573963b46d6c1083fdcf7a37615857.tar.gz, which the source bundle holds in `upstream/openmm`.
- `openff-forcefields-LICENSE` is the force fields' Creative Commons Attribution 4.0 licence (CC-BY-4.0). The force fields are the work of the Open Force Field Initiative (https://openforcefield.org), and this image redistributes them unmodified.

PDBFixer's MIT licence is in `pdbfixer-1.12.0.dist-info/licenses/LICENSE`. The image builds PDBFixer from its source distribution, https://files.pythonhosted.org/packages/da/bd/394c3185e4b9fbacf803651a374e99e597d3411d316784f8ea6d8fc17af5/pdbfixer-1.12.0.tar.gz with the SHA-256 82e54074b33eb00270e9a439c8633fcf82cd3ab7a36561b01425a260c0fc4143, which the source bundle holds in `upstream/pdbfixer`.

PROPKA 3.5.1 is under the LGPL-2.1 (`../core/LGPL-2.1.txt`). It is pure Python and installed unmodified from its wheel, so you can replace it. Its source distribution, https://files.pythonhosted.org/packages/76/6e/b409bfd37fbbcbaf41e485d2c6117027394cee12b7d6128b4e01b29c4843/propka-3.5.1.tar.gz, is in `upstream/propka`, and its repository is https://github.com/jensengroup/propka at the commit 94142ffc0433ed1095e8160b3531a43bca0340b0 of tag v3.5.1.
