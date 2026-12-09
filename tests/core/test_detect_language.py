"""Language auto-detection over realistic pasted snippets.

Each file in tests/fixtures/detect is named `<language>-<n>.txt`. Detection runs the way a
pasted snippet arrives on the site: raw bytes, no language hint and no filename. The corpus
deliberately pairs languages that share surface syntax (C#/Java/JavaScript/TypeScript,
Kotlin/Scala/Swift/Dart, C/C++, Ruby/Python/Elixir, Bash/PowerShell/Perl, CSS/SCSS,
Solidity/JavaScript, Zig/Rust, R/Elixir, Markdown with code fences, prose with code words).
"""

from pathlib import Path

import pytest

from codemusic.core.analyze import analyze_text
from codemusic.core.ast_parse import SUPPORTED_LANGUAGES, detect_language

CORPUS = Path(__file__).resolve().parents[1] / "fixtures" / "detect"
SAMPLES = sorted(CORPUS.glob("*.txt"))


def _expected(sample: Path) -> str:
    return sample.stem.rsplit("-", 1)[0]


def test_corpus_covers_every_supported_language_twice():
    counts: dict[str, int] = {}
    for sample in SAMPLES:
        counts[_expected(sample)] = counts.get(_expected(sample), 0) + 1

    assert set(counts) <= set(SUPPORTED_LANGUAGES)
    missing = [
        lang for lang in SUPPORTED_LANGUAGES if lang != "auto" and counts.get(lang, 0) < 2
    ]
    assert missing == []


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda sample: sample.stem)
def test_pasted_snippet_is_detected_without_hint_or_filename(sample: Path):
    analysis = analyze_text(sample.read_bytes())

    assert analysis.language == _expected(sample)


# Short snippets where one language's habit looks like another language's keyword.
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("Let me know when this is done and we can ship it to the team next week.", "text"),
        ("I watched a sci-fi film and then walked to the end of the street for bread.", "text"),
        ("server:\n  timeout: 5m\n  retries: 3\n", "yaml"),
        ("$(document).ready(function () {\n  $('.menu').toggleClass('open');\n});\n", "javascript"),
        ('def tag(price: float) -> str:\n    return f"${price:.2f}"\n', "python"),
        ("package Foo;\nuse strict;\n\nsub new {\n    my ($class) = @_;\n}\n", "perl"),
        ("void main() {\n  var list = [1, 2, 3];\n  list.forEach((x) => print(x));\n}\n", "dart"),
        ("let doubled = [1, 2, 3].map { $0 * 2 }\nprint(doubled)\n", "swift"),
        ('for f in *.log; do\n  gzip "$f"\ndone\n', "bash"),
        ("select name, email from users where active = 1;\n", "sql"),
        ("main :: IO ()\nmain = do\n  name <- getLine\n  putStrLn name\n", "haskell"),
        ("public struct Money\n{\n    public decimal Amount { get; init; }\n}\n", "csharp"),
    ],
)
def test_short_snippet_is_not_mistaken_for_a_lookalike(source: str, expected: str):
    assert detect_language(source) == expected
