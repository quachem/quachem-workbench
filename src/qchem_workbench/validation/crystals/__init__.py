"""The validation tiers of periodic DFT (docs/superpowers/specs/2026-12-08-periodic-dft-design.md,
section 8).

Each tier is a list of cases, and each case is one command that writes its own result file, so the
cases can run as separate jobs on a cluster that has no Docker. Run them and write the report with
``python -m qchem_workbench.validation.crystals``.
"""
