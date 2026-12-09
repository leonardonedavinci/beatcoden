"""Serves the studio page with absolute link-preview URLs filled in.

Link previews (Open Graph, X cards) need absolute image URLs, so the page carries the
``__PUBLIC_ORIGIN__`` placeholder and this route fills it in for each request. The
optional donate links point at ``CODEMUSIC_DONATE_URL``; without it they stay hidden.
Local files are linked with their content hash, so a deploy never meets a stale cache.
"""

import os
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from codemusic.api.assets import AssetVersions

ORIGIN_PLACEHOLDER = "__PUBLIC_ORIGIN__"
PUBLIC_ORIGIN_ENV = "CODEMUSIC_PUBLIC_ORIGIN"
DONATE_PLACEHOLDER = 'hidden href="__DONATE_URL__"'
DONATE_URL_ENV = "CODEMUSIC_DONATE_URL"


def public_origin(request: Request) -> str:
    """The site's origin: from the environment in production, else from the request."""
    configured = os.environ.get(PUBLIC_ORIGIN_ENV, "").strip().rstrip("/")
    if configured:
        return configured
    return str(request.base_url).rstrip("/")


def donate_url() -> str | None:
    """The donation page (e.g. Ko-fi) from the environment; only absolute https URLs count."""
    value = os.environ.get(DONATE_URL_ENV, "").strip()
    parts = urlsplit(value)
    return value if parts.scheme == "https" and parts.netloc else None


def page_router(static_dir: Path, versions: AssetVersions) -> APIRouter:
    router = APIRouter()
    index_path = static_dir / "index.html"

    @router.get("/", include_in_schema=False)
    @router.get("/index.html", include_in_schema=False)
    async def studio_page(request: Request) -> HTMLResponse:
        # Read on each request so edits show up under --reload; the file is small.
        page = versions.link(index_path.read_text(encoding="utf-8"))
        origin = escape(public_origin(request), quote=True)
        page = page.replace(ORIGIN_PLACEHOLDER, origin)
        donate = donate_url()
        shown = f'href="{escape(donate, quote=True)}"' if donate else "hidden"
        page = page.replace(DONATE_PLACEHOLDER, shown)
        return HTMLResponse(page, headers={"Cache-Control": "no-cache"})

    return router
