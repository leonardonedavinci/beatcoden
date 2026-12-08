"""Turn an :class:`~codemusic.analyze.Analysis` into a multi-genre arrangement.

The output is a :class:`Song`: plain data describing what plays when, in
16th-note steps.  It contains no audio, so it is cheap to build and easy to
inspect or test.  ``render`` turns it into 44.1 kHz studio sound, and ``midi``
exports it to standard SMF MIDI.
"""

from __future__ import annotations

import random
import zlib
from collections.abc import Sequence
from dataclasses import dataclass

from .analyze import BLANK, COMMENT, KEYWORD, Analysis
from .verdict import code_verdict

STEPS = 16  # 16th notes per bar
BLOCK = 8  # bars per arrangement block in long tracks
MIN_BARS = 4
MAX_BARS = 40
TAIL_SECONDS = 2.0

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

# (name, semitones)
SCALES = (
    ("minor", (0, 2, 3, 5, 7, 8, 10)),
    ("phrygian", (0, 1, 3, 5, 7, 8, 10)),
    ("dorian", (0, 2, 3, 5, 7, 9, 10)),
    ("harmonic minor", (0, 2, 3, 5, 7, 8, 11)),
    ("mixolydian", (0, 2, 4, 5, 7, 9, 10)),
    ("lydian", (0, 2, 4, 6, 7, 9, 11)),
)

