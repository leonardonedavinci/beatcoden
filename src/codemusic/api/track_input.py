"""Validate the media type and stream the body into the shared input validator."""

from collections.abc import AsyncIterable
from email.message import Message

from codemusic.core.source import SourceBuffer, SourceInput


class UnsupportedMediaType(ValueError):
    code = "unsupported_media_type"


def _is_utf8_plain_text(content_type: str | None) -> bool:
    if not content_type or content_type.partition(";")[0].strip().lower() != "text/plain":
        return False
    header = Message()
    header["Content-Type"] = content_type
    return all(
        name.lower() != "charset" or (isinstance(value, str) and value.lower() == "utf-8")
        for name, value in header.get_params()[1:]
    )


async def read_track_input(chunks: AsyncIterable[bytes], content_type: str | None) -> SourceInput:
    if not _is_utf8_plain_text(content_type):
        raise UnsupportedMediaType("Send UTF-8 text with Content-Type text/plain.")

    source = SourceBuffer()
    async for chunk in chunks:
        if not source.append(chunk):
            break
    return source.finish()
