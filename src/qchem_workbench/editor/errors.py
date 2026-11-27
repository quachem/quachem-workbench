class EditorError(ValueError):
    """A command, selection or edit that cannot be carried out; the message says why."""


class SelectionError(EditorError):
    pass


class GeometryError(EditorError):
    pass


class EditError(EditorError):
    pass


class CommandError(EditorError):
    pass


class FileError(EditorError):
    pass


class ReplayError(EditorError):
    def __init__(self, message: str, ran: int = 0):
        super().__init__(message)
        self.ran = ran  # how many of the log's lines ran before the one that stopped the replay