# Language -> (genre_label, sound_kit, min_bpm, bpm_span, weights_for_6_scales)
# Scale index order: (minor, phrygian, dorian, harmonic_minor, mixolydian, lydian)
GENRE_PROFILES: dict[str, tuple[str, str, int, int, tuple[int, int, int, int, int, int]]] = {
    # ChillSynth / Lo-Fi Beats
    "python": ("ChillSynth / Lo-Fi Beats", "lofi", 92, 10, (3, 0, 4, 0, 2, 1)),
    "markdown": ("Vapor-Chill / Lo-Fi", "lofi", 90, 10, (2, 0, 4, 0, 2, 2)),
    # French House / Nu-Disco / Italo-Disco
    "javascript": ("French House / Nu-Disco", "house", 120, 7, (2, 0, 4, 0, 4, 0)),
    "php": ("Italo-Disco / Retro Pop", "house", 118, 8, (3, 0, 3, 0, 4, 0)),
    "css": ("Nu-Disco / Synth-Pop", "house", 118, 8, (2, 0, 4, 0, 4, 0)),
    # Melodic Techno / Minimal Motorik
    "typescript": ("Melodic Techno", "techno", 124, 7, (4, 1, 3, 1, 0, 0)),
    "tsx": ("Melodic Techno", "techno", 124, 7, (3, 1, 4, 1, 0, 0)),
    "go": ("Minimal Techno / Motorik", "techno", 122, 7, (3, 1, 4, 0, 1, 0)),
    # Cyberpunk Industrial / DarkSynth / 80s Electro
    "rust": ("Cyberpunk / Industrial DarkSynth", "industrial", 112, 10, (2, 4, 0, 4, 0, 0)),
    "c": ("80s Kraftwerk Electro", "electro", 116, 8, (4, 2, 2, 2, 0, 0)),
    "zig": ("Industrial Electro", "industrial", 118, 10, (2, 4, 1, 3, 0, 0)),
    "solidity": ("Crypto Industrial / DarkSynth", "industrial", 114, 8, (2, 4, 1, 3, 0, 0)),
    # Cinematic Orchestral / Symphonic Prog
    "java": ("Cinematic Orchestral Synth", "cinematic", 108, 10, (4, 0, 3, 2, 0, 1)),
    "cpp": ("Symphonic Prog-Synth", "cinematic", 132, 10, (3, 2, 1, 4, 0, 0)),
    "scala": ("Symphonic Synth", "cinematic", 118, 10, (3, 0, 3, 2, 0, 2)),
    # Outrun / Classic Synthwave / Retro Sci-Fi / 16-bit Indie
    "csharp": ("Outrun / Classic Synthwave", "synthwave", 116, 8, (4, 0, 3, 1, 2, 0)),
    "lua": ("16-bit Indie Synthwave", "synthwave", 115, 10, (3, 0, 4, 0, 2, 1)),
    "fortran": ("Retro Sci-Fi / Cosmic Synth", "synthwave", 112, 10, (3, 1, 3, 2, 0, 1)),
    "scss": ("Nu-Disco / Synthwave", "synthwave", 116, 8, (3, 0, 4, 0, 2, 1)),
    # Future Garage / IDM Plucked Counterpoint
    "kotlin": ("Future Garage", "pluck_garage", 118, 8, (2, 0, 4, 0, 2, 2)),
    "swift": ("Future Garage / Pop-Synth", "pluck_garage", 118, 8, (2, 0, 4, 0, 2, 2)),
    "dart": ("Future Garage", "pluck_garage", 120, 8, (2, 0, 4, 0, 2, 2)),
    "haskell": ("IDM / Harp Pluck", "idm_pluck", 116, 10, (3, 0, 4, 2, 0, 1)),
    "clojure": ("IDM / Polyphonic Pluck", "idm_pluck", 114, 10, (2, 0, 4, 1, 2, 1)),
    "elixir": ("IDM / Crystal Pluck", "idm_pluck", 118, 10, (2, 0, 4, 0, 2, 2)),
    # Japanese Jazz-Hop / City Pop
    "ruby": ("Japanese Jazz-Hop / City Pop", "jazzhop", 88, 9, (1, 0, 5, 0, 3, 1)),
    # Liquid Drum & Bass / Breakbeat
    "bash": ("Liquid Drum & Bass", "dnb", 164, 8, (4, 1, 4, 0, 0, 1)),
    "powershell": ("Tech Breakbeat / DnB", "dnb", 162, 8, (4, 2, 3, 1, 0, 0)),
    "dockerfile": ("Liquid Drum & Bass", "dnb", 164, 8, (3, 1, 4, 0, 0, 2)),
    "hcl": ("Atmospheric Drum & Bass", "dnb", 162, 8, (3, 0, 4, 0, 0, 3)),
    "perl": ("90s Acid Breakbeat", "dnb", 156, 8, (4, 2, 3, 1, 0, 0)),
    # 8-bit Chiptune / Demoscene
    "asm": ("8-bit Chiptune / Demoscene", "chiptune", 132, 10, (4, 2, 2, 3, 0, 0)),
    "cobol": ("8-bit Mainframe Chiptune", "chiptune", 126, 8, (4, 1, 3, 1, 1, 0)),
    # Berlin School Ambient / Glacial Synth
    "sql": ("Berlin School Ambient / Data Arp", "ambient", 98, 10, (2, 0, 3, 0, 1, 4)),
    "r": ("Generative Ambient Arp", "ambient", 96, 10, (2, 0, 3, 0, 1, 4)),
    "julia": ("Cosmic Data Arp", "ambient", 100, 10, (2, 0, 3, 0, 1, 4)),
    "html": ("Ambient Pulse", "ambient", 94, 8, (2, 0, 4, 0, 1, 3)),
    "json": ("Minimal Data Ambient", "ambient", 96, 8, (2, 0, 4, 0, 1, 3)),
    "yaml": ("Minimal Data Ambient", "ambient", 94, 8, (2, 0, 4, 0, 1, 3)),
    "toml": ("Minimal Data Ambient", "ambient", 94, 8, (2, 0, 4, 0, 1, 3)),
    "ini": ("Minimal Dub / Ambient", "ambient", 98, 8, (3, 0, 4, 0, 1, 2)),
}
DEFAULT_GENRE = ("Melodic Techno", "techno", 124, 8, (4, 2, 3, 1, 0, 0))

PROGRESSIONS = {
    "minor": ((0, 0, 5, 6), (0, 5, 2, 6), (0, 3, 5, 4), (0, 6, 5, 6), (0, 0, 3, 6), (0, 2, 6, 3)),
    "phrygian": ((0, 0, 1, 0), (0, 1, 6, 0), (0, 5, 1, 0), (0, 0, 6, 1), (0, 3, 1, 0)),
    "dorian": ((0, 3, 0, 6), (0, 0, 3, 6), (0, 2, 6, 3), (0, 4, 3, 0), (0, 1, 3, 0)),
    "harmonic minor": ((0, 0, 3, 4), (0, 5, 3, 4), (0, 3, 5, 4), (0, 0, 5, 4)),
    "mixolydian": ((0, 6, 3, 0), (0, 3, 6, 0), (0, 4, 6, 3), (0, 0, 6, 3)),
    "lydian": ((0, 1, 0, 1), (0, 1, 5, 4), (0, 4, 1, 0), (0, 5, 1, 4)),
}

