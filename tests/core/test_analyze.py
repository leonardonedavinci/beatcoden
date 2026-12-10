from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from importlib.util import find_spec
from threading import Barrier

import pytest


@pytest.fixture
def analyze():
    assert find_spec("codemusic.core.analyze") is not None, "Text analyzer is missing"
    from codemusic.core.analyze import analyze_text

    return analyze_text


def test_seed_uses_the_exact_utf8_bytes_and_is_independent_of_call_order(analyze):
    source = "   🎵\u00a0\n\tприклад\n".encode()
    initial = analyze(source)
    assert initial.digest == sha256(source).digest()
    assert initial.seed == int.from_bytes(initial.digest, "big")
    assert analyze(source[:-1]).seed != initial.seed
    assert analyze(source) == initial


def test_parallel_analysis_keeps_ast_features(analyze):
    source = b"".join(
        f"def branch_{index}(x):\n".encode()
        + b"    for value in x:\n        if value:\n            return value\n"
        for index in range(160)
    )
    expected = analyze(source, language_hint="python")
    assert expected.parser == "tree-sitter"
    together = Barrier(8, timeout=5)

    def run(_):
        together.wait()
        return analyze(source, language_hint="python")

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(result == expected for result in pool.map(run, range(16)))


def test_language_detection_samples_the_prefix_and_keeps_explicit_hints():
    from codemusic.core.ast_parse import LANGUAGE_SAMPLE_CHARS, detect_language

    padded = " " * LANGUAGE_SAMPLE_CHARS + "def sample():\n    return True"
    assert detect_language(padded) == "text"
    assert detect_language(padded, filename="sample.py") == "python"
    assert detect_language(padded, hint="rust") == "rust"
    assert detect_language("SELECT id\nFROM sample") == "sql"
    assert detect_language("if ready then\n    print(value)\nend") == "lua"
    assert detect_language('{"name": "' + "a" * LANGUAGE_SAMPLE_CHARS + '"}') == "json"


@pytest.mark.parametrize(("language", "source"), [
    ("rust", "fn main() { let mut n = 0; n += 1; println!(\"{n}\"); }"),
    ("powershell", "$name = Get-Item .\nWrite-Output $name"),
    ("perl", "use strict;\nmy $name = shift;\nprint $name;"),
    ("tsx", "type P = { age: number };\nexport const View = (p: P) => <b>{p.age}</b>;"),
    ("typescript", "export function id<T>(v: T) { return v; }"),
    ("scss", "$ink: black;\nbody { color: $ink; }"),
    ("yaml", "build:\n  steps:\n    - name: lint\n      tool: ruff"),
    ("sql", "SELECT 1;"),
    ("ruby", "puts 'Hello'"),
    ("css", "body { color: red }"),
    ("json", "[1, 2, 3]"),
    ("json", '{"status": "return", "class": "safe"}'),
    ("python", "items = [1, 2, 3]\nprint(sum(items))"),
    ("bash", "echo hello"),
    ("yaml", "port: 8000\nmode: development"),
])
def test_detect_language_from_pasted_snippets(language, source):
    from codemusic.core.ast_parse import detect_language

    assert detect_language(source) == language


def test_cobol_keeps_language_and_uses_line_analysis(analyze):
    source = b"       IDENTIFICATION DIVISION.\n       PROGRAM-ID. HELLO.\n"
    result = analyze(source, filename="hello.cob")
    assert result.language == "cobol"
    assert result.parser == "heuristic"
    assert len(result.lines) == 2


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("a\nb", [(0, 1), (0, 1)]),
        ("a\n\n", [(0, 1), (0, 0)]),
        ("a\n", [(0, 1)]),
        ("\na", [(0, 0), (0, 1)]),
        ("\tа\u2028β\x1c", [(1, 4)]),
        ("  \tb\n   ", [(2, 1), (0, 0)]),
    ],
)
def test_lf_separates_line_features_without_other_unicode_separators(analyze, source, expected):
    result = analyze(source.encode())
    assert [(line.depth, line.length) for line in result.lines] == expected


