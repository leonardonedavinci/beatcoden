"""The core: everything that turns code into a track.

This package must stay importable without the web stack. It never imports
``fastapi``, ``codemusic.api`` or ``codemusic.cli`` (see docs/adr/0002).
"""


class CodemusicError(Exception):
    """Base class for every error the core raises on purpose.

    ``code`` is a stable machine-readable identifier; the message is for people.
    Adapters decide how to present it (HTTP status, exit code).
    """

    code = "codemusic_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message
