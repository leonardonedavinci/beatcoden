"""Cache busting for the studio's static files.

The page links every local file as ``/name.ext?v=<content hash>``. A deploy that changes a
file therefore changes its URL, and no browser or CDN cache can serve the old copy. A request
that carries the current hash may be cached for a year; any other request must revalidate.
"""

import hashlib
import os
import re
from pathlib import Path
from urllib.parse import parse_qs

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

VERSION_PARAM = "v"
IMMUTABLE = "public, max-age=31536000, immutable"
REVALIDATE = "no-cache"

# A local file in an attribute or a CSS url(): src="/x.js", href="/x.svg",
# url("/fonts/x.woff2") and the link-preview image content="__PUBLIC_ORIGIN__/og.png".
_LOCAL_FILE = re.compile(
    r'(?P<lead>="(?:__PUBLIC_ORIGIN__)?|url\(")/(?P<path>[\w./-]+\.(?:css|js|png|svg|woff2))"'
)


class AssetVersions:
    """Short content hashes of static files, recomputed when a file changes on disk."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory.resolve()
        self._hashes: dict[Path, tuple[tuple[int, int], str]] = {}

    def version(self, path: str) -> str | None:
        """The hash of ``path`` inside the static directory, or None if there is no such file."""
        file = (self._directory / path).resolve()
        if not file.is_relative_to(self._directory) or not file.is_file():
            return None
        stat = file.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        cached = self._hashes.get(file)
        if cached is not None and cached[0] == key:
            return cached[1]
        digest = hashlib.sha256(file.read_bytes()).hexdigest()[:12]
        self._hashes[file] = (key, digest)
        return digest

    def link(self, page: str) -> str:
        """Add ``?v=<hash>`` to every local file the page links."""

        def versioned(match: re.Match[str]) -> str:
            version = self.version(match["path"])
            if version is None:
                return match[0]
            return f'{match["lead"]}/{match["path"]}?{VERSION_PARAM}={version}"'

        return _LOCAL_FILE.sub(versioned, page)


class VersionedStaticFiles(StaticFiles):
    """Static files cached for a year when the URL names their current hash."""

    def __init__(self, *, versions: AssetVersions, **kwargs) -> None:
        super().__init__(**kwargs)
        self._versions = versions

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304):
            query = parse_qs(scope.get("query_string", b"").decode("latin-1"))
            current = self._versions.version(path.replace(os.sep, "/"))
            fresh = current is not None and query.get(VERSION_PARAM) == [current]
            response.headers["Cache-Control"] = IMMUTABLE if fresh else REVALIDATE
        return response