def test_sparse_input_keeps_the_only_nonblank_line(analyze):
    result = analyze(b"\n" * 1_999 + b"\tmelody()")
    assert len(result.lines) == 2_000
    assert result.nonblank_lines == 1
    assert all(line.length == 0 for line in result.lines[:-1])
    assert (result.lines[-1].depth, result.lines[-1].length) == (1, 8)


def test_quality_ignores_literal_contents_comments_and_for_header_separators(analyze):
    quoted = analyze(b"""message = 'eval(x); TODO; HACK'  # call eval(x) later""", "python")
    assert quoted.quality.score == 1.0
    assert quoted.lines[0].heat == 0
    active = analyze(b"message = eval(value)", "python")
    assert active.quality.smell_penalty > 0
    assert any("eval or exec" in reason for reason in active.quality.reasons)

    counted = analyze(
        b"void repeat(void) {\n  for (int i = 0; i < 10; ++i) {\n    run(i);\n  }\n}",
        "c",
    )
    assert counted.quality.long_line_penalty == 0
    assert counted.lines[1].heat == 0


def test_quality_scores_clean_code_high_and_bad_code_low(analyze):
    clean = analyze(
        b"def schedule(banks):\n"
        b"    steps = []\n"
        b"    for bank in banks:\n"
        b"        for index, value in enumerate(bank):\n"
        b"            if value > 0:\n"
        b"                steps.append((index, value))\n"
        b"    return steps\n"
    )
    spaghetti = analyze(
        b"def f(a,b,c,d,e):\n"
        b"    if a:\n"
        b"        if b:\n"
        b"            if c:\n"
        b"                if d:\n"
        b"                    if e:\n"
        b"                        try: x=a+b+c;y=d+e;z=x+y;"
        b"print(x,y,z,a,b,c,d,e,x,y,z,a,b,c,d,e,x,y,z,a,b,c,d,e)\n"
        b"                        except: pass # HACK TODO\n"
    )
    broken = analyze(b'def foo(x: {{{ [1, 2 ;;; asdfghjkl !!! ???\n\t  x = "unclosed')
    copypaste = analyze(b"tmp = foo + 1\n" * 16)
    gibberish = analyze(b"asdasdasd qweqweqwe zxcvzxcv")

    assert clean.quality.score >= 0.85
    assert spaghetti.quality.score <= 0.30
    assert spaghetti.quality.nesting_penalty > 0
    assert spaghetti.quality.smell_penalty > 0
    assert broken.quality.score <= 0.40
    assert broken.quality.syntax_penalty > 0
    assert copypaste.quality.score <= 0.55
    assert copypaste.quality.duplication_penalty > 0
    assert gibberish.quality.score <= 0.50
    assert clean.quality.score > copypaste.quality.score > spaghetti.quality.score


def test_tree_sitter_detects_languages_cognitive_complexity_and_ast_errors(analyze):
    rust_code = (
        b"fn main() {\n"
        b"    let mut total = 0;\n"
        b"    for i in 0..10 {\n"
        b"        if i % 2 == 0 {\n"
        b"            total += i;\n"
        b"        }\n"
        b"    }\n"
        b'    println!("{}", total);\n'
        b"}\n"
    )
    js_code = b"export const add = (a, b) => {\n  if (a > 0) { return a + b; }\n  return b;\n};\n"
    broken_py = b"def broken(x:\n    if x\n        return x\n"

    rust = analyze(rust_code)
    js = analyze(js_code)
    broken = analyze(broken_py, language_hint="python")

    assert rust.language == "rust"
    assert rust.parser == "tree-sitter"
    assert rust.function_count >= 1
    assert rust.loop_count >= 1
    assert rust.branch_count >= 1
    assert rust.quality.cognitive_complexity >= 3
    assert rust.quality.syntax_errors == 0

    assert js.language == "javascript"
    assert js.parser == "tree-sitter"

    assert broken.parser == "tree-sitter"
    assert broken.quality.syntax_errors >= 1
    assert any(line.has_error for line in broken.lines)

    csharp = analyze(
        b"using System;\nnamespace Demo { class P { static void Main() {} } }\n",
        filename="Program.cs",
    )
    assert csharp.language == "csharp"
    assert csharp.parser == "tree-sitter"

    # Deeply nested expressions must not trigger Python RecursionError.
    deep_expr = b"x = " + b"(" * 1200 + b"1" + b")" * 1200 + b"\n"
    deep_res = analyze(deep_expr, language_hint="python")
    assert len(deep_res.lines) == 1


