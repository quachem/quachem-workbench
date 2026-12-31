#%Module1.0
# The Quachem engine: Python with PySCF and the packages in packages.md. Lmod and Environment
# Modules both read this file. Name the file after the version, for example
# modulefiles/quachem-engine/0.11.0, so that several versions can be installed side by side.

# The folder whose bin/ holds this version's python. install.sh fills it in.
set root /apps/quachem/VERSION

# If that python, or the GPU packages, need another module, load it here. For example:
# module load python/3.12
# module load cuda/12.6

proc ModulesHelp { } {
    puts stderr "Python with PySCF for Quachem Workbench (https://quachem.org)."
}
module-whatis "Python with PySCF for Quachem Workbench"
conflict quachem-engine

prepend-path PATH $root/bin
# Packages in a user's ~/.local do not replace the ones installed here.
setenv PYTHONNOUSERSITE 1
