"""qcw molecule ...: build the 3D structure a job runs from a SMILES string or a structure file."""

from pathlib import Path
from typing import Annotated

import typer

from . import common
from .common import EXIT_HELP, JsonOption, api, emit
from .documents import document

molecule_app = typer.Typer(no_args_is_help=True, help="Prepare molecules. " + EXIT_HELP)
basis_app = typer.Typer(no_args_is_help=True, help="Look up basis sets. " + EXIT_HELP)
_FORMATS = {".xyz": "xyz", ".mol": "mol", ".sdf": "sdf", ".pdb": "pdb"}
MAX_FILE_BYTES = 1_000_000


_DRAW_FORMATS = {".mol": "mol", ".xyz": "xyz"}


def _read_structure(file: Path, formats: dict[str, str], as_json: bool) -> tuple[str, str]:
    """The format (from the extension) and text of a structure file, or a plain refusal."""
    fmt = formats.get(file.suffix.lower())
    if fmt is None:
        common.fail(f"{file.name}: the format is taken from the extension, which must be one of "
                    f"{', '.join(formats)}", common.EXIT_INPUT, as_json)
    try:
        if file.stat().st_size > MAX_FILE_BYTES:
            common.fail(f"{file} is larger than {MAX_FILE_BYTES} bytes, more than a "
                        "structure file needs", common.EXIT_INPUT, as_json)
        return fmt, file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        common.fail(f"could not read {file}: {getattr(exc, 'strerror', None) or exc}",
                    common.EXIT_INPUT, as_json)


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
        fmt, text = _read_structure(file, _FORMATS, as_json)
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


@molecule_app.command("lookup", help="Look a molecule name up in PubChem and print the SMILES "
                      "of each matching compound (at most 5, in PubChem's order). "
                      "The name is sent to PubChem (NCBI) over HTTPS; nothing else is. It "
                      "answers exit code 2 while lookup is turned off (qcw settings set "
                      "--name-lookup off). Example: qcw molecule lookup acetaldehyde --json")
