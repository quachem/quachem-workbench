class InputError(ValueError):
    """The job input file or a molecule in it is invalid."""


class SettingError(ValueError):
    """A calculation setting is invalid or contradicts the chosen method."""


class UnknownMethodError(SettingError):
    """The requested method is not offered."""
