import hashlib
import re

import pytest
from fastapi.testclient import TestClient

from codemusic.api.app import STATIC_DIR, create_app
from codemusic.api.assets import IMMUTABLE, REVALIDATE, AssetVersions
from codemusic.api.page import PUBLIC_ORIGIN_ENV

FONT = "fonts/jetbrains-mono-latin-wght-normal.woff2"
LINKED = [
    "beatcoden-icon.svg",
    "beatcoden-logo.svg",
    "prism-1.30.0.min.js",
    "syntax.js",
    "examples.js",
    "mixer.js",
    "code-dna.js",
    "studio.css",
    "og.png",
    FONT,
]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv(PUBLIC_ORIGIN_ENV, raising=False)
    return TestClient(create_app())


def short_hash(name: str) -> str:
    return hashlib.sha256((STATIC_DIR / name).read_bytes()).hexdigest()[:12]


@pytest.mark.parametrize("name", LINKED)
def test_page_links_local_files_with_their_content_hash(client, name):
    text = client.get("/").text

    assert f'/{name}?v={short_hash(name)}"' in text
    assert f'/{name}"' not in text


def test_page_leaves_no_local_file_unversioned(client):
    text = client.get("/").text

    local = r'(?:="|url\(")(?:http://testserver)?/[\w./-]+\.(?:css|js|png|svg|woff2)"'
    assert re.findall(local, text) == []


@pytest.mark.parametrize("name", ["examples.js", FONT])
def test_current_version_is_cached_for_a_year(client, name):
    response = client.get(f"/{name}?v={short_hash(name)}")

    assert response.status_code == 200
    assert response.headers["cache-control"] == IMMUTABLE


@pytest.mark.parametrize("query", ["", "?v=stale", "?v=a&v=b", "?other=1"])
def test_any_other_request_revalidates(client, query):
    response = client.get(f"/examples.js{query}")

    assert response.status_code == 200
    assert response.headers["cache-control"] == REVALIDATE


def test_not_modified_keeps_the_cache_header(client):
    url = f"/examples.js?v={short_hash('examples.js')}"
    etag = client.get(url).headers["etag"]

    response = client.get(url, headers={"if-none-match": etag})

    assert response.status_code == 304
    assert response.headers["cache-control"] == IMMUTABLE


def test_missing_file_is_still_not_found(client):
    assert client.get("/missing.js?v=abc").status_code == 404


def test_version_follows_file_changes(tmp_path):
    asset = tmp_path / "app.js"
    asset.write_bytes(b"one")
    versions = AssetVersions(tmp_path)
    first = versions.version("app.js")

    asset.write_bytes(b"two!")

    assert first == hashlib.sha256(b"one").hexdigest()[:12]
    assert versions.version("app.js") == hashlib.sha256(b"two!").hexdigest()[:12]


def test_same_file_same_version(tmp_path):
    (tmp_path / "app.js").write_bytes(b"same")

    assert AssetVersions(tmp_path).version("app.js") == AssetVersions(tmp_path).version("app.js")


def test_link_skips_missing_and_outside_files(tmp_path):
    (tmp_path / "static").mkdir()
    (tmp_path / "static" / "app.js").write_bytes(b"x")
    (tmp_path / "secret.png").write_bytes(b"x")
    versions = AssetVersions(tmp_path / "static")
    page = (
        '<script src="/app.js"></script><script src="/missing.js"></script>'
        '<img src="/../secret.png">'
    )

    linked = versions.link(page)

    assert f'<script src="/app.js?v={hashlib.sha256(b"x").hexdigest()[:12]}">' in linked
    assert '<script src="/missing.js">' in linked
    assert '<img src="/../secret.png">' in linked
