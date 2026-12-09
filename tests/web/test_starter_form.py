import re
from html import unescape
from pathlib import Path

from fastapi.testclient import TestClient

from codemusic.api.app import create_app

STARTER = Path(__file__).resolve().parents[1] / "fixtures/starter.txt"


def test_starter_form_serves_the_exact_editable_example():
    response = TestClient(create_app()).get("/")
    assert response.status_code == 200
    html = response.text
    starter = STARTER.read_text(encoding="utf-8")
    field = re.search(r'<textarea\b([^>]*)>(.*?)</textarea>', html, re.S)
    assert field is not None, "Starter textarea is missing"
    assert 'id="source-text"' in field[1]
    assert "readonly" not in field[1] and "disabled" not in field[1]
    # The browser decodes character references in the textarea, e.g. &gt; in "=>".
    normalized_text = unescape(field[2]).replace("\r\n", "\n").replace("\r", "\n")
    assert normalized_text == starter
    assert '<label for="source-text">' in html
    assert '<button type="submit"' in html


def test_initial_page_hides_the_track_result():
    html = TestClient(create_app()).get("/").text
    assert 'id="track-result" hidden' in html
