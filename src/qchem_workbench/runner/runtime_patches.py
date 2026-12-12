"""Fixes the runner applies to its dependencies when a job starts, in the engine image and in a
cluster's own environment alike (docs/decisions.md, "The engine image patches PySCF's
per-root Krylov fallback").

The PySCF Krylov fix (container/engine/patches/pyscf-krylov-per-rhs-lindep-2.15.1.patch) changes
one function, pyscf.lib.linalg_helper._per_rhs_refine. The runner reads that function's source
from the installed module, and only when it is exactly PySCF 2.15.1's (by SHA-256) does it apply
the patch's two hunks, check the patched text against its SHA-256 and define the patched function
in the module in its place. PySCF before 2.15 has no such function and no such fallback, so
nothing is needed there; a function whose source is neither the original nor the patched one is
left alone, and the runner prints a note. The applied patch is recorded in the result's
engine_patches like an image's build-time patch.
"""

import ast
import hashlib
from pathlib import Path

from ..core.patches import PYSCF_KRYLOV_PER_RHS_LINDEP
from ..core.result import EnginePatch

FUNCTION = "_per_rhs_refine"
# SHA-256 of _per_rhs_refine's source lines in pyscf/lib/linalg_helper.py of PySCF 2.15.1 (tag
# v2.15.1), before and after the patch.
ORIGINAL_SHA256 = "c891098403510aa4d8413e0cb90299a52c897377aab1dae0489bdae2a7f9adc0"
PATCHED_SHA256 = "9d200ba8732687009617a50c34fa48d6c7e4958f398b68703520a278634e19ed"
# The patch file's SHA-256 and the PySCF commit it applies to, as the image's record states.
PATCH_SHA256 = "73887be2c474aaeda9ec579f37381987f97277de3d414ad25bb9fa6b42365d5d"
PYSCF_COMMIT = "643c127ea6f86811de060a7845184bf51235e5be"
# The patch's two hunks inside the function, as (text, replacement).
HUNKS = (
    ("    hs = Xs.conj() @ (Xs + AXs).T            # shared [:nd,:nd] block of h_k\n",
     "    hs = Xs.conj() @ (Xs + AXs).T            # shared [:nd,:nd] block of h_k\n"
     "    ss = Xs.conj() @ Xs.T                    # shared [:nd,:nd] block of s_k\n"),
    ("            ck = numpy.linalg.solve(h_k, g_k)\n",
     "            # A root that stalls can add a direction that repeats one already\n"
     "            # in [Xs; Xe], and h_k is then singular.  Solve in the eigenvectors\n"
     "            # of the overlap of [Xs; Xe] above lindep, as the main solve does.\n"
     "            s_k = numpy.empty((nd_k, nd_k), dtype=dtype)\n"
     "            s_k[:nd,:nd] = ss\n"
     "            s_k[:nd,nd:] = Xs.conj() @ Xe.T\n"
     "            s_k[nd:,:nd] = s_k[:nd,nd:].conj().T\n"
     "            s_k[nd:,nd:] = Xe.conj() @ Xe.T\n"
     "            e_k, u_k = numpy.linalg.eigh(s_k)\n"
     "            t_k = u_k[:,e_k > lindep] / numpy.sqrt(e_k[e_k > lindep])\n"
     "            ck = t_k @ numpy.linalg.solve(t_k.conj().T @ h_k @ t_k,\n"
     "                                          t_k.conj().T @ g_k)\n"),
)

KRYLOV_PATCH = EnginePatch(name=PYSCF_KRYLOV_PER_RHS_LINDEP, sha256=PATCH_SHA256,
                           source_commit=PYSCF_COMMIT, libxc_commit=None)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def function_source(module_source: str, name: str = FUNCTION) -> tuple[str, int] | None:
    """The source lines of a top-level function and its first line number, or None when the
    module defines no such function."""
    tree = ast.parse(module_source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            lines = module_source.splitlines(keepends=True)
            return "".join(lines[node.lineno - 1:node.end_lineno]), node.lineno
    return None


def patched_source(original: str) -> str:
    """The function's source with the patch's hunks applied; ValueError when it is not PySCF
    2.15.1's function or the result is not the patched function."""
    if _sha256(original) != ORIGINAL_SHA256:
        raise ValueError(f"{FUNCTION} is not PySCF 2.15.1's")
    text = original
    for old, new in HUNKS:
        if text.count(old) != 1:
            raise ValueError(f"a hunk of the Krylov patch does not apply to {FUNCTION}")
        text = text.replace(old, new)
    if _sha256(text) != PATCHED_SHA256:
        raise ValueError(f"the patched {FUNCTION} differs from the pinned result")
    return text


def krylov_state(module_source: str) -> str:
    """"absent" (PySCF before 2.15), "original" (2.15.1, unpatched), "patched" (already patched,
    as in an engine image built before the patch moved to run time) or "unknown"."""
    found = function_source(module_source)
    if found is None:
        return "absent"
    digest = _sha256(found[0])
    return {ORIGINAL_SHA256: "original", PATCHED_SHA256: "patched"}.get(digest, "unknown")


def apply_krylov_patch(module=None) -> EnginePatch | None:
    """Apply the Krylov fix to the loaded linalg_helper module when it holds PySCF 2.15.1's
    function. Returns the patch record when this call applied it, and None otherwise."""
    if module is None:
        from pyscf.lib import linalg_helper as module
    source = Path(module.__file__).read_text(encoding="utf-8")
    state = krylov_state(source)
    if state == "unknown":
        print(f"[qcw] note: PySCF's {FUNCTION} is not the version the Krylov patch was made "
              "for, so the runner leaves it as it is")
    if state != "original":
        return None
    original, line = function_source(source)
    text = patched_source(original)
    # Compiled at its own line in the module's file, so tracebacks name the right lines.
    code = compile("\n" * (line - 1) + text, module.__file__, "exec")
    exec(code, module.__dict__)  # noqa: S102 - the pinned, checked function text
    return KRYLOV_PATCH


def apply_runtime_patches() -> tuple[EnginePatch, ...]:
    """Apply every runtime patch that fits the installed libraries, and return their records.
    The installed files are read first, so nothing is imported when no patch applies."""
    if not pending_patches():
        return ()
    applied = apply_krylov_patch()
    return (applied,) if applied is not None else ()


def installed_linalg_helper() -> Path | None:
    """pyscf/lib/linalg_helper.py of the installed PySCF, found without importing PySCF."""
    from importlib.metadata import PackageNotFoundError, distribution

    try:
        path = Path(distribution("pyscf").locate_file("pyscf/lib/linalg_helper.py"))
    except PackageNotFoundError:
        return None
    return path if path.is_file() else None


def pending_patches() -> tuple[EnginePatch, ...]:
    """The runtime patches that fit the installed libraries, read from their files without
    importing them: the patches a script's bootstrap (runner/scriptboot.py) applies."""
    path = installed_linalg_helper()
    if path is None or krylov_state(path.read_text(encoding="utf-8")) != "original":
        return ()
    return (KRYLOV_PATCH,)
