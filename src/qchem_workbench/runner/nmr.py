"""The NMR step: its own SCF at the final structure, then GIAO shielding tensors for every atom,
with pyscf-properties on the CPU or GPU4PySCF on the GPU (docs/decisions.md, "NMR step: engine
settings")."""

import numpy as np

from ..core.methods import NMR_METHODS, NmrMethod
from ..core.molecule import Molecule
from ..core.nmr import anisotropy, isotropic, span
from ..core.result import AtomShielding, NmrShieldings
from ..core.setting import ResolvedSetting
from .engine import run_scf, to_numpy
from .property_scf import build_property_scf

# The coupled-perturbed settings the CPU engine object holds (pyscf-properties at commit
# 4eee5a43, pyscf/prop/nmr/rhf.py, class NMR).
_CPU_CPHF_SETTINGS = ("conv_tol", "max_cycle_cphf", "cphf")
# GPU4PySCF 1.9.2 fixes its coupled-perturbed settings in the code and offers no attribute for
# them (gpu4pyscf/properties/shielding.py, eval_shielding: cphf.solve(..., max_cycle=20,
# tol=1e-10)), so the block records these values.
_GPU_CPHF_SETTINGS = {"conv_tol": 1e-10, "max_cycle_cphf": 20, "cphf": True}


def run_shielding(mf, method: NmrMethod, device: str) -> tuple[np.ndarray, bool | None, dict]:
    """(tensors (natm, 3, 3) in ppm, cphf_converged, cphf_settings). CPU: pyscf.prop.nmr.RHF or
    RKS(mf).kernel(); GPU: gpu4pyscf.properties.shielding.eval_shielding(mf), whose diamagnetic
    and paramagnetic parts add to the tensor. Neither engine reports whether its
    coupled-perturbed equations converged, so cphf_converged is None (docs/evidence/
    2026-11-28-nmr-probe)."""
    if device == "cpu":
        from pyscf.prop import nmr

        obj = nmr.RHF(mf) if method.kind == "hf" else nmr.RKS(mf)
        settings = {
            k: getattr(obj, k)
            for k in _CPU_CPHF_SETTINGS
            if isinstance(getattr(obj, k, None), (bool, int, float))
        }
        tensors = np.asarray(obj.kernel())
    else:
        from gpu4pyscf.properties import shielding

        d, p = shielding.eval_shielding(mf)
        tensors = to_numpy(d) + to_numpy(p)
        settings = dict(_GPU_CPHF_SETTINGS)
    return tensors, None, settings


def nmr_shieldings(
    molecule: Molecule,
    step: dict[str, ResolvedSetting],
    device: str,
    choice_reason: str,
    gpu,
    gpu_mode,
    progress,
) -> NmrShieldings:
    """Runs the step's SCF and the shielding calculation at `molecule` and records a tensor for
    every atom."""
    if progress is not None:
        progress.stage("nmr")
    method = NMR_METHODS[step["method"].value]
    mf = build_property_scf(
        molecule,
        kind=method.kind,
        pyscf_xc=method.pyscf_xc,
        basis=step["basis"].value,
        step=step,
        device=device,
    )
    energy = run_scf(mf)
    tensors, converged, settings = run_shielding(mf, method, device)
    if tensors.shape != (len(molecule.elements), 3, 3):
        raise RuntimeError(
            f"the shielding calculation returned tensors of shape "
            f"{tensors.shape} for {len(molecule.elements)} atoms"
        )
    atoms = tuple(
        AtomShielding(
            atom=i,
            element=element,
            isotropic_ppm=isotropic(t),
            tensor_ppm=tuple(tuple(float(x) for x in row) for row in t),
            anisotropy_ppm=anisotropy(t),
            span_ppm=span(t),
        )
        for i, (element, t) in enumerate(zip(molecule.elements, tensors, strict=True))
    )
    return NmrShieldings(
        method=method.name,
        basis=step["basis"].value,
        gauge=step["gauge"].value,
        atoms=atoms,
        ground_state_energy_hartree=energy,
        cphf_converged=converged,
        cphf_settings=settings,
        molecule_hash=molecule.content_hash,
        device=device,
        device_reason=choice_reason,
        gpu=gpu,
        gpu_mode=gpu_mode,
    )
