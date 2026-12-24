from dataclasses import dataclass


@dataclass(frozen=True)
class Citation:
    key: str
    short: str
    full: str


# Each entry is checked against the publisher's record (DOI or arXiv) before any methods
# paragraph is shown to a researcher. Crossref confirmed on 2026-12-01: Yanai et al. 2004
# (10.1016/j.cplett.2004.06.011), Hirata and Head-Gordon 1999 (10.1016/S0009-2614(99)01149-5)
# and Casida 1995 (10.1142/9789812830586_0005, pp. 155-192).
_ALL = [
    Citation("camb3lyp", "Yanai et al., 2004",
             "T. Yanai, D. P. Tew, N. C. Handy, A new hybrid exchange-correlation functional "
             "using the Coulomb-attenuating method (CAM-B3LYP), Chem. Phys. Lett. 393, 51 "
             "(2004)."),
    Citation("casida", "Casida, 1995",
             "M. E. Casida, Time-dependent density functional response theory for molecules, "
             "in Recent Advances in Density Functional Methods, Part I, pp. 155-192 (World "
             "Scientific, 1995)."),
    Citation("tda", "Hirata and Head-Gordon, 1999",
             "S. Hirata, M. Head-Gordon, Time-dependent density functional theory within the "
             "Tamm-Dancoff approximation, Chem. Phys. Lett. 314, 291 (1999)."),
    Citation("peach2008", "Peach et al., 2008",
             "M. J. G. Peach, P. Benfield, T. Helgaker, D. J. Tozer, Excitation energies in "
             "density functional theory: An evaluation and a diagnostic test, J. Chem. Phys. "
             "128, 044118 (2008)."),
    Citation("iefpcm", "Cancès et al., 1997",
             "E. Cancès, B. Mennucci, J. Tomasi, A new integral equation formalism for the "
             "polarizable continuum model: Theoretical background and applications to "
             "isotropic and anisotropic dielectrics, J. Chem. Phys. 107, 3032 (1997)."),
    Citation("pcm-noneq", "Cossi and Barone, 2000",
             "M. Cossi, V. Barone, Solvent effect on vertical electronic transitions by the "
             "polarizable continuum model, J. Chem. Phys. 112, 2427 (2000)."),
    Citation("swig", "Lange and Herbert, 2010",
             "A. W. Lange, J. M. Herbert, A smooth, nonsingular, and faithful discretization "
             "scheme for polarizable continuum models: The switching/Gaussian approach, "
             "J. Chem. Phys. 133, 244111 (2010)."),
    Citation("pyscf", "Sun et al., 2020",
             "Q. Sun et al., Recent developments in the PySCF program package, "
             "J. Chem. Phys. 153, 024109 (2020)."),
    Citation("gpu4pyscf-2024a", "Wu et al., 2024",
             "X. Wu et al., Enhancing GPU-acceleration in the Python-based Simulations of "
             "Chemistry Framework, arXiv:2404.09452 (2024)."),
    Citation("gpu4pyscf-2024b", "Li et al., 2024",
             "R. Li, Q. Sun, X. Zhang, G. K.-L. Chan, Introducing GPU-acceleration into the "
             "Python-based Simulations of Chemistry Framework, arXiv:2407.09700 (2024)."),
    Citation("libxc", "Lehtola et al., 2018",
             "S. Lehtola, C. Steigemann, M. J. T. Oliveira, M. A. L. Marques, Recent "
             "developments in libxc – A comprehensive library of functionals for density "
             "functional theory, SoftwareX 7, 1 (2018)."),
    # Crossref confirmed on 2026-12-21: 10.1002/jcc.540150102, 10.1021/j100377a021,
    # 10.1063/1.1749604, 10.1515/zpch-1932-1920 and 10.1002/chem.201200497.
    Citation("bofill", "Bofill, 1994",
             "J. M. Bofill, Updated Hessian matrix and the restricted step method for locating "
             "transition structures, J. Comput. Chem. 15, 1 (1994)."),
    Citation("gonzalez-schlegel", "Gonzalez and Schlegel, 1990",
             "C. Gonzalez, H. B. Schlegel, Reaction path following in mass-weighted internal "
             "coordinates, J. Phys. Chem. 94, 5523 (1990)."),
    Citation("eyring", "Eyring, 1935",
             "H. Eyring, The activated complex in chemical reactions, J. Chem. Phys. 3, 107 "
             "(1935)."),
    Citation("wigner", "Wigner, 1932",
             "E. Wigner, Über das Überschreiten von Potentialschwellen bei chemischen "
             "Reaktionen, Z. Phys. Chem. B 19, 203 (1932)."),
    Citation("grimme-qrrho", "Grimme, 2012",
             "S. Grimme, Supramolecular binding thermodynamics by dispersion-corrected density "
             "functional theory, Chem. Eur. J. 18, 9955 (2012)."),
    Citation("geometric", "Wang and Song, 2016",
             "L.-P. Wang, C. Song, Geometry optimization made simple with translation and "
             "rotation coordinates, J. Chem. Phys. 144, 214108 (2016)."),
    Citation("r2scan3c", "Grimme et al., 2021",
             "S. Grimme, A. Hansen, S. Ehlert, J.-M. Mewes, r2SCAN-3c: A \"Swiss army knife\" "
             "composite electronic-structure method, J. Chem. Phys. 154, 064103 (2021)."),
    Citation("r2scan", "Furness et al., 2020",
             "J. W. Furness, A. D. Kaplan, J. Ning, J. P. Perdew, J. Sun, Accurate and "
             "numerically efficient r2SCAN meta-generalized gradient approximation, "
             "J. Phys. Chem. Lett. 11, 8208 (2020)."),
    Citation("d4", "Caldeweyher et al., 2019",
             "E. Caldeweyher et al., A generally applicable atomic-charge dependent London "
             "dispersion correction, J. Chem. Phys. 150, 154122 (2019)."),
    Citation("gcp", "Kruse and Grimme, 2012",
             "H. Kruse, S. Grimme, A geometrical correction for the inter- and intra-molecular "
             "basis set superposition error in Hartree-Fock and density functional theory "
             "calculations for large systems, J. Chem. Phys. 136, 154101 (2012)."),
    Citation("d3", "Grimme et al., 2010",
             "S. Grimme, J. Antony, S. Ehrlich, H. Krieg, A consistent and accurate ab initio "
             "parametrization of density functional dispersion correction (DFT-D) for the 94 "
             "elements H-Pu, J. Chem. Phys. 132, 154104 (2010)."),
    Citation("bj", "Grimme et al., 2011",
             "S. Grimme, S. Ehrlich, L. Goerigk, Effect of the damping function in dispersion "
             "corrected density functional theory, J. Comput. Chem. 32, 1456 (2011)."),
    Citation("b3lyp", "Becke, 1993",
             "A. D. Becke, Density-functional thermochemistry. III. The role of exact exchange, "
             "J. Chem. Phys. 98, 5648 (1993)."),
    Citation("lyp", "Lee et al., 1988",
             "C. Lee, W. Yang, R. G. Parr, Development of the Colle-Salvetti correlation-energy "
             "formula into a functional of the electron density, Phys. Rev. B 37, 785 (1988)."),
    Citation("pbe0", "Adamo and Barone, 1999",
             "C. Adamo, V. Barone, Toward reliable density functional methods without "
             "adjustable parameters: The PBE0 model, J. Chem. Phys. 110, 6158 (1999)."),
    Citation("wb97x3c", "Müller et al., 2023",
             "M. Müller, A. Hansen, S. Grimme, ωB97X-3c: A composite range-separated hybrid "
             "DFT method with a molecule-optimized polarized valence double-ζ basis set, "
             "J. Chem. Phys. 158, 014103 (2023)."),
    Citation("wb97xv", "Mardirossian and Head-Gordon, 2014",
             "N. Mardirossian, M. Head-Gordon, ωB97X-V: A 10-parameter, range-separated hybrid, "
             "generalized gradient approximation density functional with nonlocal correlation, "
             "designed by a survival-of-the-fittest strategy, Phys. Chem. Chem. Phys. 16, 9904 "
             "(2014)."),
    Citation("vv10", "Vydrov and Van Voorhis, 2010",
             "O. A. Vydrov, T. Van Voorhis, Nonlocal van der Waals density functional: The "
             "simpler the better, J. Chem. Phys. 133, 244103 (2010)."),
    Citation("def2", "Weigend and Ahlrichs, 2005",
             "F. Weigend, R. Ahlrichs, Balanced basis sets of split valence, triple zeta "
             "valence and quadruple zeta valence quality for H to Rn: Design and assessment of "
             "accuracy, Phys. Chem. Chem. Phys. 7, 3297 (2005)."),
    # The def2 effective core potentials. The works and the elements they define are those that
    # basis-set-exchange 0.12 lists as "ECP basis set for Ahlrichs def2" for def2-SVP, def2-TZVP
    # and def2-QZVP (basis_set_exchange.api.get_references); titles and pages are as it gives them.
    Citation("leininger1996a", "Leininger et al., 1996",
             "T. Leininger, A. Nicklass, W. Küchle, H. Stoll, M. Dolg, A. Bergner, The accuracy "
             "of the pseudopotential approximation: non-frozen-core effects for spectroscopic "
             "constants of alkali fluorides XF (X = K, Rb, Cs), Chem. Phys. Lett. 255, 274 "
             "(1996)."),
    Citation("kaupp1991a", "Kaupp et al., 1991",
             "M. Kaupp, P. v. R. Schleyer, H. Stoll, H. Preuss, Pseudopotential approaches to "
             "Ca, Sr, and Ba hydrides. Why are some alkaline earth MX2 compounds bent?, "
             "J. Chem. Phys. 94, 1360 (1991)."),
    Citation("metz2000a", "Metz et al., 2000a",
             "B. Metz, H. Stoll, M. Dolg, Small-core multiconfiguration-Dirac-Hartree-Fock-"
             "adjusted pseudopotentials for post-d main group elements: Application to PbH and "
             "PbO, J. Chem. Phys. 113, 2563 (2000)."),
    Citation("peterson2003b", "Peterson et al., 2003",
             "K. A. Peterson, D. Figgen, E. Goll, H. Stoll, M. Dolg, Systematically convergent "
             "basis sets with relativistic pseudopotentials. II. Small-core pseudopotentials "
             "and correlation consistent basis sets for the post-d group 16-18 elements, "
             "J. Chem. Phys. 119, 11113 (2003)."),
    Citation("metz2000b", "Metz et al., 2000b",
             "B. Metz, M. Schweizer, H. Stoll, M. Dolg, W. Liu, A small-core multiconfiguration "
             "Dirac-Hartree-Fock-adjusted pseudopotential for Tl - application to TlX (X = F, "
             "Cl, Br, I), Theor. Chem. Acc. 104, 22 (2000)."),
    # The dhf-* basis sets' ECPs, as basis-set-exchange 0.12 lists them for dhf-SVP, dhf-TZVP and
    # dhf-QZVP ("dhf-ECP"); the other works are those of the def2 ECPs above.
    Citation("lim2005a", "Lim et al., 2005",
             "I. S. Lim, P. Schwerdtfeger, B. Metz, H. Stoll, All-electron and relativistic "
             "pseudopotential studies for the group 1 element polarizabilities from K to "
             "element 119, J. Chem. Phys. 122, 104103 (2005)."),
    Citation("lim2006a", "Lim et al., 2006",
             "I. S. Lim, H. Stoll, P. Schwerdtfeger, Relativistic small-core energy-consistent "
             "pseudopotentials for the alkaline-earth elements from Ca to Ra, J. Chem. Phys. "
             "124, 034107 (2006)."),
    Citation("peterson2006a", "Peterson et al., 2006",
             "K. A. Peterson, B. C. Shepler, D. Figgen, H. Stoll, On the spectroscopic and "
             "thermochemical properties of ClO, BrO, IO, and their anions, J. Phys. Chem. A "
             "110, 13877 (2006)."),
    # NMR shieldings, shifts and conformers. Crossref confirmed on 2026-12-21
    # (docs/decisions.md, "NMR references and their programs").
    Citation("ditchfield", "Ditchfield, 1974",
             "R. Ditchfield, Self-consistent perturbation theory of diamagnetism, Mol. Phys. 27, "
             "789 (1974)."),
    Citation("wolinski", "Wolinski et al., 1990",
             "K. Wolinski, J. F. Hinton, P. Pulay, Efficient implementation of the "
             "gauge-independent atomic orbital method for NMR chemical shift calculations, "
             "J. Am. Chem. Soc. 112, 8251 (1990)."),
    Citation("pcsseg", "Jensen, 2015",
             "F. Jensen, Segmented contracted basis sets optimized for nuclear magnetic "
             "shielding, J. Chem. Theory Comput. 11, 132 (2015)."),
    Citation("delta50", "Cohen et al., 2023",
             "R. D. Cohen, J. S. Wood, Y.-H. Lam, A. V. Buevich, E. C. Sherer, M. Reibarkh, "
             "R. T. Williamson, G. E. Martin, DELTA50: A highly accurate database of "
             "experimental 1H and 13C NMR chemical shifts applied to DFT benchmarking, "
             "Molecules 28, 2449 (2023)."),
    Citation("etkdg", "Riniker and Landrum, 2015",
             "S. Riniker, G. A. Landrum, Better informed distance geometry: Using what we know "
             "to improve conformation generation, J. Chem. Inf. Model. 55, 2562 (2015)."),
    Citation("etkdgv3", "Wang et al., 2020",
             "S. Wang, J. Witek, G. A. Landrum, S. Riniker, Improving conformer generation for "
             "small rings and macrocycles based on distance geometry and experimental "
             "torsional-angle preferences, J. Chem. Inf. Model. 60, 2044 (2020)."),
    Citation("mmff94", "Halgren, 1996",
             "T. A. Halgren, Merck molecular force field. I. Basis, form, scope, "
             "parameterization, and performance of MMFF94, J. Comput. Chem. 17, 490 (1996)."),
    Citation("crest", "Pracht et al., 2020",
             "P. Pracht, F. Bohle, S. Grimme, Automated exploration of the low-energy chemical "
             "space with fast quantum chemical methods, Phys. Chem. Chem. Phys. 22, 7169 "
             "(2020)."),
    Citation("rdkit", "RDKit",
             "RDKit: Open-source cheminformatics, https://www.rdkit.org."),
    Citation("pyscf-properties", "pyscf/properties",
             "pyscf/properties, https://github.com/pyscf/properties, commit "
             "4eee5a430fb47eca5962f36fdcaf75c2b87e7ede."),
    # Backs the caveat note on the omegaB97X-V method; no method lists it in `citations`.
    Citation("najibi-goerigk-2018", "Najibi and Goerigk, 2018",
             "A. Najibi, L. Goerigk, The nonlocal kernel in van der Waals density functionals "
             "as an additive correction: An extensive analysis with special emphasis on the "
             "B97M-V and ωB97M-V approaches, J. Chem. Theory Comput. 14, 5725 (2018)."),
    # QM/MM. Crossref confirmed each DOI on 2026-12-21.
    Citation("openmm8", "Eastman et al., 2024",
             "P. Eastman et al., OpenMM 8: Molecular dynamics simulation with machine "
             "learning potentials, J. Phys. Chem. B 128, 109 (2024)."),
    Citation("ff14sb", "Maier et al., 2015",
             "J. A. Maier, C. Martinez, K. Kasavajhala, L. Wickstrom, K. E. Hauser, "
             "C. Simmerling, ff14SB: Improving the accuracy of protein side chain and backbone "
             "parameters from ff99SB, J. Chem. Theory Comput. 11, 3696 (2015)."),
    Citation("ff19sb", "Tian et al., 2020",
             "C. Tian, K. Kasavajhala, K. A. A. Belfon, L. Raguette, H. Huang, A. N. Migues, "
             "J. Bickel, Y. Wang, J. Pincay, Q. Wu, C. Simmerling, ff19SB: Amino-acid-specific "
             "protein backbone parameters trained against quantum mechanics energy surfaces in "
             "solution, J. Chem. Theory Comput. 16, 528 (2020)."),
    Citation("tip3p", "Jorgensen et al., 1983",
             "W. L. Jorgensen, J. Chandrasekhar, J. D. Madura, R. W. Impey, M. L. Klein, "
             "Comparison of simple potential functions for simulating liquid water, J. Chem. "
             "Phys. 79, 926 (1983)."),
    Citation("sage", "Boothroyd et al., 2023",
             "S. Boothroyd et al., Development and benchmarking of Open Force Field 2.0.0: The "
             "Sage small molecule force field, J. Chem. Theory Comput. 19, 3251 (2023)."),
    Citation("propka3", "Olsson et al., 2011",
             "M. H. M. Olsson, C. R. Søndergaard, M. Rostkowski, J. H. Jensen, PROPKA3: "
             "Consistent treatment of internal and surface residues in empirical pKa "
             "predictions, J. Chem. Theory Comput. 7, 525 (2011)."),
    Citation("lin-truhlar-2005", "Lin and Truhlar, 2005",
             "H. Lin, D. G. Truhlar, Redistributed charge and dipole schemes for combined "
             "quantum mechanical and molecular mechanical calculations, J. Phys. Chem. A 109, "
             "3991 (2005)."),
    Citation("senn-thiel-2009", "Senn and Thiel, 2009",
             "H. M. Senn, W. Thiel, QM/MM methods for biomolecular systems, Angew. Chem. Int. "
             "Ed. 48, 1198 (2009)."),
]

