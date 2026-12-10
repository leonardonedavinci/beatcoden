"""Multi-language AST decomposition and SonarSource-style Cognitive Complexity.

Uses ``tree-sitter-language-pack`` to parse source code across 35+ major
languages without ever executing user code.  Uses an explicit iterative stack
traversal so deeply nested or generated files never hit Python's recursion limit.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import PurePath

from pygments.lexers import guess_lexer
from tree_sitter import Language, Parser
from tree_sitter_language_pack import Error, get_language, get_language_cache_only

from . import CodemusicError

LANGUAGE_SAMPLE_CHARS = 8_192

SUPPORTED_LANGUAGES = (
    "auto",
    "python",
    "javascript",
    "typescript",
    "tsx",
    "rust",
    "go",
    "java",
    "c",
    "cpp",
    "csharp",
    "php",
    "ruby",
    "kotlin",
    "swift",
    "dart",
    "scala",
    "elixir",
    "haskell",
    "clojure",
    "lua",
    "perl",
    "r",
    "julia",
    "zig",
    "solidity",
    "asm",
    "fortran",
    "cobol",
    "abap",
    "sql",
    "bash",
    "powershell",
    "dockerfile",
    "hcl",
    "toml",
    "yaml",
    "json",
    "html",
    "css",
    "scss",
    "ini",
    "markdown",
    "text",
)

# Exact grammar names verified against the pack manifest. COBOL uses line analysis
# because its native parser can stall on incomplete source. The pack has no ABAP grammar,
# so ABAP uses line analysis too.
_TS_PARSER_MAP = {
    "python": "python",
    "javascript": "javascript",
    "typescript": "typescript",
    "tsx": "tsx",
    "rust": "rust",
    "go": "go",
    "java": "java",
    "c": "c",
    "cpp": "cpp",
    "csharp": "csharp",
    "php": "php",
    "ruby": "ruby",
    "kotlin": "kotlin",
    "swift": "swift",
    "dart": "dart",
    "scala": "scala",
    "elixir": "elixir",
    "haskell": "haskell",
    "clojure": "clojure",
    "lua": "lua",
    "perl": "perl",
    "r": "r",
    "julia": "julia",
    "zig": "zig",
    "solidity": "solidity",
    "asm": "asm",
    "fortran": "fortran",
    "sql": "sql",
    "bash": "bash",
    "powershell": "powershell",
    "dockerfile": "dockerfile",
    "hcl": "hcl",
    "toml": "toml",
    "yaml": "yaml",
    "json": "json",
    "html": "html",
    "css": "css",
    "scss": "scss",
    "ini": "ini",
    "markdown": "markdown",
}

_EXT_MAP = {
    ".py": "python",
    ".pyw": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".mts": "typescript",
    ".tsx": "tsx",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".php": "php",
    ".rb": "ruby",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".swift": "swift",
    ".dart": "dart",
    ".scala": "scala",
    ".ex": "elixir",
    ".exs": "elixir",
    ".hs": "haskell",
    ".clj": "clojure",
    ".cljs": "clojure",
    ".lisp": "clojure",
    ".lua": "lua",
    ".pl": "perl",
    ".pm": "perl",
    ".r": "r",
    ".jl": "julia",
    ".zig": "zig",
    ".sol": "solidity",
    ".asm": "asm",
    ".s": "asm",
    ".f90": "fortran",
    ".f": "fortran",
    ".for": "fortran",
    ".cob": "cobol",
    ".cbl": "cobol",
    ".abap": "abap",
    ".sql": "sql",
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "bash",
    ".ps1": "powershell",
    ".psm1": "powershell",
    ".tf": "hcl",
    ".hcl": "hcl",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "scss",
    ".ini": "ini",
    ".cfg": "ini",
    ".conf": "ini",
    ".env": "ini",
    ".md": "markdown",
}

_PYGMENTS_ALIAS_MAP = {
    "python": "python",
    "javascript": "javascript",
    "typescript": "typescript",
    "tsx": "tsx",
    "rust": "rust",
    "go": "go",
    "java": "java",
    "c": "c",
    "c++": "cpp",
    "cpp": "cpp",
    "c#": "csharp",
    "csharp": "csharp",
    "php": "php",
    "ruby": "ruby",
    "kotlin": "kotlin",
    "swift": "swift",
    "dart": "dart",
    "scala": "scala",
    "elixir": "elixir",
    "haskell": "haskell",
    "clojure": "clojure",
    "lua": "lua",
    "perl": "perl",
    "s": "r",
    "r": "r",
    "julia": "julia",
    "zig": "zig",
    "solidity": "solidity",
    "nasm": "asm",
    "gas": "asm",
    "fortran": "fortran",
    "cobol": "cobol",
    "abap": "abap",
    "sql": "sql",
    "bash": "bash",
    "sh": "bash",
    "powershell": "powershell",
    "docker": "dockerfile",
    "terraform": "hcl",
    "toml": "toml",
    "yaml": "yaml",
    "json": "json",
    "html": "html",
    "css": "css",
    "scss": "scss",
    "ini": "ini",
    "markdown": "markdown",
}

_DEF_NODES = frozenset(
    {
        "function_definition",
        "function_declaration",
        "function_item",
        "method_declaration",
        "method_definition",
        "class_definition",
        "class_declaration",
        "struct_item",
        "enum_item",
        "impl_item",
        "trait_item",
        "interface_declaration",
        "type_alias_declaration",
        "func_literal",
        "arrow_function",
        "subroutine_statement",
        "contract_declaration",
    }
)

_PARAM_LIST_NODES = frozenset(
    {
        "parameters",
        "formal_parameters",
        "parameter_list",
        "function_value_parameters",
    }
)

_LOOP_NODES = frozenset(
    {
        "for_statement",
        "for_in_statement",
        "for_expression",
        "while_statement",
        "while_expression",
        "do_statement",
        "loop_expression",
        "foreach_statement",
        "enhanced_for_statement",
    }
)

_BRANCH_NODES = frozenset(
    {
        "if_statement",
        "if_expression",
        "switch_statement",
        "switch_expression",
        "match_statement",
        "match_expression",
        "conditional_expression",
        "ternary_expression",
        "when_expression",
    }
)

_CONTINUATION_NODES = frozenset(
    {
        "elif_clause",
        "else_clause",
        "else_if_clause",
        "case_clause",
        "switch_case",
        "match_arm",
    }
)

_CATCH_NODES = frozenset(
    {
        "except_clause",
        "catch_clause",
        "rescue",
    }
)

_RETURN_NODES = frozenset(
    {
        "return_statement",
        "return_expression",
        "yield",
        "throw_statement",
        "raise_statement",
    }
)

_IMPORT_NODES = frozenset(
    {
        "import_statement",
        "import_from_statement",
        "import_declaration",
        "use_declaration",
        "preproc_include",
        "using_directive",
    }
)

_BOOL_OPS = frozenset({"&&", "||", "and", "or"})
_LITERAL_NODES = frozenset({
    "string", "string_literal", "raw_string_literal", "template_string",
    "character_literal", "char_literal", "verbatim_string_literal",
    "interpreted_string_literal", "raw_string", "encapsed_string",
})
_INTERPOLATION_NODES = frozenset({"interpolation", "template_substitution"})
_COMMENT_NODES = frozenset({
    "comment", "line_comment", "block_comment", "multiline_comment", "documentation_comment",
    "line_outer_doc_comment", "block_outer_doc_comment", "xml_comment", "html_comment",
    "js_comment", "inline_preproc_comment", "multiline_preproc_comment", "marginalia",
    "shebang", "hash_bang_line",
})
_MASK_LITERAL = bytes(i if i in (10, 13) else 32 for i in range(256))

# In code, only column-one stars and double quotes open comments. Doubled
# delimiters belong to the quoted literal. Inside |...|, a backslash escapes
# the next character and { switches back to ABAP (which may open another template).
_ABAP_CODE_TOKEN = re.compile(
    rb"""^\*.*|".*|'(?:''|[^'\n])*(?:'|$)|`(?:``|[^`\n])*(?:`|$)|[|}]""", re.M
)
_ABAP_TEMPLATE_TOKEN = re.compile(rb"\\[^\n]|[|{]")


