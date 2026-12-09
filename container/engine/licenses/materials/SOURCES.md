## Materials layer

The Materials layer holds ASE 3.30.0, spglib 2.8.0 and matplotlib 3.11.2 with the packages it needs. Its folder `/opt/qcw/licenses/materials` holds this file and the files `matplotlib-LICENSE_*`, which are the licences in matplotlib's `LICENSE` folder at its tag v3.11.2 (commit d3ca9172e392048ec242b90e8423e88d1a3000b2) that its wheel leaves out. They cover the fonts and code that matplotlib bundles, among them FreeType, HarfBuzz and libraqm in `matplotlib/ft2font`. The wheel keeps matplotlib's own licence in `matplotlib-3.11.2.dist-info/LICENSE` and the DejaVu and STIX font licences in `matplotlib/mpl-data/fonts/ttf`.

- ASE 3.30.0 is under the LGPL-2.1-or-later (`../core/LGPL-2.1.txt`). It is pure Python, so its installed `.py` files are its source. Its source distribution is https://files.pythonhosted.org/packages/a4/39/16ec32472c121d801aa079b0cf9bd7ab770c131d708680c6d99ce2ab5a5e/ase-3.30.0.tar.gz with the SHA-256 59e1b1e5aa208775a6eb845d4d163450015fa7390851f3e7b73dee020cd830ff, which the source bundle holds in `upstream/ase`, and its repository is https://gitlab.com/ase/ase at the commit 473e514041b602a7eb8e79710121bdf8e558a7a5 of tag 3.30.0.
- Pillow 13.0.0's licence and the licences of the libraries its wheel bundles are in `pillow-13.0.0.dist-info/licenses/LICENSE`.
- Portions of this software are copyright © The FreeType Project (https://freetype.org). All rights reserved. Pillow and matplotlib each hold FreeType 2.14.3, which they use under the FreeType License.

