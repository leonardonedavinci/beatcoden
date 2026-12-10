"""Read a source file and extract the features the music is built from.

Nothing here knows about sound.  The analysis combines multi-language
tree-sitter AST parsing (SonarSource-style Cognitive Complexity and syntax
error nodes) with language-agnostic line, indentation, naming and code-smell
heuristics so every language — and even incomplete snippets — works cleanly.
"""

from __future__ import annotations

import hashlib
import re
import zlib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from .ast_parse import AstLineInfo, AstSummary, detect_language, parse_ast
from .source import UNICODE_WHITE_SPACE, SourceInput, validate_source

BLANK = "blank"
CODE = "code"
KEYWORD = "keyword"
COMMENT = "comment"

MAX_DEPTH = 7

# A line whose first word is one of these changes control flow or declares
# something, so it gets a bright, accented note.
KEYWORDS = frozenset(
    """
    if else elif for while do loop return break continue yield await async
    def class fn function func fun struct enum impl trait interface type
    match switch case default try except catch finally throw raise with
    import from use package module namespace export lambda defer go select
    goto unless until begin end sub proc macro
    """.split()
)

# Lines that open a new named thing.  Their count shapes the chord stabs.
DEFINITIONS = frozenset(
    """
    def class fn function func fun struct enum impl trait interface type
    module namespace sub proc macro defn defun
    """.split()
)

# ABAP closes every block with its own END-word and declares methods and forms by name.
# These apply to ABAP only, so other languages keep exactly the notes they had.
ABAP_KEYWORDS = KEYWORDS | frozenset(
    """
    method form perform elseif when endif endloop enddo endwhile endcase endtry endselect
    endmethod endform endclass endfunction report
    """.split()
)
ABAP_DEFINITIONS = DEFINITIONS | frozenset(("method", "form"))

SYMBOLS = frozenset("{}[]()<>=+-*/%&|^!~?:;.,@#$\\")

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_FIRST_WORD = re.compile(r"[^A-Za-z_]*([A-Za-z_][A-Za-z0-9_]*)")

_TRIVIAL_LINES = frozenset(
    {
        "{",
        "}",
        "(",
        ")",
        "[",
        "]",
        "});",
        "},",
        "],",
        "),",
        "end",
        "else:",
        "else",
        "pass",
        "break",
        "continue",
        "return",
    }
)

_COMMON_SHORT_IDENTIFIERS = frozenset(
    """
    int str len max min sum map set abs all any zip var let const new null
    true false none self this cls err ok id io os re db ui sr hz in is or
    and not as to of by on at up do if for
    """.split()
)

_JUNK_NAMES = frozenset(
    """
    foo baz qux tmp temp asdf qwe qwerty zxc zxcv aaa bbb ccc xxx yyy
    zzz stuff thing var1 var2 var3 test1 test2 data1 data2 hack omg wtf
    lol idk myvar do_stuff func1 f1 a1 b1 b2 c1
    """.split()
)

_BARE_EXCEPT = re.compile(r"\bexcept\s*:")
_EMPTY_CATCH = re.compile(r"\bcatch\s*\([^)]*\)\s*\{\s*\}")
_SWALLOWED_EXCEPT = re.compile(r"\bexcept\b[^:]*:\s*pass\b")
_DYNAMIC_EXEC = re.compile(r"\b(?:eval|exec)\s*\(")
_GOTO_OR_GLOBAL = re.compile(r"\b(?:goto|global)\b")
_SMELL_MARKERS = re.compile(r"\b(TODO|FIXME|HACK|XXX|WTF)\b")
_REPEATED_CHAR = re.compile(r"^([a-z])\1{2,}$")
_REPEATED_PATTERN = re.compile(r"^([a-z]{2,4})\1+$")
_CODE_STRUCTURE = re.compile(r"[=(){}\[\]:;]|->|=>")
_VOWELS = frozenset("aeiouy")
_OPEN_TO_CLOSE = {"(": ")", "[": "]", "{": "}"}
_CLOSERS = frozenset(")]}")