def _abap_quality_source(source: bytes) -> tuple[bytes, tuple[str, ...]]:
    masked = bytearray(source)
    comments = []
    cursor = 0
    templates = 0
    literal_text = False
    while cursor < len(source):
        pattern = _ABAP_TEMPLATE_TOKEN if literal_text else _ABAP_CODE_TOKEN
        token = pattern.search(source, cursor)
        if literal_text:
            stop = token.start() if token else len(source)
            masked[cursor:stop] = source[cursor:stop].translate(_MASK_LITERAL)
        if token is None:
            break
        value = token[0]
        start, cursor = token.span()
        if literal_text and value == b"{":
            literal_text = False
        elif not literal_text and templates and value == b"}":
            literal_text = True
        elif value != b"}":
            masked[start:cursor] = value.translate(_MASK_LITERAL)
            if value == b"|":
                templates += -1 if literal_text else 1
                literal_text = not literal_text
            elif value.startswith((b'"', b"*")):
                comments.append(value.decode("utf-8"))
    return bytes(masked), tuple(comments)


@dataclass(frozen=True)
class AstLineInfo:
    role: str = "code"
    depth: int = 0
    cognitive: int = 0
    has_error: bool = False


@dataclass(frozen=True)
class AstSummary:
    language: str
    parser: str  # "tree-sitter" or "heuristic"
    total_cognitive: int
    error_count: int
    error_lines: tuple[int, ...]
    function_count: int
    loop_count: int
    branch_count: int
    max_function_lines: int
    max_parameters: int
    per_line: tuple[AstLineInfo, ...]
    quality_source: bytes | None = None
    comments: tuple[str, ...] = ()


class GrammarUnavailable(CodemusicError):
    code = "grammar_unavailable"


@cache
def _cached_language(grammar: str) -> Language:
    try:
        return get_language_cache_only(grammar)
    except Error as error:
        raise GrammarUnavailable(
            "The language grammar is unavailable. Run codemusic --warmup-grammars during setup."
        ) from error


def warmup_parsers() -> int:
    """Fetch and verify supported grammars during installation."""
    for grammar in _TS_PARSER_MAP.values():
        try:
            get_language(grammar)
            Parser(_cached_language(grammar))
        except (Error, GrammarUnavailable, ValueError) as error:
            message = f"Could not preload tree-sitter grammar {grammar}: {error}"
            raise RuntimeError(message) from error
    return len(_TS_PARSER_MAP)


def language_from_filename(filename: str | None) -> str | None:
    if not filename:
        return None
    base = PurePath(filename.strip()).name.lower()
    if base in ("dockerfile", "containerfile") or base.startswith("dockerfile."):
        return "dockerfile"
    suffix = PurePath(base).suffix.lower()
    return _EXT_MAP.get(suffix)


