class CalculationFailed(Exception):
    """A calculation ended without a usable result; the runner records it as a failed result."""

    def __init__(self, reason: str, message: str, suggestions=(), last_energy_hartree=None,
                 partial_molecule=None, partial_excited_states=None):
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.suggestions = list(suggestions)
        self.last_energy_hartree = last_energy_hartree
        self.partial_molecule = partial_molecule
        # The converged excited states of a UV-Vis step that failed (core/result.ExcitedStates).
        self.partial_excited_states = partial_excited_states


class DeviceUnavailable(Exception):
    """The requested device cannot run this calculation. ``suggestions`` are the next steps
    that would let it run, which the failed result carries."""

    def __init__(self, message: str, suggestions=()):
        super().__init__(message)
        self.suggestions = tuple(suggestions)


class GpuUnavailable(Exception):
    """CUDA refused the GPU while the runner was setting it up for the job, before any
    calculation ran (runner/device.py, start_gpu). The probe had found the GPU usable, so the
    cause is a transient state of the GPU or the host, such as cudaErrorDevicesUnavailable when
    the host is short of memory."""
