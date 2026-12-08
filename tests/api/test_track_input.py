import asyncio
from importlib.util import find_spec

import pytest

from codemusic.core import CodemusicError

CONTENT_TYPE = "text/plain; charset=UTF-8"


@pytest.fixture
def track_input():
    assert find_spec("codemusic.api.track_input") is not None, "Track input validator is missing"
    from codemusic.api import track_input

    return track_input


@pytest.mark.parametrize(
    ("body", "media_type"),
    [
        (b"\x1c", CONTENT_TYPE),
        (b"a\r\nb\r\n\n ", CONTENT_TYPE),
        ("  🎵\u2028\n".encode(), 'Text/Plain; charset="utf-8"'),
        (b"# comment\nif something", "text/plain"),
        (b"x" * 99_999, CONTENT_TYPE),
        (b"x" * 100_000, CONTENT_TYPE),
        (b"x\n" * 1_999, CONTENT_TYPE),
        (b"x\n" * 1_999 + b"x", CONTENT_TYPE),
        (b"x\n" * 2_000, CONTENT_TYPE),
        ("é".encode() * 48_001 + b"x\n" * 1_999, CONTENT_TYPE),
    ],
    ids=[
        "non-whitespace-control", "preserve-bytes", "quoted-charset", "no-charset",
        "below-byte-limit", "at-byte-limit", "below-line-limit", "unterminated-last-line",
        "terminated-last-line", "both-limits-with-multibyte-text",
    ],
)
def test_inclusive_line_and_byte_limits_preserve_exact_bytes(track_input, body, media_type):
    async def chunks():
        yield b""
        yield body[:3]
        yield body[3:]

    assert asyncio.run(track_input.read_track_input(chunks(), media_type)).utf8 == body


@pytest.mark.parametrize(
    ("body", "code", "limits"),
    [
        (b"", "empty_input", ()),
        ("\t\n\u00a0\u0085\u1680\u2007\u2028\u2029\u3000".encode(), "empty_input", ()),
        (b"invalid \xf0\x9f", "invalid_utf8", ()),
        (b"x" * 100_001, "input_too_many_bytes", ("100,000",)),
        (b"\xff" * 100_001, "input_too_many_bytes", ("100,000",)),
        (b"x\n" * 2_000 + b"x", "input_too_many_lines", ("2,000",)),
        (b"\n" * 2_001, "input_too_many_lines", ("2,000",)),
        (
            b"x" * 100_000 + b"\n" * 2_001,
            "input_too_many_bytes_and_lines",
            ("100,000", "2,000"),
        ),
    ],
    ids=[
        "empty", "unicode-whitespace", "invalid-utf8", "byte-limit", "size-before-encoding",
        "line-limit-without-final-lf", "size-before-whitespace", "both-limits",
    ],
)
def test_rejection_identifies_each_exceeded_limit(track_input, body, code, limits):
    async def chunks():
        for offset in range(0, len(body), 997):
            yield body[offset : offset + 997]

    with pytest.raises(CodemusicError) as error:
        asyncio.run(track_input.read_track_input(chunks(), CONTENT_TYPE))
    assert error.value.code == code
    assert all(limit in error.value.message for limit in limits)


@pytest.mark.parametrize(
    "media_type", [None, "", "application/json", "text/plain; charset=latin-1"]
)
def test_unsupported_content_type_is_rejected_before_body_is_read(track_input, media_type):
    async def chunks():
        pytest.fail("Content-Type must be checked before consuming the body")
        yield b"x"

    with pytest.raises(track_input.UnsupportedMediaType) as error:
        asyncio.run(track_input.read_track_input(chunks(), media_type))
    assert error.value.code == "unsupported_media_type"


def test_stops_reading_when_both_limits_are_known(track_input):
    async def chunks():
        yield b"x" * 100_001
        yield b"\n" * 2_000
        yield b"x"
        pytest.fail("The stream must not be read after both limits have been exceeded")

    with pytest.raises(CodemusicError) as error:
        asyncio.run(track_input.read_track_input(chunks(), CONTENT_TYPE))
    assert error.value.code == "input_too_many_bytes_and_lines"
