"""Turn an :class:`~codemusic.core.analyze.Analysis` into a playful one-line code verdict.

The verdict is a shareable joke about the *code*, never about the person who wrote
it.  It is derived only from the analysis: the quality band, the dominant penalty,
the language and the size of the input.  The variant inside a band is picked from
the input's sha256, so the same code always gets the same verdict.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .analyze import Analysis

# Quality scores below this are a tangle of several problems at once.
SPAGHETTI_BELOW = 0.40
# Scores at or above this, with no penalty over its threshold, count as clean.
CLEAN_FROM = 0.90
# A clean input with this many non-blank lines or fewer is a "one-liner".
ONE_LINER_MAX_LINES = 3
DATA_LANGUAGES = frozenset({"json", "yaml", "toml", "ini"})

MAX_TITLE_WORDS = 4
MAX_LINE_CHARS = 90

# code -> ((title, line), ...).  Every band has at least three variants.
VERDICTS: dict[str, tuple[tuple[str, str], ...]] = {
    "prose": (
        ("Spoken Word Session", "No code detected, so the words took the stage and kept the beat."),
        ("Poetry Night Remix", "Pure prose: no bugs to judge, only a cadence to groove to."),
        ("Liner Notes Edition", "Text detected. The quality meter took the night off."),
        ("Unplugged Text Set", "Nothing to compile here, just sentences humming in four-four."),
    ),
    "syntax_chaos": (
        (
            "Free Jazz Breakdown",
            "The parser walked out mid-solo. Some brackets still need partners.",
        ),
        ("Unclosed Bracket Blues", "A bracket opened in verse one and never came home."),
        (
            "Compiler Scream Session",
            "This one speaks fluent syntax error; the compiler is taking notes.",
        ),
        ("Parser Panic Rave", "The parser hit the dance floor and tripped over a missing token."),
    ),
    "spaghetti": (
        ("Spaghetti Overture", "Every path leads somewhere else. Al dente, but hard to follow."),
        (
            "Tangled Cable Symphony",
            "Like a stage after the gig: everything is plugged into everything.",
        ),
        ("Bowl of Linguine", "The logic is twirled so tight the fork got stuck halfway through."),
        ("Chaos Theory Suite", "A butterfly flapped in one function and the whole mix fell apart."),
    ),
    "deep_nesting": (
        (
            "Box-in-a-Box Symphony",
            "An if inside a for inside an if; the indent needs its own postcode.",
        ),
        (
            "Staircase to Nowhere",
            "Each block steps deeper; the closing braces need a rope to climb out.",
        ),
        ("Inception Mixtape", "A loop within a dream within a loop. Kick the indent to wake up."),
        (
            "Rabbit Hole Breakbeat",
            "Open one block, find another. The right margin is getting lonely.",
        ),
    ),
    "copy_paste": (
        ("Ctrl+V Remix", "The same riff again and again. Great for a chorus, less for a codebase."),
        ("Copy-Paste Loop", "Deja vu on every screen. A helper function would love this gig."),
        ("Echo Chamber Edit", "Lines repeat like a delay pedal stuck on infinite feedback."),
        ("Groundhog Day Groove", "This block has been here before. And before that. And again."),
    ),
    "cryptic_names": (
        ("Mystery Variables Club", "x, tmp and foo walk into a bar. Nobody knows what they hold."),
        (
            "Alphabet Soup Session",
            "Single letters everywhere; the next reader needs a decoder ring.",
        ),
        ("Secret Agent Names", "Variables on a need-to-know basis, and nobody needs to know."),
        ("Anonymous Ensemble", "The names are so cryptic the debugger asked for subtitles."),
    ),
    "code_smells": (
        (
            "Duct-Tape Ballad",
            "Held together by TODOs and hope. It plays, but do not touch the amp.",
        ),
        ("Something Smells Funky", "A faint aroma of quick fixes drifts across the mix."),
        (
            "Hotfix Hall of Fame",
            "Every shortcut here has a story, and most begin with 'just for now'.",
        ),
        ("Gaffer Tape Gig", "The show goes on, but a few cables are taped down with workarounds."),
    ),
    "long_lines": (
        ("Widescreen Epic", "Lines so long they need a horizontal scroll and an intermission."),
        ("Horizontal Scroll Opera", "Somewhere past column 120 the melody is still going strong."),
        ("Endless Runway Mix", "Some lines are still taking off long after the screen ran out."),
        (
            "Ultrawide Monitor Anthem",
            "Written for a 49-inch display; everyone else scrolls sideways.",
        ),
    ),
    "one_liner": (
        ("One-Hit Wonder", "Short, clean and catchy. No notes from the producer."),
        ("Haiku in Code", "A few lines, nothing wasted. The reviewer has nothing to add."),
        ("Perfect Little Jingle", "Tiny, tidy and over before anything could go wrong."),
    ),
    "config_calm": (
        ("Config Lullaby", "Keys and values in neat rows: the most peaceful set of the night."),
        ("Spreadsheet Serenade", "Structured data in perfect order. Calming, like a tidy drawer."),
        ("Key-Value Ambient", "Every key knows its value. Ambient music for well-behaved data."),
    ),
    "clean": (
        ("Studio Masterpiece", "Clean structure, honest names, steady rhythm. Ship it."),
        ("Code Review Speedrun", "The reviewer approved this in one pass and went for coffee."),
        (
            "Platinum Pull Request",
            "Tidy, readable and in tune. Linters will write songs about this.",
        ),
        ("Clean Room Session", "Not a stray bracket in sight. This mix is ready for radio."),
    ),
    "solid": (
        ("Decent Demo Tape", "Solid groove with a few rough edges. One more take and it shines."),
        (
            "Garage Band Gold",
            "It rocks, it mostly holds together, and a refactor would add polish.",
        ),
        ("Almost Platinum", "Nearly there. A little cleanup and this goes straight to the charts."),
        ("Weekend Project Jam", "Works, sounds fun, and has a couple of loose strings to tighten."),
    ),
}


@dataclass(frozen=True)
class CodeVerdict:
    """A short, shareable diagnosis of the submitted code."""

    code: str  # stable machine key, one of VERDICTS
    title: str  # 2-4 words
    line: str  # one witty sentence, at most MAX_LINE_CHARS characters

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "title": self.title, "line": self.line}


def verdict_band(analysis: Analysis) -> str:
    """Return the verdict code for an analysis, before any variant is picked."""
    if not analysis.quality_applicable:
        return "prose"
    q = analysis.quality
    if q.syntax_errors > 0 or q.syntax_penalty >= 0.15:
        return "syntax_chaos"
    if q.score < SPAGHETTI_BELOW:
        return "spaghetti"

    # Data files hold quoted keys, not identifiers, so naming says nothing about them.
    is_data = analysis.language in DATA_LANGUAGES
    # The penalty furthest over its reporting threshold names the verdict; ties keep
    # this order.  Thresholds match the ones that add a reason in analyze.py.
    candidates = (
        ("deep_nesting", q.nesting_penalty / 0.10),
        ("copy_paste", q.duplication_penalty / 0.08),
        ("cryptic_names", 0.0 if is_data else q.naming_penalty / 0.10),
        ("code_smells", q.smell_penalty / 0.10),
        ("long_lines", q.long_line_penalty / 0.08),
    )
    code, ratio = max(candidates, key=lambda item: item[1])
    if ratio >= 1.0:
        return code

    if is_data:
        return "config_calm"
    if q.score < CLEAN_FROM:
        return "solid"
    if analysis.nonblank_lines <= ONE_LINER_MAX_LINES:
        return "one_liner"
    return "clean"


def code_verdict(analysis: Analysis) -> CodeVerdict:
    """Pick the verdict for an analysis; the input's sha256 chooses the variant."""
    code = verdict_band(analysis)
    variants = VERDICTS[code]
    pick = hashlib.sha256(b"verdict:" + analysis.music_digest).digest()
    title, line = variants[int.from_bytes(pick[:4], "big") % len(variants)]
    return CodeVerdict(code=code, title=title, line=line)