def test_abap_uses_line_analysis_and_its_own_comment_marks(analyze):
    source = (
        b"REPORT zhello.\n"
        b"* A star in the first column is a comment\n"
        b'" So is a line that starts with a double quote\n'
        b"WRITE / 'Hello'. \" and a trailing double quote\n"
    )
    result = analyze(source)
    assert result.language == "abap"
    assert result.parser == "heuristic"
    assert [line.kind for line in result.lines] == ["keyword", "comment", "comment", "code"]
    assert result.quality.syntax_errors == 0


def test_abap_keywords_do_not_change_other_languages(analyze):
    python = analyze(b"method = 1\nform = 2\n", language_hint="python")
    abap = analyze(b"METHOD run.\nENDMETHOD.\n", language_hint="abap")
    assert [line.kind for line in python.lines] == ["code", "code"]
    assert [line.kind for line in abap.lines] == ["keyword", "keyword"]


def test_abap_inferred_type_scores_like_an_explicit_table_type(analyze):
    source = b"REPORT ztracks.\ntracks = VALUE #(\n  ( title = 'Anthem' ) )."
    inferred = analyze(source, "abap").quality
    explicit = analyze(source.replace(b"VALUE #(", b"VALUE ty_tracks("), "abap").quality
    assert inferred.score == explicit.score == 1
    assert inferred.syntax_penalty == 0


def test_abap_literals_comments_and_template_expressions(analyze):
    from codemusic.core.verdict import code_verdict

    source = (
        b"REPORT ztracks.\n"
        b"WRITE |((|.\n"
        b"WRITE 'don''t count (('.\n"
        b"WRITE `a doubled `` quote and ((`.\n"
        b'WRITE |\\| \\{ (( { strlen( |nested ((| ) }|. " ignore ((\n'
    )
    result = analyze(source, "abap")
    assert result.quality.syntax_penalty == 0
    assert code_verdict(result).code == "clean"
    broken = source.replace(b"strlen( |nested ((| )", b"strlen( |nested ((|")
    assert analyze(broken, "abap").quality.syntax_penalty > 0
    assert analyze(b"WRITE |((((((((((((((((|.", "abap").quality.score == 1


@pytest.mark.parametrize(("language", "source", "expected"), [
    ("c", b"#include <stdio.h>\n/* multi\n * line */ int count;\n/* alone */",
     [("code", "import"), ("comment", "comment"), ("code", "code"), ("comment", "comment")]),
    ("sql", b"-- Counts all invoices\nSELECT '--literal'; -- trailing\n/* block */",
     [("comment", "comment"), ("keyword", "code"), ("comment", "comment")]),
    ("abap", b"* first column\n  * amount\n  \" note\nDATA(number) = 2.",
     [("comment", "comment"), ("code", "code"), ("comment", "comment"), ("code", "code")]),
    ("cobol", b"000100* A comment\n       *> free comment\n       DISPLAY '#'.",
     [("comment", "comment"), ("comment", "comment"), ("code", "code")]),
])
def test_line_kind_and_role_use_the_language_comment_syntax(analyze, language, source, expected):
    result = analyze(source, language)
    assert [(line.kind, line.ast_role) for line in result.lines] == expected
