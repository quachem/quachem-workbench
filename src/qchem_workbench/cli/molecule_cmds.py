"""qcw molecule ...: build the 3D structure a job runs from a SMILES string or a structure file."""

from pathlib import Path
from typing import Annotated

import typer

from . import common
from .common import EXIT_HELP, JsonOption, api, emit
from .documents import document

molecule_app = typer.Typer(no_args_is_help=True, help="Prepare molecules. " + EXIT_HELP)
_FORMATS = {".xyz": "xyz", ".mol": "mol", ".sdf": "sdf", ".pdb": "pdb"}
MAX_FILE_BYTES = 1_000_000


@molecule_app.command("prepare", help="Build a 3D structure with RDKit from a SMILES string "
                      "(--smiles) or a MOL, SDF, PDB or XYZ file (--file), on this computer. A "
                      "structure may have at most 300 atoms with its hydrogens. --out writes it "
                      "as an XYZ file that a job input's xyz_file entry can name. Example: qcw "
                      "molecule prepare --smiles CC=O --out acetaldehyde.xyz. Separate molecules "
                      "without a shared 3D frame (a SMILES string with a dot, a flat sketch, an "
                      "SDF file of several records) are written one per file: --out x.xyz gives "
                      "x-1.xyz, x-2.xyz and so on")
def prepare(
    smiles: Annotated[str | None, typer.Option(help="A SMILES string")] = None,
    file: Annotated[Path | None, typer.Option(help="A .xyz, .mol, .sdf or .pdb file")] = None,
    name: Annotated[str | None, typer.Option(help="The molecule's name")] = None,
    charge: Annotated[int | None, typer.Option(help="The expected charge; refused when it "
                                                    "contradicts the structure")] = None,
    out: Annotated[Path | None, typer.Option(help="Write the structure to this XYZ file")] = None,
    force: Annotated[bool, typer.Option("--force", help="Replace --out if it exists")] = False,
    as_json: JsonOption = False,
) -> None:
    if (smiles is None) == (file is None):
        common.fail("give exactly one of --smiles and --file", common.EXIT_INPUT, as_json)
    if file is not None:
        fmt = _FORMATS.get(file.suffix.lower())
        if fmt is None:
            common.fail(f"{file.name}: the format is taken from the extension, which must be "
                        "one of .xyz, .mol, .sdf or .pdb", common.EXIT_INPUT, as_json)
        try:
            if file.stat().st_size > MAX_FILE_BYTES:
                common.fail(f"{file} is larger than {MAX_FILE_BYTES} bytes, more than a "
                            "structure file needs", common.EXIT_INPUT, as_json)
            text = file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            common.fail(f"could not read {file}: {getattr(exc, 'strerror', None) or exc}",
                        common.EXIT_INPUT, as_json)
    else:
        fmt, text = "smiles", smiles
    client = common.service(None, as_json)
    body = {"format": fmt, "text": text, "name": name, "charge": charge}
    prepared = api(as_json, lambda: client.post("/molecules/prepare", body))
    # Separate molecules with no shared 3D frame (a SMILES string with a dot, a flat sketch, an
    # SDF file of several records) have no whole structure to write, so --out names a family of
    # files: x.xyz becomes x-1.xyz, x-2.xyz and so on, one per molecule, largest first.
    split = bool(prepared["fragments"]) and not prepared["together_geometry"]
    files: list[str] = []
    if out is not None:
        targets = ([(out.with_name(f"{out.stem}-{i}{out.suffix}"), f["xyz"])
                    for i, f in enumerate(prepared["fragments"], start=1)]
                   if split else [(out, prepared["xyz"])])
        for path, _ in targets:
            if path.exists() and not force:
                common.fail(f"{path} exists; give --force to replace it", common.EXIT_INPUT,
                            as_json)
        for path, xyz in targets:
            try:
                path.write_text(xyz, encoding="utf-8", newline="\n")
            except OSError as exc:
                common.fail(f"could not write {path}: {exc.strerror or exc}", common.EXIT_INPUT,
                            as_json)
        files = [str(path) for path, _ in targets]

    def text_out() -> None:
        atoms = (sum(len(f["molecule"]["elements"]) for f in prepared["fragments"]) if split
                 else len(prepared["molecule"]["elements"]))
        typer.echo(f"{prepared['formula']}, {atoms} atoms")
        if prepared["fragments"]:
            names = ", ".join(f["formula"] for f in prepared["fragments"])
            typer.echo(f"{len(prepared['fragments'])} separate molecules: {names}; give each its "
                       "own [[molecule]] entry to run them as separate jobs")
        for warning in prepared["warnings"]:
            typer.echo(f"note: {warning}")
        if split and out is not None:
            for path, f in zip(files, prepared["fragments"], strict=True):
                typer.echo(f"wrote {path} ({f['formula']})")
        elif split:
            typer.echo("these molecules have no shared 3D frame, so there is no single structure "
                       "to print; give --out to write one XYZ file per molecule")
        else:
            typer.echo(f"wrote {out}" if out is not None else prepared["xyz"],
                       nl=out is not None)

    emit(document("qcw.molecule.v1", out=str(out) if out and not split else None,
                  files=files, **prepared), as_json,
         text_out)


@molecule_app.command("lookup", help="Look a molecule name up in PubChem and print its SMILES. "
                      "The name is sent to PubChem (NCBI) over HTTPS; nothing else is. It "
                      "answers exit code 2 while lookup is turned off (qcw settings set "
                      "--name-lookup off). Example: qcw molecule lookup acetaldehyde --json")
def lookup(name: Annotated[str, typer.Argument(help="The molecule name")],
           as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    found = api(as_json, lambda: client.get("/lookup/name", q=name))

    def text() -> None:
        typer.echo(f"{found['title']}  {found['formula']}  {found['smiles']}")
        typer.echo(f"{found['attribution']}: {found['url']}")

    emit(document("qcw.lookup.v1", **found), as_json, text)


def register(app: typer.Typer) -> None:
    app.add_typer(molecule_app, name="molecule")
