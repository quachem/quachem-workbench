"""The validation suite (spec section 6): tiers A0, A1, B and C.

It downloads cited reference data and checks each file's SHA-256, runs every calculation
through a workbench service of its own in the pinned engine image, and writes the
published report. Run it with ``python -m qchem_workbench.validation``.
"""