# Groove patterns per kit style (16 steps: X/x note, o/O +octave, s slide, - rest)
KIT_GROOVES: dict[str, tuple[str, ...]] = {
    "lofi": (
        "X---x--x--X---x-",
        "X--x--X---x---x-",
        "X---x-----X--x--",
    ),
    "jazzhop": (
        "X---x--x-X--x--x",
        "X--x--x--X---x-o",
    ),
    "house": (
        "x-o-x-o-X-o-x-os",
        "X-x-o-x-X-o-x-o-",
        "-xo-X-o--xo-X-os",
    ),
    "techno": (
        "X-x-xo-xX-x-xos-",
        "x-xX-xo-x-xX-ox-",
        "Xxo-xx-oXx-sx-o-",
    ),
    "electro": (
        "X-o-X-o-X-o-X-o-",
        "X-x-o-x-X-o-x-o-",
    ),
    "industrial": (
        "X-x-X-x-X-x-X-xs",
        "Xx-xXx-xX-x-Xxs-",
        "X--XX--XX-x-X-o-",
    ),
    "cinematic": (
        "X---x---X---x-o-",
        "X-----x-X---x---",
    ),
    "synthwave": (
        "XxxxXxxxXxxxXxxo",
        "XxxoXxxxXxxoXxxx",
    ),
    "pluck_garage": (
        "X--x--o---X--x--",
        "X---o--x--X---o-",
    ),
    "idm_pluck": (
        "X-o-x---X-o-x-o-",
        "X--x-o--X--x--o-",
    ),
    "dnb": (
        "X-----x---X---o-",
        "X---s-----X--x--",
    ),
    "chiptune": (
        "X-o-x-o-X-o-x-o-",
        "XxoxXxoxX-o-X-o-",
    ),
    "ambient": (
        "X-------x-------",
        "X-----o---------",
    ),
}

LANGUAGE_GROOVES = {
    "php": ("XoXoXoXoXoXoXoXo", "Xo-oXo-oXo-oXo-o"),
    "swift": ("X---O--x-X--O---", "X--o--X--O--x-o-"),
    "perl": ("X--xs-X--oXs--x-", "X-xs--Xo-Xs-x---"),
}

HATS = (
    "..x...x...x...x.",
    "x.X.x.X.x.X.x.X.",
    "xxXxxxXxxxXxxxXx",
    "x.Xx..X.x.Xx..X.",
)
HAT_SPARSE = "..x...x...x...x."

SHORT_LEAD_GATES = (
    frozenset((0, 2, 4, 6, 8, 10, 12, 14)),
    frozenset((0, 3, 6, 8, 10, 12, 14)),
    frozenset((0, 2, 5, 8, 10, 11, 14)),
    frozenset((0, 2, 4, 7, 8, 10, 13, 14)),
)

PERC_VOICES = ("rim", "tom", "blip")

BASS_PALETTE = (0, 0, 0, 0, 4, 2, 6, 0)
LEAD_LADDER = (0, 2, 4, 7, 9, 11, 14, 16)
LEAD_NUDGE = (1, 2, -1, 0, 0, 0)
CLASH_SEMITONES = (-1, 1, 6, -6)

_CUTOFF_MAIN = (2, 2, 3, 3, 3, 4, 4, 3)
_CUTOFF_DROP = (4, 4, 5, 5, 4, 5, 5, 5)


@dataclass(frozen=True)
class Bar:
    """Which layers play in one bar."""

    section: str
    kick: bool = False
    hat: int = 0  # 0 off, 1 sparse off-beats, 2 the song's own pattern
    open_hat: bool = False
    clap: bool = False
    perc: bool = False
    fill: bool = False  # snare run into the next block
    roll: int = 0  # build-up: 1 first bar (starts the riser), 2 last bar
    crash: bool = False
    bass: bool = False
    cutoff: int = 0
    lead: bool = False
    pad: float = 0.0  # level, 0 = off
    stab: bool = False


@dataclass(frozen=True)
class BassNote:
    step: int
    midi: int
    accent: bool
    slide_from: int | None
    gate: float
    cutoff: int
    detune_cents: int = 0
    jitter_ms: float = 0.0


@dataclass(frozen=True)
class LeadNote:
    step: int
    midi: int
    kind: str
    steps: int
    velocity: float
    pan: float
    line: int
    detune_cents: int = 0
    jitter_ms: float = 0.0
    ast_role: str = "code"
    heat: float = 0.0
    is_clash: bool = False


