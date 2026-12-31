# Packages in the quachem-engine module

`scripts/cluster_module.py` writes this list from the lock files. Every package comes from pypi.org, except where the list gives an address. The lock files hold the SHA-256 of each file that may be installed. The licences are recorded in [docs/decisions.md](https://github.com/quachem/quachem-workbench/blob/main/docs/decisions.md#dependency-licences).

## The engine (`requirements.lock`, 24 packages)

| Package | Version |
|---|---|
| annotated-types | 0.8.0 |
| argcomplete | 3.8.0 |
| attrs | 26.1.0 |
| basis-set-exchange | 0.12 |
| geometric | 1.1.1 |
| h5py | 3.16.0 |
| jsonschema | 4.26.0 |
| jsonschema-specifications | 2025.9.1 |
| networkx | 3.7 |
| numpy | 2.2.6 |
| pydantic | 2.14.4 |
| pydantic-core | 2.50.5 |
| pyscf | 2.15.1 |
| pyscf-dispersion | 1.7.0 |
| pyscf-properties | https://github.com/pyscf/properties/archive/4eee5a430fb47eca5962f36fdcaf75c2b87e7ede.tar.gz |
| referencing | 0.37.0 |
| regex | 2026.11.19 |
| rpds-py | 2026.9.1 |
| scipy | 1.18.1 |
| setuptools | 84.2.1 |
| six | 1.17.0 |
| typing-extensions | 4.16.0 |
| typing-inspection | 0.4.5 |
| unidecode | 1.4.0 |

## Build tools for the two source packages (`build.lock`, 7 packages)

| Package | Version |
|---|---|
| hatchling | 1.33.0 |
| packaging | 26.4 |
| pathspec | 1.1.1 |
| pluggy | 1.7.0 |
| setuptools | 84.2.1 |
| tomlkit | 0.15.3 |
| trove-classifiers | 2026.9.21.13 |

## GPU packages, only with --gpu (`gpu.lock`, 5 packages)

| Package | Version |
|---|---|
| cupy-cuda12x | 13.4.1 |
| cutensor-cu12 | 2.2.0 |
| fastrlock | 0.8.4 |
| gpu4pyscf-cuda12x | 1.9.2 |
| gpu4pyscf-libxc-cuda12x | 0.9.0 |
