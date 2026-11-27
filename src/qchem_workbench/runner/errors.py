class CalculationFailed(Exception):
    """A calculation ended without a usable result; the runner records it as a failed result."""

    def __init__(self, reason: str, message: str, suggestions=(), last_energy_hartree=None,
                 partial_molecule=None):
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.suggestions = list(suggestions)
        self.last_energy_hartree = last_energy_hartree
        self.partial_molecule = partial_molecule


class DeviceUnavailable(Exception):
    """The requested device cannot run this calculation. ``suggestions`` are the next steps
    that would let it run, which the failed result carries."""

    def __init__(self, message: str, suggestions=()):
        super().__init__(message)
        self.suggestions = tuple(suggestions)