@dataclass(frozen=True)
class Song:
    seed: int
    bpm: int
    root_pc: int
    scale: tuple[int, ...]
    progression: tuple[int, ...]
    bars: tuple[Bar, ...]
    hat_pattern: str
    perc_voice: str
    perc_steps: tuple[int, ...]
    stab_steps: tuple[int, ...]
    bass: tuple[BassNote, ...]
    lead: tuple[LeadNote, ...]
    quality: float = 1.0
    degradation: float = 0.0
    language: str = "text"
    genre: str = "Melodic Techno"
    kit: str = "techno"
    scale_name: str = "minor"
    repeat: bool = False

    @property
    def bass_root(self) -> int:
        return 33 + (self.root_pc - 9) % 12

    @property
    def root_name(self) -> str:
        return NOTE_NAMES[self.root_pc % 12]

    @property
    def duration_seconds(self) -> float:
        return len(self.bars) * 4 * 60.0 / self.bpm + TAIL_SECONDS

    def pitch(self, degree: int, base: int) -> int:
        return _pitch(self.scale, degree, base)

    def chord(self, bar: int) -> int:
        return _chord(self.progression, bar)

    def triad(self, bar: int, base: int) -> tuple[int, ...]:
        root = self.chord(bar)
        # Lo-Fi and Jazz-Hop add lush 7th extensions when code is clean.
        lush = self.kit in ("lofi", "jazzhop") and self.degradation < 0.35
        offsets = (0, 2, 4, 6) if lush else (0, 2, 4)
        notes = [self.pitch(root + offset, base) for offset in offsets]
        if self.degradation > 0.35 and (self.degradation > 0.7 or (bar + self.seed) % 2 == 0):
            notes[2] -= 1
            if self.degradation > 0.7:
                notes[1] += 1
        return tuple(notes)