@dataclass(frozen=True)
class Line:
    """One source line, reduced to what the lead melody and heatmap need."""

    kind: str  # BLANK, CODE, KEYWORD or COMMENT
    depth: int  # nesting level, 0..MAX_DEPTH
    length: int  # characters, without surrounding whitespace
    crc: int  # stable hash of the line's text
    ast_role: str = "code"
    cognitive: int = 0
    heat: float = 0.0  # 0.0 clean .. 1.0 severe local defect/complexity
    has_error: bool = False


@dataclass(frozen=True)
class CodeQuality:
    """Structural quality heuristics and AST complexity in [0.0, 1.0]."""

    score: float  # 1.0 = clean, well-structured; 0.0 = severely degraded
    nesting_penalty: float
    long_line_penalty: float
    duplication_penalty: float
    syntax_penalty: float
    naming_penalty: float
    smell_penalty: float
    cognitive_complexity: int = 0
    syntax_errors: int = 0
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class Analysis:
    digest: bytes
    music_digest: bytes
    lines: tuple[Line, ...]
    vocabulary: tuple[str, ...]  # identifiers, most frequent first
    symbol_density: float  # punctuation per non-blank character, 0..1
    definitions: int
    quality: CodeQuality
    language: str = "text"
    parser: str = "heuristic"
    function_count: int = 0
    loop_count: int = 0
    branch_count: int = 0

    @property
    def seed(self) -> int:
        return int.from_bytes(self.digest, "big")

    @property
    def quality_applicable(self) -> bool:
        return self.language not in ("text", "markdown")

    @property
    def nonblank_lines(self) -> int:
        return sum(1 for line in self.lines if line.kind != BLANK)


def _indent_unit(indents: Sequence[int]) -> int:
    """Guess how many spaces make one nesting level."""
    widths = [n for n in indents if n]
    if not widths:
        return 4
    # Prefer the widest unit that explains the most lines.
    return max((2, 3, 4, 8), key=lambda unit: (sum(n % unit == 0 for n in widths), unit))


def _symbol_density(lines: Sequence[str]) -> float:
    visible = sum(len(s) - s.count(" ") - s.count("\t") for s in lines)
    symbols = sum(1 for s in lines for ch in s if ch in SYMBOLS)
    return symbols / visible if visible else 0.0


def _kinds(
    raw_lines: Sequence[str], stripped_lines: Sequence[str], ast: AstSummary
) -> list[str]:
    keywords = ABAP_KEYWORDS if ast.language == "abap" else KEYWORDS
    kinds = []
    closing = None  # set while inside a block comment
    for raw, text, info in zip(raw_lines, stripped_lines, ast.per_line, strict=True):
        if not text:
            kinds.append(BLANK)
            continue
        if ast.parser == "tree-sitter":
            comment = info.role == "comment"
        elif ast.language == "abap":
            comment = raw.startswith("*") or text.startswith('"')
        elif ast.language == "cobol":
            comment = raw[6:7] in ("*", "/") or text.startswith("*>")
        else:
            # Keep the generic markers for unclassified snippets.
            comment = closing is not None or text.startswith(("/*", "#", "//"))
            if closing or text.startswith("/*"):
                closing = None if "*/" in text else "*/"
        if comment:
            kinds.append(COMMENT)
        else:
            word = _FIRST_WORD.match(text)
            is_keyword = word is not None and word.group(1).lower() in keywords
            kinds.append(KEYWORD if is_keyword else CODE)
    return kinds