def lookup(name: Annotated[str, typer.Argument(help="The molecule name")],
           as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    found = api(as_json, lambda: client.get("/lookup/name", q=name))

    def text() -> None:
        for match in found["matches"]:
            typer.echo(f"{match['title']}  {match['formula']}  {match['smiles']}  "
                       f"CID {match['cid']}  {match['url']}")
        typer.echo("Structures from PubChem (National Library of Medicine)")

    emit(document("qcw.lookup.v1", **found), as_json, text)


@molecule_app.command("check", help="Check a SMILES string without preparing it: print its "
                      "formula and atom count, or say in plain words what is wrong with it and "
                      "what to type instead. A string with a dot is several molecules and is "
                      "accepted. Exit code 0 when RDKit reads the string and 2 when it does not. "
                      "Example: qcw molecule check CCO --json")
def check(text: Annotated[str, typer.Argument(help="The SMILES string")],
          as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    found = api(as_json, lambda: client.post("/molecules/check", {"text": text}))

    def text_out() -> None:
        if found["ok"]:
            line = f"{found['formula']}, {found['atoms']} atoms"
            if found["fragments"] > 1:
                line += f", {found['fragments']} separate molecules"
            typer.echo(line)
            return
        for problem in found["problems"]:
            typer.echo(problem["message"])
            if problem["fix"]:
                typer.echo(f"  {problem['fix']}")

    emit(document("qcw.check.v1", text=text, **found), as_json, text_out)
    if not found["ok"]:
        raise typer.Exit(common.EXIT_INPUT)


@molecule_app.command("draw", help="Draw a structure in 2D with RDKit and write it to --out as an "
                      "SVG image, or with --molblock as a MOL block with 2D coordinates. The "
                      "structure comes from a SMILES string (--smiles) or a MOL or XYZ file "
                      "(--file); at most 300 atoms. Example: qcw molecule draw --smiles CC=O "
                      "--out acetaldehyde.svg")
def draw(
    smiles: Annotated[str | None, typer.Option(help="A SMILES string")] = None,
    file: Annotated[Path | None, typer.Option(help="A .mol or .xyz file")] = None,
    out: Annotated[Path | None, typer.Option(help="Write the drawing to this file")] = None,
    molblock: Annotated[bool, typer.Option("--molblock", help="Write a MOL block instead of "
                                                              "an SVG image")] = False,
    dark: Annotated[bool, typer.Option("--dark", help="Draw in light ink for a dark "
                                                      "background")] = False,
    force: Annotated[bool, typer.Option("--force", help="Replace --out if it exists")] = False,
    as_json: JsonOption = False,
) -> None:
    if (smiles is None) == (file is None):
        common.fail("give exactly one of --smiles and --file", common.EXIT_INPUT, as_json)
    if out is None:
        common.fail("give --out, the file to write the drawing to", common.EXIT_INPUT, as_json)
    if out.exists() and not force:
        common.fail(f"{out} exists; give --force to replace it", common.EXIT_INPUT, as_json)
    if file is not None:
        fmt, source = _read_structure(file, _DRAW_FORMATS, as_json)
    else:
        fmt, source = "smiles", smiles
    client = common.service(None, as_json)
    body = {"format": fmt, "text": source, "theme": "dark" if dark else "light"}
    if molblock:
        content = api(as_json, lambda: client.request(
            "POST", "/molecules/depict", json=body, params={"molblock": "true"}))["molblock"]
    else:
        content = api(as_json, lambda: client.request(
            "POST", "/molecules/depict", json=body, raw=True)).text
    try:
        out.write_text(content, encoding="utf-8", newline="\n")
    except OSError as exc:
        common.fail(f"could not write {out}: {exc.strerror or exc}", common.EXIT_INPUT, as_json)
    emit(document("qcw.draw.v1", out=str(out), kind="molblock" if molblock else "svg"), as_json,
         lambda: typer.echo(f"wrote {out}"))


@basis_app.command("list", help="List the curated basis sets and, with --query, every basis set "
                   "whose name contains the text, ignoring case, hyphens and spaces. Example: "
                   "qcw basis list --query 'def2 tzvpp' --json")
def basis_list(
    query: Annotated[str, typer.Option("--query", help="Text to look for in the names")] = "",
    limit: Annotated[int, typer.Option("--limit", min=1, max=100,
                                       help="Most matches to list")] = 20,
    as_json: JsonOption = False,
) -> None:
    client = common.service(None, as_json)
    found = api(as_json, lambda: client.get("/basis-sets", q=query, limit=limit))

    def text() -> None:
        typer.echo("Curated: " + ", ".join(b["display"] for b in found["curated"]))
        if query:
            typer.echo("Matches: " + (", ".join(b["display"] for b in found["matches"])
                                     or "none"))

    emit(document("qcw.basis-sets.v1", query=query, **found), as_json, text)


@basis_app.command("check", help="Check a basis set name against the elements of the molecules "
                   "it is for, as a job would on submission. Exit code 0 when the basis set "
                   "covers every element and 2 when it does not. Example: qcw basis check "
                   "6-31g --elements C,H,I")
def basis_check(
    name: Annotated[str, typer.Argument(help="The basis set name")],
    elements: Annotated[str, typer.Option("--elements", help="Element symbols, separated by "
                                                             "commas")] = "",
    as_json: JsonOption = False,
) -> None:
    client = common.service(None, as_json)
    wanted = [e.strip() for e in elements.split(",") if e.strip()]
    found = api(as_json, lambda: client.post("/basis-sets/check",
                                             {"name": name, "elements": wanted}))

    def text() -> None:
        typer.echo(found["message"])
        if found["suggestions"]:
            typer.echo("Close matches: " + ", ".join(found["suggestions"]))

    emit(document("qcw.basis-check.v1", name=name, elements=wanted, **found), as_json, text)
    if not found["ok"]:
        raise typer.Exit(common.EXIT_INPUT)


def register(app: typer.Typer) -> None:
    app.add_typer(molecule_app, name="molecule")
    app.add_typer(basis_app, name="basis")