def _pitch(scale: Sequence[int], degree: int, base: int) -> int:
    return base + 12 * (degree // 7) + scale[degree % 7]


def _chord(progression: Sequence[int], bar: int) -> int:
    degree = progression[bar % len(progression)]
    return degree - 7 if degree >= 4 else degree


def _quantize_detune(cents: float) -> int:
    return int(round(cents / 5.0) * 5)


def degradation_for(quality_score: float) -> float:
    return round(max(0.0, min(1.0, (0.80 - quality_score) / 0.70)), 4)


def verdict_for(score_100: int, genre: str) -> str:
    if score_100 >= 90:
        return f"Studio-ready {genre} with a steady groove and clean tuning."
    if score_100 >= 75:
        return f"Solid {genre} with a steady arrangement and a lively sound."
    if score_100 >= 50:
        return "A garage demo with tension and light detuning in the more complex passages."
    if score_100 >= 25:
        return "A late-night hotfix with detuned instruments and a stumbling beat."
    return "An out-of-tune synth tangled in spaghetti code."


class _Rng:
    def __init__(self, seed: bytes) -> None:
        self._next = random.Random(int.from_bytes(seed, "big")).random

    def below(self, n: int) -> int:
        return min(n - 1, int(self._next() * n))

    def pick(self, options: Sequence):
        return options[self.below(len(options))]

    def weighted(self, options: Sequence, weights: Sequence[int]):
        pool = [o for o, w in zip(options, weights, strict=True) for _ in range(max(0, w))]
        return self.pick(pool or options)


def euclid(hits: int, steps: int = STEPS, rotate: int = 0) -> tuple[int, ...]:
    return tuple(sorted((i + rotate) % steps for i in range(steps) if (i * hits) % steps < hits))


def bars_for(nonblank_lines: int, bpm: int = 125) -> int:
    if nonblank_lines <= 12:
        # A fifth bar keeps fast genres above the eight-second WAV floor.
        raw = 5 if 4 * 240 / bpm + TAIL_SECONDS <= 8 else 4
    elif nonblank_lines <= 32:
        raw = 8
    elif nonblank_lines <= 96:
        raw = 16
    elif nonblank_lines <= 224:
        raw = 24
    elif nonblank_lines <= 448:
        raw = 32
    else:
        raw = MAX_BARS

    # Keep total duration (including TAIL_SECONDS) strictly <= 89s even for 88 BPM genres.
    max_for_bpm = int((89.0 - TAIL_SECONDS) * bpm / 240.0)
    if raw <= max_for_bpm:
        return raw
    for candidate in (32, 24, 16, 8, 4):
        if candidate <= max_for_bpm:
            return candidate
    return 4


def arrange(bars: int) -> tuple[Bar, ...]:
    if bars <= 5:
        return tuple(
            Bar(
                "main",
                kick=True,
                hat=2,
                open_hat=i >= 2,
                clap=True,
                perc=i >= 2,
                fill=i == bars - 1,
                crash=i == 0,
                bass=True,
                cutoff=(2, 3, 4, 4)[i % 4],
                lead=True,
                pad=0.55 if i >= 1 else 0.35,
                stab=i >= 2,
            )
            for i in range(bars)
        )

    if bars == 8:
        out: list[Bar] = []
        for i in range(2):
            out.append(
                Bar(
                    "intro",
                    kick=True,
                    hat=1 if i == 0 else 2,
                    perc=i == 1,
                    fill=i == 1,
                    bass=True,
                    cutoff=(1, 2)[i],
                    pad=0.35,
                )
            )
        for i in range(2):
            out.append(
                Bar(
                    "main",
                    kick=True,
                    hat=2,
                    clap=True,
                    crash=i == 0,
                    bass=True,
                    cutoff=(3, 3)[i],
                    lead=True,
                    pad=0.45,
                )
            )
        for i in range(4):
            out.append(
                Bar(
                    "drop",
                    kick=True,
                    hat=2,
                    open_hat=True,
                    clap=True,
                    perc=True,
                    fill=i == 3,
                    crash=i == 0,
                    bass=True,
                    cutoff=(4, 4, 5, 5)[i],
                    lead=True,
                    pad=0.65,
                    stab=True,
                )
            )
        return tuple(out)

    if bars in (16, 24):
        main_len = 4 if bars == 16 else 8
        drop_len = 4 if bars == 16 else 8
        out = []
        for i in range(4):
            if i < 2:
                out.append(Bar("intro", kick=True, hat=1, pad=0.3))
            else:
                out.append(
                    Bar(
                        "intro",
                        kick=True,
                        hat=2,
                        perc=True,
                        fill=i == 3,
                        bass=True,
                        cutoff=(1, 2)[i - 2],
                        pad=0.4,
                    )
                )
        for i in range(main_len):
            later = i >= main_len // 2
            out.append(
                Bar(
                    "main",
                    kick=True,
                    hat=2,
                    open_hat=later,
                    clap=True,
                    perc=later,
                    fill=i == main_len - 1,
                    crash=i == 0,
                    bass=True,
                    cutoff=_CUTOFF_MAIN[i],
                    lead=True,
                    pad=0.55 if later else 0.3,
                )
            )
        for i in range(4):
            out.append(
                Bar(
                    "breakdown",
                    hat=1 if i < 2 else 0,
                    roll=max(0, i - 1),
                    bass=i >= 2,
                    cutoff=(0, 1)[i - 2] if i >= 2 else 0,
                    lead=True,
                    pad=1.0,
                )
            )
        for i in range(drop_len):
            out.append(
                Bar(
                    "drop",
                    kick=True,
                    hat=2,
                    open_hat=True,
                    clap=True,
                    perc=True,
                    fill=i == drop_len - 1,
                    crash=i == 0,
                    bass=True,
                    cutoff=_CUTOFF_DROP[i],
                    lead=True,
                    pad=0.65,
                    stab=True,
                )
            )
        return tuple(out)

    blocks = bars // BLOCK
    has_outro = blocks >= 5
    breakdown = 2 if not has_outro else min(max(2, round(blocks * 0.5)), blocks - 3)
    out = []
    for index in range(bars):
        block, i = divmod(index, BLOCK)
        fill = i == BLOCK - 1
        if block == 0:
            bar = Bar("intro", kick=True, hat=1, fill=fill, pad=0.3)
            if i >= 4:
                bar = Bar(
                    "intro",
                    kick=True,
                    hat=2,
                    perc=True,
                    fill=fill,
                    bass=True,
                    cutoff=(0, 1, 1, 2)[i - 4],
                    pad=0.4,
                )
        elif block < breakdown:
            later = block > 1
            bar = Bar(
                "main",
                kick=True,
                hat=2,
                open_hat=later,
                clap=True,
                perc=later,
                fill=fill,
                crash=block == 1 and i == 0,
                bass=True,
                cutoff=_CUTOFF_MAIN[i],
                lead=True,
                pad=0.55 if later else 0.25,
            )
        elif block == breakdown:
            bar = Bar(
                "breakdown",
                hat=1 if i < 4 else 0,
                roll=max(0, i - 5),
                bass=i >= 4,
                cutoff=(0, 0, 1, 1)[i - 4] if i >= 4 else 0,
                lead=True,
                pad=1.0,
            )
        elif has_outro and block == blocks - 1:
            if i < 4:
                bar = Bar(
                    "outro",
                    kick=True,
                    hat=2,
                    clap=True,
                    perc=True,
                    bass=True,
                    cutoff=(3, 3, 2, 2)[i],
                    pad=0.35,
                )
            else:
                bar = Bar("outro", kick=True, hat=1, bass=True, cutoff=(1, 1, 0, 0)[i - 4])
        else:
            bar = Bar(
                "drop",
                kick=True,
                hat=2,
                open_hat=True,
                clap=True,
                perc=True,
                fill=fill,
                crash=block == breakdown + 1 and i == 0,
                bass=True,
                cutoff=_CUTOFF_DROP[i],
                lead=True,
                pad=0.65,
                stab=True,
            )
        out.append(bar)
    return tuple(out)


def _bassline(
    song_bars, groove, vocabulary, pitch, chord, bass_root, degradation: float
) -> list[BassNote]:
    words = vocabulary or ("codemusic",)
    breakdown = next(
        (i for i, bar in enumerate(song_bars) if bar.section == "breakdown"), len(song_bars)
    )
    notes: list[BassNote] = []
    for index, bar in enumerate(song_bars):
        if not bar.bass:
            continue
        offset = STEPS if index > breakdown else 0
        previous = None
        for step, mark in enumerate(groove):
            if mark == "-":
                previous = None
                continue
            word = words[(offset + step) % len(words)]
            degree = BASS_PALETTE[zlib.crc32(word.encode("utf-8")) % len(BASS_PALETTE)]
            midi = pitch(chord(index) + degree, bass_root) + (12 if mark in "oO" else 0)
            detune_cents = 0
            jitter_ms = 0.0
            if degradation > 0.0:
                h = zlib.crc32(f"b:{index}:{step}:{word}".encode())
                if degradation > 0.2 and (h % 1000) / 1000.0 < 0.28 * degradation:
                    midi += -1 if ((h >> 10) & 1) else 1
                raw_detune = (((h >> 12) % 201) - 100) / 100.0
                detune_cents = _quantize_detune(raw_detune * 45.0 * degradation)
                raw_jitter = (((h >> 20) % 201) - 100) / 100.0
                jitter_ms = round(raw_jitter * 30.0 * degradation, 1)
            slide = mark == "s" and previous is not None
            if slide:
                last = notes[-1]
                notes[-1] = BassNote(
                    last.step,
                    last.midi,
                    last.accent,
                    last.slide_from,
                    1.0,
                    last.cutoff,
                    last.detune_cents,
                    last.jitter_ms,
                )
            notes.append(
                BassNote(
                    index * STEPS + step,
                    midi,
                    mark in "XO",
                    previous if slide else None,
                    0.95 if slide else 0.78,
                    bar.cutoff,
                    detune_cents,
                    jitter_ms,
                )
            )
            previous = midi
    return notes


def _lead(
    song_bars,
    lines,
    pitch,
    chord,
    lead_root,
    short_gate: frozenset[int],
    degradation: float,
    repeat: bool = False,
) -> list[LeadNote]:
    lead_bars = [i for i, bar in enumerate(song_bars) if bar.lead]
    total = len(lead_bars) * STEPS
    notes: list[LeadNote] = []
    if not lines or not total:
        return notes

    voiced = [index for index, line in enumerate(lines) if line.kind != BLANK]
    if not voiced:
        return notes
    lines = lines[:voiced[-1] + 1]

    if repeat:
        sparse_short = len(voiced) < 8
        if sparse_short:
            indices = [voiced[slot % len(voiced)] for slot in range(total)]
        else:
            indices = [
                slot % len(lines) if len(lines) <= total else slot * len(lines) // total
                for slot in range(total)
            ]
            if sum(lines[index].kind != BLANK for index in indices) < min(STEPS, total):
                indices = [voiced[slot % len(voiced)] for slot in range(total)]
        placed = [
            (slot, idx)
            for slot, idx in enumerate(indices)
            if not (sparse_short and (slot % STEPS) not in short_gate)
        ]
    else:
        sparse_short = False
        if len(lines) <= total:
            source_indices = list(range(len(lines)))
        else:
            sampled = [slot * len(lines) // total for slot in range(total)]
            if sum(lines[i].kind != BLANK for i in sampled) == 0:
                source_indices = voiced[:total]
            else:
                source_indices = list(dict.fromkeys(sampled))
        count = len(source_indices)
        placed = [((k * total) // count, idx) for k, idx in enumerate(source_indices)]

    for pos, (slot, index) in enumerate(placed):
        step_in_bar = slot % STEPS
        line = lines[index]
        if line.kind == BLANK:
            continue
        bar = lead_bars[slot // STEPS]
        phrase_lift = ((slot // 4) + bar) % 3 if (repeat and sparse_short) else 0
        degree = (
            chord(bar)
            + LEAD_LADDER[line.depth]
            + LEAD_NUDGE[line.crc % len(LEAD_NUDGE)]
            + phrase_lift
        )
        base_steps = 1 if line.length < 20 else 2 if line.length < 50 else 3
        if repeat:
            steps = max(base_steps, 2) if sparse_short else base_steps
            if line.kind == COMMENT:
                degree -= 7
                steps += 1
        else:
            next_slot = placed[pos + 1][0] if pos + 1 < len(placed) else total
            gap = max(1, next_slot - slot)
            steps = min(8, max(base_steps, gap))
            if line.kind == COMMENT:
                degree -= 7
                steps = min(8, steps + 1)
        velocity = 0.75 + 0.25 * ((line.crc >> 8) & 0xFF) / 255.0
        if line.kind == KEYWORD or line.ast_role == "definition":
            velocity = min(1.0, velocity + 0.15)

        midi = pitch(degree, lead_root)
        pan = ((line.crc >> 16) & 0xFF) / 255.0 * 1.4 - 0.7
        if line.ast_role == "branch":
            pan = max(-0.85, min(0.85, pan + (0.25 if (line.crc & 1) else -0.25)))

        local_deg = degradation
        if line.has_error:
            local_deg = 1.0
        elif line.heat >= 0.35:
            local_deg = max(degradation, round(line.heat * 0.85, 4))

        detune_cents = 0
        jitter_ms = 0.0
        is_clash = False
        if local_deg > 0.0:
            h = zlib.crc32(f"l:{slot}:{index}:{line.crc}".encode())
            if line.has_error or (h % 1000) / 1000.0 < 0.48 * local_deg:
                midi += CLASH_SEMITONES[(h >> 10) % len(CLASH_SEMITONES)]
                is_clash = True
            raw_detune = (((h >> 12) % 201) - 100) / 100.0
            detune_cents = _quantize_detune(raw_detune * 65.0 * local_deg)
            raw_jitter = (((h >> 20) % 201) - 100) / 100.0
            jitter_ms = round(raw_jitter * 42.0 * local_deg, 1)
            if local_deg > 0.3:
                swing = 0.55 + 0.65 * (((h >> 4) & 0xFF) / 255.0)
                velocity = max(0.35, min(1.0, velocity * (1.0 - local_deg + local_deg * swing)))

        notes.append(
            LeadNote(
                step=bar * STEPS + step_in_bar,
                midi=midi,
                kind=line.kind,
                steps=steps,
                velocity=velocity,
                pan=pan,
                line=index,
                detune_cents=detune_cents,
                jitter_ms=jitter_ms,
                ast_role=line.ast_role,
                heat=line.heat,
                is_clash=is_clash,
            )
        )
    return notes


def compose_score(analysis: Analysis, repeat: bool = False) -> Song:
    """Compose a bounded multi-genre arrangement scaled to code size, language and quality."""
    rng = _Rng(analysis.music_digest)
    quality = analysis.quality.score if analysis.quality_applicable else 1.0
    degradation = degradation_for(quality)
    genre, kit, min_bpm, bpm_span, genre_weights = GENRE_PROFILES.get(
        analysis.language, DEFAULT_GENRE
    )
    density = min(1.0, analysis.symbol_density / 0.3)
    tempo = min_bpm + rng.below(bpm_span) + round(4 * density)
    root_pc = rng.below(12)
    scale_weights = (1, 4, 1, 4, 0, 0) if degradation >= 0.5 else genre_weights
    scale_name, scale = rng.weighted(SCALES, scale_weights)
    progression = rng.pick(PROGRESSIONS[scale_name])
    grooves = LANGUAGE_GROOVES.get(analysis.language, KIT_GROOVES[kit])
    groove = rng.pick(grooves)
    raw_hat = rng.pick(HATS)
    if kit in ("lofi", "jazzhop", "idm_pluck"):
        hat_pattern = "x.X.x.X.x.X.x.X." if raw_hat == "xxXxxxXxxxXxxxXx" else raw_hat
    elif kit == "dnb":
        hat_pattern = "xxXxxxXxxxXxxxXx" if raw_hat == "..x...x...x...x." else raw_hat
    else:
        hat_pattern = raw_hat
    short_gate = rng.pick(SHORT_LEAD_GATES)
    perc_voice = rng.pick(PERC_VOICES)
    perc_steps = euclid(3 + len(analysis.vocabulary) % 5, rotate=rng.below(STEPS))
    stab_steps = euclid(2 + analysis.definitions % 3, rotate=rng.pick((2, 3, 6, 10, 11)))

    layout = arrange(bars_for(analysis.nonblank_lines, tempo))
    bass_root = 33 + (root_pc - 9) % 12

    def pitch(degree: int, base: int) -> int:
        return _pitch(scale, degree, base)

    def chord(bar: int) -> int:
        return _chord(progression, bar)

    return Song(
        seed=int.from_bytes(analysis.music_digest, "big"),
        bpm=tempo,
        root_pc=root_pc,
        scale=scale,
        progression=progression,
        bars=layout,
        hat_pattern=hat_pattern,
        perc_voice=perc_voice,
        perc_steps=perc_steps,
        stab_steps=stab_steps,
        bass=tuple(
            _bassline(layout, groove, analysis.vocabulary, pitch, chord, bass_root, degradation)
        ),
        lead=tuple(
            _lead(
                layout,
                analysis.lines,
                pitch,
                chord,
                bass_root + 24,
                short_gate,
                degradation,
                repeat=repeat,
            )
        ),
        quality=quality,
        degradation=degradation,
        language=analysis.language,
        genre=genre,
        kit=kit,
        scale_name=scale_name,
        repeat=repeat,
    )


def build_breakdown(analysis: Analysis, song: Song, sample_rate: int = 44_100) -> dict:
    """Build a JSON-serializable structural & timeline map synced to rendered WAV."""
    step_samples = max(1, round(sample_rate * 60.0 / song.bpm / 4))
    step_seconds = step_samples / sample_rate
    bar_seconds = STEPS * step_seconds
    total_duration = round(len(song.bars) * bar_seconds + TAIL_SECONDS, 3)

    sections: list[dict] = []
    for idx, bar in enumerate(song.bars):
        start_s = round(idx * bar_seconds, 3)
        end_s = round((idx + 1) * bar_seconds, 3)
        if sections and sections[-1]["name"] == bar.section:
            sections[-1]["end_s"] = end_s
            sections[-1]["bar_end"] = idx + 1
        else:
            sections.append(
                {
                    "name": bar.section,
                    "start_s": start_s,
                    "end_s": end_s,
                    "bar_start": idx,
                    "bar_end": idx + 1,
                }
            )

    lines_meta = [
        {
            "line": idx + 1,
            "kind": ln.kind,
            "ast_role": ln.ast_role,
            "depth": ln.depth,
            "cognitive": ln.cognitive,
            "heat": ln.heat,
            "error": ln.has_error,
        }
        for idx, ln in enumerate(analysis.lines)
    ]

    from .drums import swing_samples

    swing = swing_samples(song.kit, sample_rate) / sample_rate
    timeline = [
        {
            "time_s": round(max(
                0.0, note.step * step_seconds + note.jitter_ms / 1000.0
                + (swing if note.step % 2 else 0.0)
            ), 3),
            "duration_s": round(note.steps * step_seconds, 3),
            "line": note.line + 1,
            "midi": note.midi,
            "kind": note.kind,
            "ast_role": note.ast_role,
            "detune_cents": note.detune_cents,
            "heat": note.heat,
            "is_clash": note.is_clash,
        }
        for note in song.lead
    ]

    q = analysis.quality
    score_100 = round(q.score * 100)
    return {
        "language": analysis.language,
        "parser": analysis.parser,
        "genre": song.genre,
        "kit": song.kit,
        "bpm": song.bpm,
        "root": song.root_name,
        "scale": song.scale_name,
        "bars": len(song.bars),
        "duration_seconds": total_duration,
        "repeat": song.repeat,
        "verdict": (
            verdict_for(score_100, song.genre) if analysis.quality_applicable
            else "Text rhythm and line length shape the melody."
        ),
        "stats": {
            "total_lines": len(analysis.lines),
            "nonblank_lines": analysis.nonblank_lines,
            "functions": analysis.function_count,
            "loops": analysis.loop_count,
            "branches": analysis.branch_count,
        },
        "quality": {
            "applicable": analysis.quality_applicable,
            "score": score_100,
            "degradation": round(song.degradation * 100),
            "cognitive_complexity": q.cognitive_complexity,
            "syntax_errors": q.syntax_errors,
            "penalties": {
                "nesting": q.nesting_penalty,
                "long_lines": q.long_line_penalty,
                "duplication": q.duplication_penalty,
                "syntax": q.syntax_penalty,
                "naming": q.naming_penalty,
                "smells": q.smell_penalty,
            },
            "reasons": list(q.reasons),
            "verdict": code_verdict(analysis).as_dict(),
        },
        "sections": sections,
        "lines": lines_meta,
        "timeline": timeline,
    }