def _syntax_errors(code_texts: Sequence[str], language: str) -> tuple[int, int]:
    """Count unbalanced brackets and unclosed double quotes across code lines."""
    stack: list[str] = []
    bracket_errors = 0
    unclosed_quotes = 0

    for text in code_texts:
        if '"""' in text or "'''" in text:
            continue
        in_quote: str | None = None
        escaped = False
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if escaped:
                escaped = False
                i += 1
                continue
            if in_quote is not None:
                if ch == "\\":
                    escaped = True
                elif ch == in_quote:
                    in_quote = None
                i += 1
                continue
            # ABAP's comments and literals have already been masked. Its # is an operand.
            if language != "abap" and (ch == "#" or text.startswith("//", i)):
                break
            if ch == '"':
                in_quote = '"'
            elif ch == "'" and (i == 0 or not text[i - 1].isalnum()):
                in_quote = "'"
            elif ch in _OPEN_TO_CLOSE:
                stack.append(_OPEN_TO_CLOSE[ch])
            elif ch in _CLOSERS:
                if stack and stack[-1] == ch:
                    stack.pop()
                else:
                    bracket_errors += 1
            i += 1
        if in_quote == '"':
            unclosed_quotes += 1

    bracket_errors += len(stack)
    return bracket_errors, unclosed_quotes


def _is_junk_name(word: str) -> bool:
    low = word.lower()
    if low in _JUNK_NAMES or _REPEATED_CHAR.match(low) or _REPEATED_PATTERN.match(low):
        return True
    # Long all-consonant lowercase words look like keyboard smashes.
    return (
        len(low) >= 6
        and word.islower()
        and "_" not in low
        and not any(ch in _VOWELS for ch in low)
    )


def _line_heat(
    text: str,
    quality_text: str,
    kind: str,
    depth: int,
    ast_info: AstLineInfo,
    dup_counts: Counter[str],
) -> float:
    """Compute local defect/complexity heat in [0.0, 1.0] for one line."""
    if kind == BLANK:
        return 0.0
    if ast_info.has_error:
        return 1.0
    heat = 0.0
    if kind == COMMENT:
        if _SMELL_MARKERS.search(text):
            heat += 0.35
        return round(min(1.0, heat), 3)

    if ast_info.cognitive >= 4:
        heat += min(0.75, 0.20 * (ast_info.cognitive - 2))
    elif ast_info.cognitive == 3:
        heat += 0.22
    if depth >= 5:
        heat += min(0.55, 0.25 * (depth - 4))
    if len(text) > 120:
        heat += 0.35
    elif len(text) > 100:
        heat += 0.18
    if quality_text.count(";") >= 2:
        heat += 0.35
    if (
        _BARE_EXCEPT.search(quality_text)
        or _SWALLOWED_EXCEPT.search(quality_text)
        or _EMPTY_CATCH.search(quality_text)
        or _DYNAMIC_EXEC.search(quality_text)
        or _GOTO_OR_GLOBAL.search(quality_text)
    ):
        heat += 0.50
    if _SMELL_MARKERS.search(quality_text):
        heat += 0.25
    if text not in _TRIVIAL_LINES and (
        (len(text) >= 8 and dup_counts[text] >= 3) or (len(text) >= 3 and dup_counts[text] >= 4)
    ):
        heat += 0.35
    return round(min(1.0, heat), 3)


