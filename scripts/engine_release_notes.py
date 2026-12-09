"""Write the "Engine images" section of the release notes from engine-images.json.

Usage: engine_release_notes.py RECORD [--notes FILE]

Without --notes the script prints the section. With --notes it rewrites FILE: it removes an
earlier "## Engine images" section (up to the next "## " heading) and adds the new section at the
end, so a second run of the release workflow leaves one section. The script uses only the
standard library.
"""

import json
import sys
from pathlib import Path

HEADING = "## Engine images"
VARIANTS = ("cpu", "gpu", "cpu-full", "gpu-full")
ARCHITECTURES = ("amd64", "arm64")


def release_notes(record: dict) -> str:
    repository, version = record["repository"], record["engine_version"]
    images = sorted(record["images"], key=lambda e: (VARIANTS.index(e["variant"]),
                                                     ARCHITECTURES.index(e["arch"])))
    gh200 = any(e["variant"] == "gpu" and e["arch"] == "arm64" for e in images)
    lines = [HEADING, "",
             f"Engine version {version}. Each reference is a multi-architecture tag; the digest "
             "names the image of one architecture, which `qcw` pulls and checks against "
             "`engine-images.json`.", "",
             "| Variant | Architecture | Reference | Digest |", "|---|---|---|---|"]
    for entry in images:
        lines.append(f"| `{entry['variant']}` | {entry['arch']} | `{repository}:{entry['tag']}` "
                     f"| `{entry['manifest_digest']}` |")
    if not gh200:
        lines.append("| `gpu` | arm64 (GH200) | not published yet | |")
    lines += [
        "",
        "- Windows or Linux PC: `qcw engine build` downloads the amd64 image, `gpu` when Docker "
        "can use an NVIDIA GPU and `cpu` otherwise.",
        "- Apple silicon Mac: `qcw engine build` downloads the arm64 `cpu` image through Docker "
        "Desktop, and jobs run on the CPU.",
        "- Slurm cluster with Apptainer: `qcw targets image build <target>` has the cluster pull "
        "the image itself, or uploads it when the cluster cannot reach ghcr.io.",
        "- Slurm cluster with Pyxis and enroot: the same command starts a Slurm job that "
        "downloads the image and packs it into a `.sqsh` file.",
        "- GH200 nodes: " + (
            "the workbench chooses the arm64 `gpu` image for an arm64 target with NVIDIA GPUs."
            if gh200 else "not published yet; jobs on these nodes run on the CPU with the arm64 "
            "`cpu` image."),
        "",
        "The `full` images add the QM/MM and Materials layers to `cpu` or `gpu`. The workbench "
        "downloads them when a job needs those layers, and Docker downloads only the layers a "
        "computer does not have yet.",
        "",
        "The source of the images' GPL, LGPL and MPL components and of their Ubuntu packages is "
        f"attached to this release as `engine-sources-{version}.tar.gz`. Its `README.md` lists "
        "each component, its licence and the images that hold it.",
    ]
    return "\n".join(lines) + "\n"


def replace_section(notes: str, section: str) -> str:
    """NOTES without an earlier engine images section, followed by SECTION."""
    kept, skipping = [], False
    for line in notes.splitlines():
        if line.strip() == HEADING:
            skipping = True
            continue
        if skipping and line.startswith("## "):
            skipping = False
        if not skipping:
            kept.append(line)
    body = "\n".join(kept).rstrip()
    return (body + "\n\n" if body else "") + section


def main(argv: list[str]) -> int:
    if not argv or (len(argv) != 1 and (len(argv) != 3 or argv[1] != "--notes")):
        print(__doc__, file=sys.stderr)
        return 2
    record = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    section = release_notes(record)
    if len(argv) == 1:
        sys.stdout.write(section)
        return 0
    notes = Path(argv[2])
    notes.write_text(replace_section(notes.read_text(encoding="utf-8"), section),
                     encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
