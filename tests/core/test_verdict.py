import pytest

from codemusic.core.analyze import analyze_text
from codemusic.core.compose import build_breakdown, compose_score
from codemusic.core.verdict import (
    MAX_LINE_CHARS,
    MAX_TITLE_WORDS,
    VERDICTS,
    CodeVerdict,
    code_verdict,
)

_TANGLE = (
    "def f{i}(a, b, c, d, e, f, g, h):\n    global x\n    try:\n        if a:\n"
    "            for b in c:\n                while d:\n                    if e:\n"
    "                        if f:\n                            eval('x'); x = 1; y = 2\n"
    "    except:\n        pass\n"
)

BAND_SOURCES = {
    "prose": ("Hello there.\nThis is just a note about my weekend.\n", None),
    "syntax_chaos": ("def broken(:\n    return (1, 2\n", "python"),
    "spaghetti": ("".join(_TANGLE.replace("{i}", str(i)) for i in range(3)), "python"),
    "deep_nesting": (
        "def walk(items):\n    for item in items:\n        if item:\n"
        "            for child in item:\n                if child:\n"
        "                    while child:\n                        if child > 3:\n"
        "                            return child\n    return None\n",
        "python",
    ),
    "copy_paste": ("total = compute_value(alpha)\n" * 6 + "print(total)\n", "python"),
    "cryptic_names": (
        "def f(a, b, c):\n    x = a + b\n    y = x * c\n    z = y - a\n    return z\n",
        "python",
    ),
    "code_smells": (
        "def load(path):\n    # TODO: HACK fix later\n    try:\n"
        "        return open(path).read()\n    except:\n        pass\n",
        "python",
    ),
    "long_lines": (
        "def report(customer_name, order_identifier):\n    return f'Customer {customer_name} "
        "placed order {order_identifier} which was shipped to the warehouse and then forwarded'\n",
        "python",
    ),
    "one_liner": ("def double(value):\n    return value * 2\n", "python"),
    "config_calm": ('{\n  "name": "demo",\n  "version": "1.0.0",\n  "private": true\n}\n', "json"),
    "clean": (
        "def double(value):\n    return value * 2\n\n\ndef triple(value):\n    return value * 3\n",
        "python",
    ),
    "solid": (
        "def describe(order):\n"
        "    # TODO: add currency formatting\n"
        "    summary = f'Order {order.number} for {order.customer} contains {order.count} "
        "items in total and ships today'\n"
        "    return summary\n",
        "python",
    ),
}


def _verdict(source: str, language: str | None) -> CodeVerdict:
    return code_verdict(analyze_text(source.encode(), language_hint=language))


def test_every_band_has_a_reachable_example():
    assert set(BAND_SOURCES) == set(VERDICTS)


@pytest.mark.parametrize("band", sorted(BAND_SOURCES))
def test_each_band_is_reachable_from_real_code(band):
    source, language = BAND_SOURCES[band]
    verdict = _verdict(source, language)
    assert verdict.code == band
    assert (verdict.title, verdict.line) in VERDICTS[band]


def test_simple_yaml_gets_a_config_verdict():
    assert _verdict("name: demo\nversion: 1\nitems:\n  - one\n  - two\n", "yaml").code == (
        "config_calm"
    )


def test_json_quality_score_reasons_and_verdict_agree():
    source = b'{\n  "title": "After Hours",\n  "bpm": 120,\n  "tracks": [0, 4, 8, 12]\n}'
    analysis = analyze_text(source)
    quality = analysis.quality
    assert quality.score == 1.0 and quality.naming_penalty == 0
    assert quality.reasons == ("Clean structure keeps the rhythm steady and the melody in tune.",)
    assert code_verdict(analysis).code == "config_calm"


@pytest.mark.parametrize("band", sorted(VERDICTS))
def test_variants_are_short_shareable_one_liners(band):
    variants = VERDICTS[band]
    assert len(variants) >= 3
    assert len({title for title, _ in variants}) == len(variants)
    for title, line in variants:
        assert 2 <= len(title.split()) <= MAX_TITLE_WORDS, title
        assert 0 < len(line) <= MAX_LINE_CHARS, line
        assert line == line.strip() and "\n" not in line
        assert "you" not in line.lower().split(), "joke about the code, not the person"


@pytest.mark.parametrize("band", sorted(BAND_SOURCES))
def test_same_code_gets_the_same_verdict_every_time(band):
    source, language = BAND_SOURCES[band]
    first = _verdict(source, language)
    assert _verdict(source, language) == first
    # Line endings do not change the track, so they do not change the verdict either.
    assert _verdict(source.replace("\n", "\r\n"), language) == first


def test_different_inputs_in_one_band_can_get_different_variants():
    verdicts = {
        _verdict(f"def scale_{n}(value):\n    return value * {n}\n", "python")
        for n in range(40)
    }
    assert {verdict.code for verdict in verdicts} == {"one_liner"}
    assert len({verdict.title for verdict in verdicts}) > 1


def test_breakdown_exposes_the_verdict_under_quality():
    source, language = BAND_SOURCES["deep_nesting"]
    analysis = analyze_text(source.encode(), language_hint=language)
    breakdown = build_breakdown(analysis, compose_score(analysis))
    assert breakdown["quality"]["verdict"] == code_verdict(analysis).as_dict()
    assert set(breakdown["quality"]["verdict"]) == {"code", "title", "line"}