def detect_language(
    text: str, hint: str | None = None, filename: str | None = None
) -> str:
    """Deterministically detect programming language from hint, filename, or source."""
    if hint:
        cleaned = hint.strip().lower()
        if cleaned != "auto" and cleaned in SUPPORTED_LANGUAGES:
            return cleaned

    by_ext = language_from_filename(filename)
    if by_ext:
        return by_ext

    source = text
    text = source[:LANGUAGE_SAMPLE_CHARS]
    stripped = text.strip()
    if not stripped:
        return "text"

    if stripped[:16].lower().startswith(("<!doctype html", "<html", "<div", "<section", "<svg")):
        return "html"
    if stripped.startswith("<?php"):
        return "php"
    if stripped.startswith(
        ("#!/bin/bash", "#!/bin/sh", "#!/usr/bin/env bash", "#!/usr/bin/env zsh")
    ):
        return "bash"
    if re.search(
        r"^\s*FROM\s+(?:--platform=\S+\s+)?[\w./:@${}-]+(?:\s+(?:AS|as)\s+[\w.-]+)?\s*$",
        text,
        re.M,
    ) and re.search(r"^\s*(RUN|COPY|CMD|ENTRYPOINT|WORKDIR|EXPOSE)\s+", text, re.M):
        return "dockerfile"
    closing_bracket = {"{": "}", "[": "]"}.get(stripped[0])
    if closing_bracket and source.rstrip().endswith(closing_bracket):
        try:
            json.loads(source)
        except (ValueError, RecursionError):
            pass
        else:
            return "json"

    scores: dict[str, int] = {
        lang: 0 for lang in SUPPORTED_LANGUAGES if lang not in ("auto", "text")
    }

    # Markdown with fenced code: score the document around the fences, not the code inside.
    md_heading = re.search(r"^#{1,6}\s+\S", text, re.M)
    if md_heading and len(re.findall(r"^[ \t]*```", text, re.M)) >= 2:
        scores["markdown"] += 8
        text = re.sub(r"^[ \t]*```[^\n]*\n.*?^[ \t]*```[^\n]*$", "", text, flags=re.M | re.S)

    # Assembly
    if re.search(
        r"^\s*(section\s+\.(text|data)|global\s+_start|mov\s+[er]?[a-d]x\b)",
        text,
        re.M | re.I,
    ):
        scores["asm"] += 8
    if re.search(r"\b(syscall|int\s+0x80|xor\s+[er]?ax,\s*[er]?ax|push\s+rbp)\b", text, re.I):
        scores["asm"] += 6
    asm_lines = re.findall(
        r"^\s*(?:mov|push|pop|add|sub|cmp|jmp|j[a-z]{1,3}|inc|dec|ret|call|xor|lea|syscall)\b",
        text,
        re.M | re.I,
    )
    if len(asm_lines) >= 4:
        scores["asm"] += 6

    # Solidity
    if re.search(r"\bpragma\s+solidity\b", text):
        scores["solidity"] += 10
    if re.search(r"\bcontract\s+\w+(?:\s+is\s+[\w\s,]+?)?\s*\{|\bmapping\s*\(", text):
        scores["solidity"] += 8
    if re.search(
        r"\bmsg\.(?:sender|value)\b|\bemit\s+[A-Z]\w*\("
        r"|\bfunction\s+\w+\([^)]*\)\s+(?:external|public|internal|private)\b",
        text,
    ):
        scores["solidity"] += 6

    # Rust / Zig
    if re.search(
        r"\b(fn\s+\w+\s*[(<]|let\s+mut\b|impl\b|pub\s+fn|println!|match\s+\w+\s*\{)", text
    ):
        scores["rust"] += 6
    if ("->" in text and "::" in text) or re.search(
        r"^\s*impl\s+\w+[^\n{]*\{|\blet\s+mut\b|\bprintln!\(", text, re.M
    ):
        scores["rust"] += 3
    if re.search(
        r"&mut\s|&self\b|\.unwrap\(\)|#\[derive\(|\bVec<|\bimpl\b[^\n{]*\bfor\b|\bOk\(\(\)\)", text
    ):
        scores["rust"] += 5
    if re.search(r'@import\("|\bfn\s+\w+\([^()\n]*\)\s*!?[\w\[\]]+\s*\{', text):
        scores["zig"] += 8
    if re.search(
        r"\bstd\.(?:debug|mem|testing|io|heap|fmt)\.|\.\{\s*\.\w+\s*=|=\s*(?:struct|enum|union)\s*\{"
        r"|^\s*test\s+\"",
        text,
        re.M,
    ):
        scores["zig"] += 6

    # Go
    # Go package names have no dots or semicolons, unlike Java, Kotlin and Scala packages.
    if re.search(r"^\s*package\s+[a-z_]\w*\s*$", text, re.M):
        scores["go"] += 5
    if re.search(r"\bfunc\s+(\([^)]+\)\s*)?\w+\s*\(|:=|\bfmt\.", text):
        scores["go"] += 5
    if re.search(
        r"\bchan\b|^\s*go\s+\w+\(|\bdefer\s+\w|\berr\s*!=\s*nil\b|\bmake\(\s*(?:\[\]|map\[|chan\b)",
        text,
        re.M,
    ):
        scores["go"] += 5

    # Python
    if re.search(r"^\s*def\s+\w+\s*\(.*\)\s*(->\s*[^:]+)?\s*:", text, re.M):
        scores["python"] += 6
    if re.search(r"^\s*class\s+\w+.*:", text, re.M):
        scores["python"] += 3
    if re.search(r"\b(elif|except|None|True|False|self\.)\b", text):
        scores["python"] += 3
    if re.search(r"^\s*(from\s+[\w.]+\s+import|import\s+\w+)", text, re.M):
        scores["python"] += 2
    if re.search(r"^[ \t]*print\s*\(", text, re.M):
        scores["python"] += 3
    elif re.search(r"\b(range|len|enumerate)\s*\(", text):
        scores["python"] += 2

    # TypeScript / TSX / JavaScript
    if re.search(r"</[\w.-]+\s*>|<[a-zA-Z][^<>\n]*/>", text) and re.search(
        r"\b(const|function|import|export)\b", text
    ):
        scores["tsx"] += 15
    if re.search(r"\b(interface|type)\s+[A-Z]\w*\s*[={]", text):
        scores["typescript"] += 5
    if re.search(r"\bfunction\s+\w+<[^<>\n]+>\s*\(", text):
        scores["typescript"] += 6
    if re.search(r":\s*(string|number|boolean|unknown|void|Record<|Array<)\b", text):
        scores["typescript"] += 4
    if re.search(
        r"\bconstructor\s*\(\s*(?:private|public|protected|readonly)\s|\)\s*:\s*Promise<"
        r"|\b(?:private|public|protected)\s+readonly\s+\w+\s*[:=]",
        text,
    ):
        scores["typescript"] += 5
    # A function declared with its return type first (`void main() {`, `List<int> f(...) {`)
    # never occurs in JavaScript or TypeScript, so `var` and `=>` there belong to Dart,
    # C#, Java or C and must not count for JavaScript.
    typed_declaration = re.search(
        r"^\s*(?:(?:public|private|protected|internal|static|final|override|async)\s+)*"
        r"(?:void|int|bool|double|float|char|long|String|string|[A-Z]\w*<[^>\n]*>)"
        r"\s+\w+\s*\([^)\n]*\)\s*(?:async\s*)?\{",
        text,
        re.M,
    )
    if not typed_declaration and re.search(r"\b(const|let|var)\s+\w+\s*=", text):
        scores["javascript"] += 3
        scores["typescript"] += 2
    # Only an arrow after a parameter list or a name counts: PHP and Perl use `=>` in arrays.
    if not typed_declaration and re.search(
        r"(?:\)|\b[A-Za-z_$][\w$]*)\s*=>|console\.log|document\.|export\s+(default|const|function)",
        text,
    ):
        scores["javascript"] += 4
        scores["typescript"] += 3
    if re.search(r"\$\(\s*(?:document|window|this|['\"])", text):
        scores["javascript"] += 6
    if re.search(r"\bfunction\s+\w+\s*\(", text):
        scores["javascript"] += 4

    # Kotlin / Swift / Dart / Scala
    if re.search(r"\bfun\s+\w+\s*\(|\bval\s+\w+\s*[:=]|\bdata\s+class\b", text):
        scores["kotlin"] += 6
    if re.search(
        r"\b(?:listOf|mutableListOf|mapOf|mutableMapOf|setOf|emptyList|arrayOf)\(|\bit\.\w+"
        r"|\bwhen\s*(?:\([^)\n]*\))?\s*\{|\b(?:suspend|override|private|internal)\s+fun\b"
        r"|\bfun\s+main\s*\(",
        text,
    ):
        scores["kotlin"] += 5
    if re.search(
        r"\bfunc\s+\w+\s*\(.*\)\s*->|\bguard\s+let\b|\bimport\s+(SwiftUI|Foundation)\b",
        text,
    ):
        scores["swift"] += 6
    if re.search(
        r"\bif\s+let\s+\w+\s*=|\bprotocol\s+\w+\s*(?::\s*\w+\s*)?\{"
        r"|\b(?:struct|enum|extension)\s+\w+\s*:\s*[A-Z]\w*(?:\s*,\s*[A-Z]\w*)*[ \t]*\{"
        r"|\bvar\s+\w+\s*:\s*[A-Z]\w*\??[ \t]*\{|\{\s*\$0\b|@(?:State|Published|Binding)\b"
        r"|\\\([a-z_]\w*(?:\.\w+)*\)",
        text,
    ):
        scores["swift"] += 6
    if re.search(r"\bWidget\s+build\s*\(|\bStatelessWidget\b|\bvoid\s+main\s*\(\)\s*=>", text):
        scores["dart"] += 6
    if re.search(r"\bfinal\s+\w+\s*=", text):
        scores["dart"] += 6
    if re.search(r"^\s*(?:Future<void>|void)\s+main\s*\(\s*\)", text, re.M):
        scores["dart"] += 4
    if re.search(r"^\s*import\s+['\"](?:dart|package):", text, re.M):
        scores["dart"] += 10
    if re.search(
        r"@override\b|\bFuture<\w+>\s+\w+\s*\(|\brequired\s+this\.|\bsuper\.key\b|<\w+>\[\]"
        r"|^\s*[A-Z]\w*\(this\.\w+[,)][^\n]*;\s*$",
        text,
        re.M,
    ):
        scores["dart"] += 6
    if re.search(r"\bobject\s+\w+\s+extends\b|\bcase\s+class\b|\bdef\s+\w+.*:\s*\w+\s*=", text):
        scores["scala"] += 6
    if re.search(r"\bobject\s+\w+\s*\{", text) and re.search(r"\bdef\s+\w+", text):
        scores["scala"] += 8
    if re.search(
        r"\boverride\s+def\b|(?<![\w%$])s\"[^\"\n]*\$\{?\w|(?<![\w%$])f\"[^\"\n]*\$\w+%"
        r"|\bcase\s+(?:\w+\s*:\s*[A-Z]\w*|_|\([^()\n]*\)|[A-Z]\w*\([^()\n]*\))\s*=>"
        r"|^\s*case\s+\w+\s+extends\b|\bfor\s*\(?\s*\w+\s*<-",
        text,
        re.M,
    ):
        scores["scala"] += 6
    if re.search(
        r"\b(?:val|var)\s+\w+\s*:\s*[A-Z]\w*\["
        r"|\bdef\s+\w+(?:\[[^\]\n]*\])?(?:\([^)\n]*\))*\s*:\s*[A-Z]\w*(?:\[[^\]\n]*\])?\s*=",
        text,
    ):
        scores["scala"] += 4

    # Java / C#
    if re.search(r"\bpublic\s+(static\s+)?(class|void|int|String)\b|System\.out\.", text):
        scores["java"] += 6
    if re.search(r"^\s*(?:import\s+javax?\.[\w.*]+|package\s+[a-z]\w*(?:\.\w+)+)\s*;", text, re.M):
        scores["java"] += 8
    if re.search(
        r"@Override\b|\.stream\(\)|\bCollectors\.|\b(?:ArrayList|LinkedList)<"
        r"|@(?:Get|Post|Put|Delete|Patch|Request)Mapping\b"
        r"|@(?:RestController|Autowired|Service|Component|Entity)\b"
        r"|\bsealed\s+interface\b|\bString\[\]\s+\w+|\bthrows\s+[A-Z]\w*",
        text,
    ):
        scores["java"] += 6
    if re.search(r"\busing\s+System\b|Console\.Write|\bnamespace\s+[\w.]+", text):
        scores["csharp"] += 6
    if re.search(r"^\s*using\s+(?:static\s+)?[A-Z][\w.]*\s*;", text, re.M):
        scores["csharp"] += 6
    # C# shares `var`, `=>`, `async` and generics with JavaScript and Java, so it needs
    # its own idioms: properties, Task, LINQ over lambdas, foreach..in, yield return.
    if re.search(
        r"\{\s*get;\s*(?:(?:private\s+|protected\s+)?(?:set|init);\s*)?\}"
        r"|\basync\s+Task\b|\bTask(?:<|\.(?:WhenAll|WhenAny|Run|Delay|FromResult)\b)"
        r"|\b(?:IEnumerable|IQueryable|IList|IReadOnlyList|ILogger|IActionResult|Dictionary)<"
        r"|\.(?:Where|Select|SelectMany|FirstOrDefault|SingleOrDefault|OrderBy|OrderByDescending"
        r"|GroupBy|Any|All|Sum|Count|ToList|ToArray|ToDictionary)\(\s*(?:async\s+)?\(?[\w\s,]*\)?\s*=>"
        r"|\bforeach\s*\(\s*(?:var|string|int|[A-Z]\w*(?:<[^>\n]*>)?)\s+[\w(),\s]*?\bin\b"
        r"|\byield\s+return\b",
        text,
    ):
        scores["csharp"] += 8
    if scores["csharp"] and re.search(
        r"(?<![\w\"])\$@?\"[^\"\n]*\{|\(\s*(?:string|decimal)\s+[a-z_]\w*\s*[,)]"
        r"|\bDateTime\.(?:Now|UtcNow|Today|Parse)\b|\bnew\[\]\s*\{",
        text,
    ):
        scores["csharp"] += 4

    # C / C++
    if re.search(r"#include\s*<(iostream|vector|string|algorithm|memory)>|\bstd::", text):
        scores["cpp"] += 6
    elif re.search(r"#include\s*<[\w./]+>|\bprintf\s*\(|\bmalloc\s*\(", text):
        scores["c"] += 5
    if re.search(
        r"\btemplate\s*<|\bnullptr\b|^\s*(?:public|private|protected):\s*$|\bconst\s+auto\b",
        text,
        re.M,
    ):
        scores["cpp"] += 6
    if re.search(r"\bvoid\s+\w+\s*\(\s*void\s*\)|\btypedef\s+struct\b", text):
        scores["c"] += 5
    if re.search(
        r"\b(?:void|char|int|long|unsigned|float|double|u?int(?:8|16|32|64)_t|size_t"
        r"|struct\s+\w+)\s*\*+\s*\w+",
        text,
    ):
        scores["c"] += 4

    # Functional: Haskell / Clojure / Elixir
    if re.search(r"^\s*\w+\s*::\s*[\w\s\[\]()]+->|\bmodule\s+[A-Z]\w*\s+where\b", text, re.M):
        scores["haskell"] += 7
    if re.search(
        r"\bderiving\b|^\s*import\s+qualified\b|\bputStrLn\b|\bmapM_\b|^\w+\s+::\s+[A-Z]",
        text,
        re.M,
    ):
        scores["haskell"] += 4
    if re.search(r"\(\s*(defn|defmacro|ns|let)\s+[\w-]+", text):
        scores["clojure"] += 7
    if re.search(r"\((?:->>?|doseq|defn-?|recur|lazy-seq|into|reduce|println)\s", text):
        scores["clojure"] += 5
    if re.search(r"\bdefmodule\s+[A-Z][\w.]*\s+do\b", text):
        scores["elixir"] += 8
    if re.search(r"^\s*defp?\s+\w+[^\n]*\bdo\s*$|\{:(?:ok|error|noreply|reply|stop)\b", text, re.M):
        scores["elixir"] += 6
    if re.search(
        r"%\{[^}\n]*=>|%\{\s*\w+:|^\s*case\s+[^\n]+\s+do\s*$|\bfn\s+[\w,\s]*->", text, re.M
    ):
        scores["elixir"] += 4
    # R 4.1+ shares the `|>` pipe with Elixir, so it is only a weak hint.
    if "|>" in text:
        scores["elixir"] += 3

    # Ruby / PHP / Lua / Perl
    if re.search(r"\bputs\s+|\bdo\s*\|[\w,\s]+\||\bend\b", text) and "def " in text:
        scores["ruby"] += 6
    elif re.search(r"""^[ \t]*puts[ \t]+["']""", text, re.M):
        scores["ruby"] += 3
    if re.search(
        r"\bdo\s*\|[\w,\s*]+\||\{\s*\|[\w,\s*]+\|\s|^\s*require(?:_relative)?\s+['\"][\w/.-]+['\"]\s*$"
        r"|\battr_(?:reader|writer|accessor)\b",
        text,
        re.M,
    ):
        scores["ruby"] += 6
    if re.search(r"\$[a-zA-Z_]\w*\s*=|\bfunction\s+\w+\s*\(\$", text):
        scores["php"] += 6
    if re.search(
        r"\$this->|\bforeach\s*\(\s*\$\w+\s+as\s+\$|\bfunction\s+\w+\s*\([^)\n]*\$\w+"
        r"|\bPHP_EOL\b|\$\w+\[['\"]\w+['\"]\]",
        text,
    ):
        scores["php"] += 6
    # Lua: `local x = ...`, `if ... then` closed by a bare `end`, method definitions.
    if re.search(r"\blocal\s+function\s+\w+|\blocal\s+\w+(?:\s*,\s*\w+)*\s+=\s", text):
        scores["lua"] += 6
    if re.search(r"^\s*(?:if|elseif)\b[^\n]*\bthen\s*$", text, re.M) and re.search(
        r"^\s*end\s*$", text, re.M
    ):
        scores["lua"] += 6
    if re.search(
        r"\bfunction\s+\w+[.:]\w+\s*\(|\bsetmetatable\s*\(|\bi?pairs\s*\(|\.\.\s*[\"']|[\"']\s*\.\.\s",
        text,
    ):
        scores["lua"] += 6
    if re.search(r"\bmy\s+\$\w+\s*=|\buse\s+strict\s*;", text):
        scores["perl"] += 8
    if re.search(r"\bsub\s+\w+\s*\{|\bmy\s+[@%]\w+|\bforeach\s+my\b|\bchomp\b|@_\b", text):
        scores["perl"] += 6

    # SQL / R / Julia
    # Upper-case keywords are a strong signal. Lower-case ones must start a line and look
    # like a statement, so prose such as "select a vendor from the list" stays prose.
    sql_statement = re.search(
        r"\b(SELECT|INSERT\s+INTO|UPDATE|CREATE\s+TABLE|DELETE\s+FROM)\b", text
    )
    lower_statement = re.search(
        r"^\s*(select|insert\s+into|update|create\s+table|delete\s+from)\b", text, re.M | re.I
    )
    if sql_statement and re.search(r"\b(FROM|VALUES|SET|WHERE)\b", text[sql_statement.end():]):
        scores["sql"] += 6
    elif (
        lower_statement
        and re.search(r"\b(from|values|set)\b", text[lower_statement.end():], re.I)
        and re.search(r";\s*$|[=*]", text, re.M)
    ):
        scores["sql"] += 6
    elif re.match(r"(?i)^SELECT\s+\S[^;\r\n]*;\s*$", stripped):
        scores["sql"] += 4
    if re.search(r"\bCREATE\s+(?:TABLE|INDEX|VIEW)\b|\bPRIMARY\s+KEY\b|\b(?:LEFT|INNER)\s+JOIN\b"
                 r"|\bGROUP\s+BY\b|\bORDER\s+BY\b", text):
        scores["sql"] += 4
    if re.search(r"\b\w+\s*<-\s*(function|c\(|read\.|ggplot)", text):
        scores["r"] += 6
    if re.search(r"%>%|%in%|\blibrary\(\w+\)", text):
        scores["r"] += 6
    if re.search(r"^\s*[\w.]+\s*<-\s*\S", text, re.M):
        scores["r"] += 3
    if re.search(r"^\s*function\s+\w+!?\([^\n]*\)\s*$", text, re.M) and re.search(
        r"^\s*end\s*$", text, re.M
    ) and re.search(r"::\w|\b[A-Z]\w*\[\]|\b\w+!\(", text):
        scores["julia"] += 8

    # Shell / PowerShell / HCL
    if re.search(
        r"\$(?:env:|PSVersionTable|true|false)\b|\b(?:Get|Set|Write|Where|Sort|ForEach)-[A-Z]\w*\b",
        text,
        re.I,
    ):
        scores["powershell"] += 8
    if re.search(
        r"\bparam\s*\(|\[(?:string|int|switch|bool|CmdletBinding\(\)|pscustomobject|PSCustomObject)\]"
        r"|\$_\.\w|\$\(\$\w",
        text,
    ):
        scores["powershell"] += 6
    # `fi` and `done` count only as statements, never as words inside prose.
    if re.search(
        r"\bif\s+\[\s|(?:^|;)\s*(?:fi|done)\b|\becho\s+\$|^[ \t]*echo[ \t]+\S", text, re.M
    ):
        scores["bash"] += 5
    if re.search(
        r";\s*(?:then|do)\s*$|^\s*(?:esac|;;)\s*$|\[\[\s|\$\{\w+(?::-|:=|##?|%%?|/)"
        r"|>&2|2>&1|2>/dev/null|^\s*set\s+-[euxo]+\b|^\s*case\s+\S+\s+in\s*$",
        text,
        re.M,
    ):
        scores["bash"] += 6
    if re.search(r'^\s*(resource|variable|provider|module)\s+"[\w-]+"', text, re.M):
        scores["hcl"] += 7
    if re.search(r"^\s*(?:locals|terraform)\s*\{", text, re.M):
        scores["hcl"] += 8

    # Fortran / COBOL
    if re.search(r"^\s*(PROGRAM|SUBROUTINE|IMPLICIT\s+NONE)\b", text, re.M | re.I):
        scores["fortran"] += 7
    if re.search(
        r"\bend[ \t]+(?:program|subroutine|function|module|do|if)\b"
        r"|\bintent\s*\(\s*(?:in|out|inout)\s*\)|\bprint\s*\*\s*,",
        text,
        re.I,
    ):
        scores["fortran"] += 5
    if re.search(r"\b(IDENTIFICATION\s+DIVISION|PROCEDURE\s+DIVISION)\b", text, re.I):
        scores["cobol"] += 8
    # COBOL fragments without division headers: PIC clauses, END-verbs, STOP RUN.
    if re.search(
        r"\bPIC(?:TURE)?\s+S?[9XA]|\bEND-(?:PERFORM|IF|READ|EVALUATE|WRITE)\b|\bSTOP\s+RUN\b"
        r"|\bWORKING-STORAGE\s+SECTION\b",
        text,
    ):
        scores["cobol"] += 8

    # ABAP: every block closes with an END-word and a period, and ABAP SQL looks like SQL.
    if re.search(r"^\s*REPORT\s+\w+\s*\.|^\s*CLASS\s+\w+\s+(?:DEFINITION|IMPLEMENTATION)\b",
                 text, re.M | re.I):
        scores["abap"] += 9
    if re.search(
        r"\bEND(?:LOOP|METHOD|CLASS|FORM|SELECT|IF|DO|CASE|WHILE|TRY|FUNCTION)\s*\.", text, re.I
    ):
        scores["abap"] += 8
    if re.search(
        r"\bTYPE\s+(?:REF\s+TO|TABLE\s+OF|STANDARD\s+TABLE)\b|\bLOOP\s+AT\s+\w+"
        r"|\bDATA\s*\(\s*\w+\s*\)|^\s*DATA\s*:?\s+\w+\s+TYPE\b|\bINTO\s+TABLE\s+@",
        text,
        re.M | re.I,
    ):
        scores["abap"] += 6

    # HTML fragments without a doctype
    html_closing = set(
        re.findall(
            r"</(html|head|body|main|header|footer|nav|section|article|aside|div|span|p|a|ul|ol"
            r"|li|form|label|button|select|option|textarea|table|thead|tbody|tr|td|th|h[1-6]"
            r"|script|style|title|strong|em|template)\s*>",
            text,
            re.I,
        )
    )
    if len(html_closing) >= 2:
        scores["html"] += 6
    if html_closing and stripped.startswith("<"):
        scores["html"] += 4

    # CSS / YAML / TOML / INI / Markdown
    if re.search(r"(?<![\w-])[.#a-zA-Z][\w-]*\s*\{\s*[\w-]+\s*:\s*[^;{}\r\n]+[;}]", text):
        scores["css"] += 4
    if re.search(r"^\s*\$[\w-]+\s*:[^\n;]+;", text, re.M):
        scores["scss"] += 8
    if "{" in text and re.search(
        r"^\s*@(?:use|forward|mixin|include|extend|each|function|return)\b|#\{\$|&(?:__|--)\w",
        text,
        re.M,
    ):
        scores["scss"] += 8
    if re.search(r"^\s*\[[\w.-]+\]\s*$", text, re.M) and "=" in text:
        scores["toml"] += 4
        # A table plus a typed TOML value distinguishes common TOML from plain INI.
        if re.search(r"""^\s*[\w.-]+\s*=\s*["'\[]""", text, re.M):
            try:
                tomllib.loads(text)
            except (ValueError, RecursionError):
                pass
            else:
                scores["toml"] += 3
    if md_heading and re.search(r"^\s*(?:[-*]|\d+\.)\s+\S+", text, re.M):
        scores["markdown"] += 4
    if md_heading and re.search(r"^\s*\|?\s*:?-{3,}:?\s*\|", text, re.M):
        scores["markdown"] += 4

    nonblank = [
        ln.strip()
        for ln in text.splitlines()
        if ln.strip() and not ln.strip().startswith(("#", ";"))
    ]
    if nonblank:
        kv_lines = sum(1 for ln in nonblank if re.match(r"^[A-Za-z0-9_.-]+\s*=\s*[^=]+$", ln))
        if kv_lines >= max(2, int(len(nonblank) * 0.7)):
            scores["ini"] += 5
        yaml_lines = sum(1 for ln in nonblank if re.match(r"^(?:-\s+)?[\w.-]+\s*:(?:\s|$)", ln))
        if yaml_lines >= max(2, int(len(nonblank) * 0.75)) and ";" not in text and "{" not in text:
            scores["yaml"] += 4

    best_lang, best_score = max(scores.items(), key=lambda item: item[1])
    if best_score >= 3:
        return best_lang

    # Prose has many words and almost no code punctuation; Pygments would still guess
    # a language for it (an "import" in a sentence reads as Python).
    words = len(re.findall(r"[A-Za-z]{2,}", stripped))
    symbols = len(re.findall(r"[{}\[\]();=<>$@\\|]", stripped))
    if words >= 12 and symbols * 40 < words:
        return "text"

    # Fallback to Pygments lexer guessing on medium snippets when available.
    if len(stripped) >= 24:
        try:
            lexer = guess_lexer(text[:4000])
            for alias in getattr(lexer, "aliases", ()):
                mapped = _PYGMENTS_ALIAS_MAP.get(alias.lower())
                if mapped:
                    return mapped
        except Exception:
            pass

    return "text"