def _evaluate_quality(
    lines: Sequence[Line],
    stripped: Sequence[str],
    quality_lines: Sequence[str],
    tabs: Sequence[int],
    spaces: Sequence[int],
    symbol_density: float,
    definitions: int,
    ast_summary: AstSummary,
) -> CodeQuality:
    code_pairs = [
        (line, text)
        for line, text in zip(lines, stripped, strict=True)
        if line.kind in (CODE, KEYWORD)
    ]
    nonblank_texts = [
        text for line, text in zip(lines, stripped, strict=True) if line.kind != BLANK
    ]
    code_lines = [line for line, _ in code_pairs]
    code_texts = [text for _, text in code_pairs]
    code_tokens = [
        text for line, text in zip(lines, quality_lines, strict=True)
        if line.kind in (CODE, KEYWORD)
    ]

    # 1. Excessive nesting & SonarSource Cognitive Complexity.
    if code_lines:
        max_depth = max(line.depth for line in code_lines)
        if max_depth <= 4:
            nesting_penalty = 0.0
        else:
            very_deep = sum(1 for line in code_lines if line.depth >= 5) / len(code_lines)
            extreme_deep = sum(1 for line in code_lines if line.depth >= 6) / len(code_lines)
            nesting_penalty = min(
                0.35, 0.06 * (max_depth - 4) + 0.30 * very_deep + 0.25 * extreme_deep
            )
        # Cognitive complexity density: clean code stays <= 0.6/line or <= 15 total.
        if ast_summary.total_cognitive > 15:
            cog_density = ast_summary.total_cognitive / max(1, len(code_lines))
            if cog_density > 0.55:
                nesting_penalty = min(
                    0.38, nesting_penalty + min(0.20, (cog_density - 0.55) * 0.25)
                )
    else:
        nesting_penalty = 0.0

    # 2. Unreadable / crammed long lines and multi-statement one-liners.
    if nonblank_texts:
        over_100 = sum(1 for s in nonblank_texts if len(s) > 100) / len(nonblank_texts)
        over_140 = sum(1 for s in nonblank_texts if len(s) > 140) / len(nonblank_texts)
        multi_stmt = sum(1 for s in code_tokens if s.count(";") >= 2) / max(1, len(code_tokens))
        max_len = max(len(s) for s in nonblank_texts)
        spike = 0.08 if max_len > 160 else (0.04 if max_len > 120 else 0.0)
        long_line_penalty = min(0.25, 0.22 * over_100 + 0.20 * over_140 + 0.28 * multi_stmt + spike)
    else:
        long_line_penalty = 0.0

    # 3. Copy-paste duplication of substantive code lines.
    dup_candidates = [s for s in code_texts if len(s) >= 3 and s not in _TRIVIAL_LINES]
    if len(dup_candidates) >= 3:
        counts = Counter(dup_candidates)
        excess = sum(
            count - 1
            for text, count in counts.items()
            if (len(text) >= 8 and count >= 2) or (len(text) < 8 and count >= 3)
        )
        dup_ratio = excess / len(dup_candidates)
        duplication_penalty = min(0.30, max(0.0, (dup_ratio - 0.15) * 0.65))
    else:
        duplication_penalty = 0.0

    # 4. Syntax chaos: tree-sitter AST errors + unbalanced brackets/quotes + gibberish.
    bracket_errors, unclosed_quotes = (
        _syntax_errors(code_tokens, ast_summary.language)
        if ast_summary.parser == "heuristic" else (0, 0)
    )
    ast_err_part = min(0.35, 0.16 * ast_summary.error_count)
    bracket_part = min(0.35, 0.12 * bracket_errors + 0.10 * unclosed_quotes)
    if ast_summary.language == "abap":
        symbol_density = _symbol_density(code_tokens)
    chaos_part = min(0.25, max(0.0, (symbol_density - 0.48) * 1.2))
    joined_code = "\n".join(code_tokens)
    if (
        ast_summary.parser == "heuristic"
        and code_texts
        and len(joined_code) >= 12
        and not _CODE_STRUCTURE.search(joined_code)
        and not (ast_summary.language == "abap" and joined_code.rstrip().endswith("."))
        and not any(line.kind == KEYWORD for line in code_lines)
    ):
        chaos_part += 0.35
    syntax_penalty = min(0.45, max(ast_err_part, bracket_part) + chaos_part)

    # 5. Cryptic or junk identifier naming.
    identifiers = [
        word
        for s in code_tokens
        for word in _IDENT.findall(s)
        if word.lower() not in KEYWORDS and word.lower() not in _COMMON_SHORT_IDENTIFIERS
    ]
    if ast_summary.language == "json":
        naming_penalty = 0.0
    elif code_texts and not identifiers:
        naming_penalty = 0.18
    elif identifiers:
        junk_ratio = sum(1 for w in identifiers if _is_junk_name(w)) / len(identifiers)
        single_ratio = sum(1 for w in identifiers if len(w) == 1) / len(identifiers)
        excess_single = max(0.0, single_ratio - 0.35) if len(identifiers) >= 3 else 0.0
        naming_penalty = min(0.25, 0.35 * junk_ratio + 0.35 * excess_single)
    else:
        naming_penalty = 0.0

    # 6. Code smells: mixed indentation, bare except, eval/exec, goto/global, HACK/TODO, monolith.
    smell = 0.0
    smell_sources = []
    has_tabs = any(t > 0 for t, s in zip(tabs, stripped, strict=True) if s)
    has_spaces = any(sp > 0 for sp, s in zip(spaces, stripped, strict=True) if s)
    if has_tabs and has_spaces:
        smell += 0.12
        smell_sources.append("mixed tabs and spaces")
    if any(_BARE_EXCEPT.search(s) for s in code_tokens):
        smell += 0.10
        smell_sources.append("bare except")
    if any(_EMPTY_CATCH.search(s) or _SWALLOWED_EXCEPT.search(s) for s in code_tokens):
        smell += 0.10
        smell_sources.append("empty error handlers")
    if any(_DYNAMIC_EXEC.search(s) for s in code_tokens):
        smell += 0.10
        smell_sources.append("eval or exec calls")
    if any(_GOTO_OR_GLOBAL.search(s) for s in code_tokens):
        smell += 0.08
        smell_sources.append("goto or global")
    markers = {
        marker.group(1)
        for text in (*quality_lines, *ast_summary.comments)
        for marker in _SMELL_MARKERS.finditer(text)
    }
    smell += min(0.12, 0.06 * len(markers))
    if markers:
        smell_sources.append("/".join(sorted(markers)) + " markers")
    blank_count = sum(1 for line in lines if line.kind == BLANK)
    comment_count = sum(1 for line in lines if line.kind == COMMENT)
    if len(code_lines) >= 25 and blank_count == 0 and comment_count == 0 and definitions == 0:
        smell += 0.12
        smell_sources.append("an unbroken code block")
    if ast_summary.max_function_lines > 75:
        smell += min(0.14, 0.06 + (ast_summary.max_function_lines - 75) * 0.002)
        smell_sources.append("long functions")
    if ast_summary.max_parameters > 6:
        smell += min(0.10, 0.04 * (ast_summary.max_parameters - 5))
        smell_sources.append("large parameter lists")
    smell_penalty = min(0.30, smell)

    total_penalty = (
        nesting_penalty
        + long_line_penalty
        + duplication_penalty
        + syntax_penalty
        + naming_penalty
        + smell_penalty
    )
    score = round(max(0.0, min(1.0, 1.0 - total_penalty)), 4)

    reasons: list[str] = []
    if ast_summary.error_count > 0:
        line_list = ", ".join(str(n) for n in ast_summary.error_lines[:5])
        reasons.append(
            f"Syntax errors on lines {line_list} add bitcrushing and dissonance."
        )
    elif syntax_penalty >= 0.15:
        reasons.append("Unbalanced brackets or unstructured text disrupt the harmony.")
    if nesting_penalty >= 0.10:
        reasons.append(
            f"Deep nesting and cognitive complexity ({ast_summary.total_cognitive}) "
            "detune instruments and disrupt the rhythm."
        )
    if duplication_penalty >= 0.08:
        reasons.append("Repeated code makes the melody tense and repetitive.")
    if long_line_penalty >= 0.08:
        reasons.append("Long lines or multiple statements on one line add distortion.")
    if naming_penalty >= 0.10:
        reasons.append("Cryptic variable names introduce out-of-tune notes.")
    if smell_penalty >= 0.10:
        reasons.append(f"Mix texture reflects {', '.join(smell_sources)}.")
    if not reasons:
        reasons.append("Clean structure keeps the rhythm steady and the melody in tune.")

    return CodeQuality(
        score=score,
        nesting_penalty=round(nesting_penalty, 4),
        long_line_penalty=round(long_line_penalty, 4),
        duplication_penalty=round(duplication_penalty, 4),
        syntax_penalty=round(syntax_penalty, 4),
        naming_penalty=round(naming_penalty, 4),
        smell_penalty=round(smell_penalty, 4),
        cognitive_complexity=ast_summary.total_cognitive,
        syntax_errors=ast_summary.error_count,
        reasons=tuple(reasons),
    )


