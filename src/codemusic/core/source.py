"""Input limits and UTF-8 validation shared by the API, CLI and core."""

from dataclasses import dataclass

from . import CodemusicError

MAX_BYTES = 100_000
MAX_LINES = 2_000
UNICODE_WHITE_SPACE = (
    "\t\n\v\f\r \u0085\u00a0\u1680\u2000\u2001\u2002\u2003\u2004"
    "\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"
)


class SourceTooLarge(CodemusicError):
    def __init__(self, too_many_bytes: bool, too_many_lines: bool) -> None:
        if too_many_bytes and too_many_lines:
            self.code = "input_too_many_bytes_and_lines"
            message = "Use no more than 100,000 UTF-8 bytes and 2,000 lines."
        elif too_many_bytes:
            self.code = "input_too_many_bytes"
            message = "Use no more than 100,000 UTF-8 bytes."
        else:
            self.code = "input_too_many_lines"
            message = "Use no more than 2,000 lines."
        super().__init__(message)


class InvalidUtf8(CodemusicError):
    code = "invalid_utf8"


class EmptyInput(CodemusicError):
    code = "empty_input"


@dataclass(frozen=True)
class SourceInput:
    utf8: bytes
    text: str


class SourceBuffer:
    """Count streaming input and retain at most MAX_BYTES of source text."""

    def __init__(self) -> None:
        self._data = bytearray()
        self._byte_count = 0
        self._line_feeds = 0
        self._too_many_bytes = False
        self._too_many_lines = False

    def append(self, chunk: bytes) -> bool:
        """Return false once both limits are known to be exceeded."""
        if chunk:
            self._byte_count += len(chunk)
            self._line_feeds += chunk.count(b"\n")
            line_count = self._line_feeds + (not chunk.endswith(b"\n"))
            self._too_many_bytes = self._byte_count > MAX_BYTES
            self._too_many_lines = line_count > MAX_LINES
            if self._too_many_bytes or self._too_many_lines:
                self._data.clear()
            else:
                self._data.extend(chunk)
        return not (self._too_many_bytes and self._too_many_lines)

    def finish(self) -> SourceInput:
        if self._too_many_bytes or self._too_many_lines:
            raise SourceTooLarge(self._too_many_bytes, self._too_many_lines)
        return _decode_source(bytes(self._data))


def _decode_source(utf8: bytes) -> SourceInput:
    try:
        text = utf8.decode("utf-8")
    except UnicodeDecodeError:
        raise InvalidUtf8("Send text encoded as UTF-8.") from None
    if not text.strip(UNICODE_WHITE_SPACE):
        raise EmptyInput("Enter some code or text to generate a track.")
    return SourceInput(utf8, text)


def validate_source(utf8: bytes) -> SourceInput:
    source = SourceBuffer()
    source.append(utf8)
    return source.finish()
