"""Write tests/fixtures/sage/vdw-expected.json: the OpenFF toolkit's own van der Waals labels from
the Sage 2.3.0 force field for 30 molecules, atom by atom. Runs once in a throwaway container
(see README.md); the toolkit is never installed in the workbench or its engine image."""

import json
import sys

from openff.toolkit import ForceField, Molecule

MOLECULES = {
    "carmofur": "CCCCCCNC(=O)N1C=C(F)C(=O)NC1=O",
    "atp": "Nc1ncnc2c1ncn2[C@@H]1O[C@H](COP(=O)([O-])OP(=O)([O-])OP(=O)([O-])[O-])[C@@H](O)"
           "[C@H]1O",
    "nad": "NC(=O)c1ccc[n+](c1)[C@@H]1O[C@H](COP(=O)([O-])OP(=O)([O-])OC[C@H]2O[C@@H]"
           "(n3cnc4c(N)ncnc34)[C@H](O)[C@@H]2O)[C@@H](O)[C@H]1O",
    "fad-fragment": "Cc1cc2nc3c(=O)[nH]c(=O)nc-3n(C[C@H](O)[C@H](O)[C@H](O)CO)c2cc1C",
    "acetate": "CC(=O)[O-]", "methylammonium": "C[NH3+]", "imidazole": "c1c[nH]cn1",
    "phenol": "Oc1ccccc1", "benzamidine": "NC(=[NH2+])c1ccccc1",
    "uracil": "O=c1cc[nH]c(=O)[nH]1",
}
SIDE_CHAINS = {
    "gly": "[H]", "ala": "C", "val": "C(C)C", "leu": "CC(C)C", "ile": "[C@@H](C)CC",
    "pro": None, "phe": "Cc1ccccc1", "tyr": "Cc1ccc(O)cc1", "trp": "Cc1c[nH]c2ccccc12",
    "ser": "CO", "thr": "[C@H](C)O", "cys": "CS", "met": "CCSC", "asn": "CC(N)=O",
    "gln": "CCC(N)=O", "asp": "CC(=O)[O-]", "glu": "CCC(=O)[O-]", "lys": "CCCC[NH3+]",
    "arg": "CCCNC(N)=[NH2+]", "his": "Cc1c[nH]cn1",
}
for name, side in SIDE_CHAINS.items():
    if name == "pro":
        MOLECULES["ace-pro-nme"] = "CC(=O)N1CCC[C@H]1C(=O)NC"
    elif name == "gly":
        MOLECULES["ace-gly-nme"] = "CC(=O)NCC(=O)NC"
    else:
        MOLECULES[f"ace-{name}-nme"] = f"CC(=O)N[C@@H]({side})C(=O)NC"

forcefield = ForceField("openff-2.3.0.offxml")
out = {}
for name, smiles in MOLECULES.items():
    molecule = Molecule.from_smiles(smiles, allow_undefined_stereo=True)
    labels = forcefield.label_molecules(molecule.to_topology())[0]["vdW"]
    atoms = []
    for atom in molecule.atoms:
        p = labels[(atom.molecule_atom_index,)]
        atoms.append({"element": atom.symbol, "formal_charge": atom.formal_charge.m,
                      "parameter_id": p.id,
                      "epsilon_kj_per_mol": p.epsilon.m_as("kilojoule_per_mole"),
                      "rmin_half_angstrom": p.rmin_half.m_as("angstrom")})
    bonds = [[b.atom1_index, b.atom2_index, b.bond_order] for b in molecule.bonds]
    out[name] = {"smiles": smiles, "atoms": atoms, "bonds": bonds}
json.dump({"force_field": "openff-2.3.0.offxml", "molecules": out}, sys.stdout, indent=1)
print()
