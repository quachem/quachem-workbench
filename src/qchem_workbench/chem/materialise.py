from pydantic import ValidationError

from ..core.errors import InputError
from ..core.inputfile import JobInput, MoleculeSpec
from ..core.molecule import Molecule
from ..core.spacing import check_atom_spacing


def _build(spec: MoleculeSpec, job: JobInput) -> Molecule:
    prefix = f"{job.source_path}: molecule {spec.name!r}: "
    charge = spec.charge if spec.charge is not None else 0
    multiplicity = spec.multiplicity if spec.multiplicity is not None else 1
    if spec.smiles is not None:
        if "." in spec.smiles:
            raise InputError(
                prefix + "a SMILES string with a dot holds several molecules, and the workbench "
                "cannot place them relative to each other; give each its own [[molecule]] "
                "entry, or an XYZ file with 3D coordinates for a complex")
        if spec.multiplicity is not None:
            raise InputError(
                prefix + "multiplicity is taken from the SMILES string; "
                "remove the multiplicity field"
            )
        from .smiles import molecule_from_smiles

        try:
            mol = molecule_from_smiles(spec.smiles, name=spec.name)
        except InputError as exc:
            raise InputError(prefix + str(exc)) from exc
        if spec.charge is not None and spec.charge != mol.charge:
            raise InputError(
                prefix + f"charge {spec.charge} contradicts the SMILES formal charge {mol.charge}"
            )
        return mol
    if spec.xyz_file is not None:
        if spec.xyz_file in job.files:
            text = job.files[spec.xyz_file]
        elif job.base_dir is None:
            raise InputError(prefix + f"the XYZ file {spec.xyz_file} was not sent with the input")
        else:
            path = job.base_dir / spec.xyz_file
            if not path.is_file():
                raise InputError(prefix + f"XYZ file {path} not found")
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise InputError(prefix + f"cannot read XYZ file {path}: {exc}") from exc
    else:
        text = spec.xyz
    return Molecule.from_xyz(text, charge=charge, multiplicity=multiplicity, name=spec.name)


def build_molecules(job: JobInput) -> list[Molecule]:
    molecules = []
    for spec in job.molecules:
        prefix = f"{job.source_path}: molecule {spec.name!r}: "
        try:
            molecule = _build(spec, job)
            check_atom_spacing(molecule)
            molecules.append(molecule)
        except InputError:
            raise
        except ValidationError as exc:
            raise InputError(prefix + exc.errors()[0]["msg"]) from exc
        except ValueError as exc:
            raise InputError(prefix + str(exc)) from exc
    return molecules