def analyze_text(
    submitted_utf8: bytes | SourceInput,
    language_hint: str | None = None,
    filename: str | None = None,
) -> Analysis:
    """Extract musical, AST and structural quality features from exact submitted bytes."""
    source = submitted_utf8
    if isinstance(source, bytes):
        source = validate_source(source)
    submitted_utf8, text = source.utf8, source.text
    raw_lines = text.removesuffix("\n").split("\n") if text else []
    stripped = [raw.strip(UNICODE_WHITE_SPACE) for raw in raw_lines]

    language = detect_language(text, hint=language_hint, filename=filename)
    ast_summary = parse_ast(submitted_utf8, language, len(raw_lines))
    quality_source = ast_summary.quality_source
    quality_lines = (
        quality_source.decode("utf-8").removesuffix("\n").split("\n")
        if quality_source is not None else raw_lines
    )

    tabs, spaces = [], []
    for raw in raw_lines:
        lead = raw[: len(raw) - len(raw.lstrip(" \t"))]
        tabs.append(lead.count("\t"))
        spaces.append(lead.count(" "))
    unit = _indent_unit([n for n, s in zip(spaces, stripped, strict=True) if s])

    kinds = _kinds(raw_lines, stripped, ast_summary)
    dup_counts = Counter(
        s for s, k in zip(stripped, kinds, strict=True) if k in (CODE, KEYWORD) and s
    )

    lines = []
    definitions = 0
    for text_, quality_text, kind, tab, space, ast_info in zip(
        stripped, quality_lines, kinds, tabs, spaces, ast_summary.per_line, strict=True
    ):
        definition_words = ABAP_DEFINITIONS if language == "abap" else DEFINITIONS
        if kind == KEYWORD and _FIRST_WORD.match(text_).group(1).lower() in definition_words:
            definitions += 1
        elif ast_info.role == "definition":
            definitions += 1
        indent_depth = 0 if kind == BLANK else min(MAX_DEPTH, tab + space // unit)
        depth = 0 if kind == BLANK else min(MAX_DEPTH, max(indent_depth, ast_info.depth))
        ast_role = "blank" if kind == BLANK else ("comment" if kind == COMMENT else ast_info.role)
        heat = (
            0.0 if language in ("text", "markdown")
            else _line_heat(text_, quality_text.strip(), kind, depth, ast_info, dup_counts)
        )
        lines.append(
            Line(
                kind=kind,
                depth=depth,
                length=len(text_),
                crc=zlib.crc32(text_.encode("utf-8")),
                ast_role=ast_role,
                cognitive=ast_info.cognitive,
                heat=heat,
                has_error=ast_info.has_error,
            )
        )

    # most_common() is a stable sort, so ties keep first-appearance order.
    vocabulary = tuple(word for word, _ in Counter(_IDENT.findall(text)).most_common())
    symbol_density = _symbol_density(stripped)
    quality = _evaluate_quality(
        lines, stripped, quality_lines, tabs, spaces, symbol_density, definitions, ast_summary
    )

    return Analysis(
        digest=hashlib.sha256(submitted_utf8).digest(),
        music_digest=hashlib.sha256(submitted_utf8.replace(b"\r\n", b"\n").rstrip(b"\n")).digest(),
        lines=tuple(lines),
        vocabulary=vocabulary,
        symbol_density=symbol_density,
        definitions=definitions,
        quality=quality,
        language=ast_summary.language,
        parser=ast_summary.parser,
        function_count=ast_summary.function_count,
        loop_count=ast_summary.loop_count,
        branch_count=ast_summary.branch_count,
    )
