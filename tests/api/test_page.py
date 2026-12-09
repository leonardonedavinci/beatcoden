import pytest
from fastapi.testclient import TestClient

from codemusic.api.app import create_app
from codemusic.api.page import DONATE_URL_ENV, ORIGIN_PLACEHOLDER, PUBLIC_ORIGIN_ENV


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv(PUBLIC_ORIGIN_ENV, raising=False)
    monkeypatch.delenv(DONATE_URL_ENV, raising=False)
    return TestClient(create_app())


@pytest.mark.parametrize("path", ["/", "/index.html"])
def test_page_fills_link_preview_origin_from_request(client, path):
    response = client.get(path)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert ORIGIN_PLACEHOLDER not in response.text
    assert '<meta property="og:image" content="http://testserver/og.png?v=' in response.text
    assert '<meta name="twitter:card" content="summary_large_image">' in response.text


def test_page_prefers_configured_public_origin(client, monkeypatch):
    monkeypatch.setenv(PUBLIC_ORIGIN_ENV, "https://music.example/")

    text = client.get("/").text

    assert '<meta property="og:url" content="https://music.example/">' in text
    assert '<meta property="og:image" content="https://music.example/og.png?v=' in text


def test_page_escapes_request_derived_origin(client):
    text = client.get("/", headers={"host": 'evil.test"><script>'}).text

    assert '"><script>' not in text.split("<style>", 1)[0]


def test_link_preview_image_is_served(client):
    response = client.get("/og.png")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG\r\n\x1a\n")
    # IHDR width and height: 1200 x 630.
    assert int.from_bytes(response.content[16:20], "big") == 1200
    assert int.from_bytes(response.content[20:24], "big") == 630


def test_header_links_to_github(client):
    text = client.get("/").text

    link = 'class="keycap github-link" href="https://github.com/leonardonedavinci/beatcoden"'
    assert link in text
    assert 'rel="noopener noreferrer"' in text


def test_header_links_to_the_vscode_extension(client):
    text = client.get("/").text

    marketplace = "https://marketplace.visualstudio.com/items?itemName=leonardonedavinci.beatcoden"
    assert f'class="keycap vscode-link" href="{marketplace}"' in text
    order = [text.index(f'class="keycap {name}-link"') for name in ("github", "vscode", "donate")]
    assert order == sorted(order)


def test_donate_links_stay_hidden_without_a_url(client):
    text = client.get("/").text

    assert "__DONATE_URL__" not in text
    assert '<a class="keycap donate-link" hidden' in text
    assert '<a class="footer-donate" hidden' in text


def test_donate_links_point_at_the_configured_url(client, monkeypatch):
    monkeypatch.setenv(DONATE_URL_ENV, "https://ko-fi.com/example?a=1&b=2")

    text = client.get("/").text

    assert text.count('href="https://ko-fi.com/example?a=1&amp;b=2"') == 2
    assert "donate-link\" hidden" not in text
    assert '<a class="keycap donate-link" href=' in text
    assert '<a class="footer-donate" href=' in text


@pytest.mark.parametrize(
    "value", ["http://ko-fi.com/example", "javascript:alert(1)", "ko-fi.com/x", " "]
)
def test_donate_links_ignore_non_https_urls(client, monkeypatch, value):
    monkeypatch.setenv(DONATE_URL_ENV, value)

    text = client.get("/").text

    assert '<a class="keycap donate-link" hidden' in text
    assert "javascript:" not in text.split("<style>", 1)[0]