def _role_priority(role: str) -> int:
    return {
        "code": 0,
        "import": 1,
        "return": 2,
        "branch": 3,
        "loop": 4,
        "error_handler": 5,
        "definition": 6,
        "syntax_error": 7,
    }.get(role, 0)


def _count_parameters(node) -> int:
    for child in node.children:
        if child.type in _PARAM_LIST_NODES:
            return sum(1 for sub in child.named_children if sub.type != "comment")
    return 0


def parse_ast(source_utf8: bytes, language: str, line_count: int) -> AstSummary:
    """Parse source code iteratively with tree-sitter and compute Cognitive Complexity."""
    ts_name = _TS_PARSER_MAP.get(language)
    if ts_name is None or line_count == 0:
        quality_source, comments = (
            _abap_quality_source(source_utf8) if language == "abap" else (None, ())
        )
        return AstSummary(
            language=language,
            parser="heuristic",
            total_cognitive=0,
            error_count=0,
            error_lines=(),
            function_count=0,
            loop_count=0,
            branch_count=0,
            max_function_lines=0,
            max_parameters=0,
            per_line=tuple(AstLineInfo() for _ in range(line_count)),
            quality_source=quality_source,
            comments=comments,
        )

    tree = Parser(_cached_language(ts_name)).parse(source_utf8)
    quality_source = bytearray(source_utf8)
    uncommented = bytearray(source_utf8)
    comments = []

    roles = ["code"] * line_count
    depths = [0] * line_count
    cognitive = [0] * line_count
    has_error = [False] * line_count

    error_count = 0
    function_count = 0
    loop_count = 0
    branch_count = 0
    max_function_lines = 0
    max_parameters = 0

    def set_role(idx: int, role: str) -> None:
        if 0 <= idx < line_count and _role_priority(role) >= _role_priority(roles[idx]):
            roles[idx] = role

    # Explicit stack avoids Python RecursionError on arbitrarily deep ASTs.
    stack: list[tuple[object, int, str | None]] = [(tree.root_node, 0, None)]
    while stack:
        node, nesting, last_bool_op = stack.pop()
        ntype = node.type
        row = node.start_point[0]
        if 0 <= row < line_count:
            depths[row] = max(depths[row], nesting)

        if ntype == "ERROR" or node.is_missing:
            error_count += 1
            if 0 <= row < line_count:
                has_error[row] = True
                set_role(row, "syntax_error")
            continue

        next_nesting = nesting
        next_bool_op = last_bool_op

        if ntype in _COMMENT_NODES:
            start, stop = node.start_byte, node.end_byte
            comments.append(source_utf8[start:stop].decode("utf-8"))
            masked = source_utf8[start:stop].translate(_MASK_LITERAL)
            quality_source[start:stop] = uncommented[start:stop] = masked
            continue
        elif ntype in _LITERAL_NODES:
            start = node.start_byte
            for child in node.named_children:
                if child.type in _INTERPOLATION_NODES:
                    stop = child.start_byte
                    quality_source[start:stop] = quality_source[start:stop].translate(_MASK_LITERAL)
                    start = child.end_byte
            stop = node.end_byte
            quality_source[start:stop] = quality_source[start:stop].translate(_MASK_LITERAL)
        if ntype == "for_statement":
            body = node.child_by_field_name("body")
            if body is not None:
                start, stop = node.start_byte, body.start_byte
                quality_source[start:stop] = quality_source[start:stop].replace(b";", b" ")

        if ntype in _DEF_NODES:
            function_count += 1
            set_role(row, "definition")
            span_lines = max(1, node.end_point[0] - node.start_point[0] + 1)
            if span_lines > max_function_lines:
                max_function_lines = span_lines
            params = _count_parameters(node)
            if params > max_parameters:
                max_parameters = params
            if ntype in ("lambda", "arrow_function", "closure_expression", "func_literal"):
                next_nesting += 1
        elif ntype in _LOOP_NODES:
            loop_count += 1
            set_role(row, "loop")
            if 0 <= row < line_count:
                cognitive[row] += 1 + nesting
            next_nesting += 1
        elif ntype in _BRANCH_NODES:
            branch_count += 1
            set_role(row, "branch")
            if 0 <= row < line_count:
                cognitive[row] += 1 + nesting
            next_nesting += 1
        elif ntype in _CONTINUATION_NODES:
            set_role(row, "branch")
            if 0 <= row < line_count:
                cognitive[row] += 1
        elif ntype in _CATCH_NODES:
            set_role(row, "error_handler")
            if 0 <= row < line_count:
                cognitive[row] += 1 + nesting
            next_nesting += 1
        elif ntype in _RETURN_NODES:
            set_role(row, "return")
        elif ntype in _IMPORT_NODES:
            set_role(row, "import")
        elif ntype in ("boolean_operator", "binary_expression"):
            op_node = node.child_by_field_name("operator")
            if op_node is not None:
                op_text = source_utf8[op_node.start_byte : op_node.end_byte].decode(
                    "utf-8", errors="ignore"
                )
                if op_text in _BOOL_OPS:
                    if op_text != last_bool_op and 0 <= row < line_count:
                        cognitive[row] += 1
                    next_bool_op = op_text

        children = node.children
        for idx in range(len(children) - 1, -1, -1):
            stack.append((children[idx], next_nesting, next_bool_op))

    # A trailing comment (or a block comment followed by code) leaves code on
    # the row. Keep string literals here, even when they are the only code.
    uncommented_lines = uncommented.split(b"\n")
    per_line = tuple(
        AstLineInfo(
            role=roles[i] if uncommented_lines[i].strip() else "comment",
            depth=depths[i],
            cognitive=cognitive[i],
            has_error=has_error[i],
        )
        for i in range(line_count)
    )
    error_lines = tuple(i + 1 for i, flag in enumerate(has_error) if flag)
    return AstSummary(
        language=language,
        parser="tree-sitter",
        total_cognitive=sum(cognitive),
        error_count=error_count,
        error_lines=error_lines,
        function_count=function_count,
        loop_count=loop_count,
        branch_count=branch_count,
        max_function_lines=max_function_lines,
        max_parameters=max_parameters,
        per_line=per_line,
        quality_source=bytes(quality_source),
        comments=tuple(comments),
    )