# Element -> the citation key of the def2 effective core potential that defines it.
DEF2_ECP_CITATION: dict[str, str] = {
    **dict.fromkeys(("Rb", "Cs"), "leininger1996a"),
    **dict.fromkeys(("Sr", "Ba"), "kaupp1991a"),
    **dict.fromkeys(("In", "Sn", "Sb", "Pb", "Bi"), "metz2000a"),
    **dict.fromkeys(("Te", "I", "Xe", "Po", "At", "Rn"), "peterson2003b"),
    "Tl": "metz2000b",
}

DHF_ECP_CITATION: dict[str, str] = {
    **dict.fromkeys(("Rb", "Cs"), "lim2005a"),
    **dict.fromkeys(("Sr", "Ba"), "lim2006a"),
    **dict.fromkeys(("In", "Sn", "Sb", "Pb", "Bi"), "metz2000a"),
    **dict.fromkeys(("Te", "Xe", "Po", "At", "Rn"), "peterson2003b"),
    "I": "peterson2006a",
    "Tl": "metz2000b",
}

# Basis-set family (the start of PySCF's spelling of the name) -> element -> citation key.
ECP_CITATIONS: dict[str, dict[str, str]] = {"def2": DEF2_ECP_CITATION, "dhf": DHF_ECP_CITATION}

CITATIONS: dict[str, Citation] = {c.key: c for c in _ALL}
