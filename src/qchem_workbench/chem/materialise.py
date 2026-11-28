from pydantic import ValidationError

from ..core.edit_history import EditHistory
from ..core.errors import InputError
from ..core.inputfile import JobInput, MoleculeSpec
from ..core.molecule import Molecule, content_hash_of, parse_xyz
from ..core.spacing import check_atom_spacing


def edit_history_problem(history: EditHistory, molecule: Molecule) -> str | None:
    """Why a structure's history in the 3D editor does not belong to this molecule, or None when
    it does. The log's "# start" line must name the content hash of its starting structure with
    its start charge, and its "# end" line the content hash of this molecule's atoms and
    coordinates with its end charge: the same function that gives the job's molecule_hash. The
    end charge can differ from the molecule's own when the researcher changed it after editing.
    The commands between the two lines are not run here; qcw edit run repeats them
    (docs/decisions.md, "A structure's command log in the job record")."""
    from ..editor.log import parse_log

    parsed = parse_log(history.log)
    if parsed.start_hash is None or parsed.end_hash is None:
        return ("the edit log has no \"# start\" or no \"# end\" line, so it cannot be checked "
                "against the structure; use the log the 3D editor exported")
    if history.start is not None:
        record = history.start
        if record.charge != history.start_charge:
            return (f"edit_start has charge {record.charge}, but edit_start_charge is "
                    f"{history.start_charge}; give the same charge in both")
        if len(record.elements) != len(record.coordinates_angstrom):
            return (f"edit_start has {len(record.elements)} elements but "
                    f"{len(record.coordinates_angstrom)} coordinate rows")
        elements, coordinates = record.elements, record.coordinates_angstrom
        multiplicity = record.multiplicity
    else:
        try:
            elements, coordinates = parse_xyz(history.start_xyz or "")
        except ValueError as exc:
            return f"edit_start is not XYZ text the workbench can read: {exc}"
        multiplicity = molecule.multiplicity
    start = content_hash_of(elements, coordinates, history.start_charge, multiplicity)
    if start != parsed.start_hash:
        return (f"the edit log starts from {parsed.start_hash}, but edit_start with charge "
                f"{history.start_charge} is {start}; the log was made on another structure")
    end = content_hash_of(molecule.elements, molecule.coordinates_angstrom, history.end_charge,
                          molecule.multiplicity)
    if end != parsed.end_hash:
        return (f"the edit log ends on {parsed.end_hash}, but this molecule's atoms and "
                f"coordinates with charge {history.end_charge} are {end}; the log describes "
                "another structure. Use the structure as the 3D editor exported it, or leave "
                "out the edit_ fields")
    return None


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
            history = spec.edit_history()
            problem = None if history is None else edit_history_problem(history, molecule)
            if problem is not None:
                raise InputError(prefix + problem)
            molecules.append(molecule)
        except InputError:
            raise
        except ValidationError as exc:
            raise InputError(prefix + exc.errors()[0]["msg"]) from exc
        except ValueError as exc:
            raise InputError(prefix + str(exc)) from exc
    return molecules
