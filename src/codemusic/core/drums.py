"""Percussion arrangement and timing shared by WAV and MIDI."""

import zlib
from collections.abc import Iterator

from .compose import STEPS, Bar, Song

SAMPLE_RATE = 44_100
KICK, CLAP, SNARE, HAT, HAT_ACCENT, OPEN_HAT, PERC, CRASH, RISER = (
    0.92, 0.42, 0.34, 0.13, 0.20, 0.16, 0.20, 0.22, 0.30,
)

KICK_PATTERNS: dict[str, tuple[int, ...]] = {
    "cinematic": (0, 6, 8, 14),
    "lofi": (0, 7, 10),
    "jazzhop": (0, 7, 10),
    "pluck_garage": (0, 3, 10),
    "idm_pluck": (0, 6, 10),
    "electro": (0, 6, 10, 12),
    "dnb": (0, 10),
    "ambient": (0, 8),
}


def swing_samples(kit: str, sample_rate: int) -> int:
    if kit in ("lofi", "jazzhop"):
        return round(0.016 * sample_rate)
    if kit in ("pluck_garage", "house"):
        return round(0.009 * sample_rate)
    return 0


def drum_pattern(song: Song, bar: Bar) -> Iterator[tuple[int, str, float]]:
    kit = song.kit
    if bar.kick:
        kick_gain = 0.65 * KICK if kit == "ambient" else KICK
        for at in KICK_PATTERNS.get(kit, (0, 4, 8, 12)):
            if not (bar.fill and at >= 12):
                yield at, "kick", kick_gain
    if bar.hat and kit != "cinematic":
        pattern = song.hat_pattern if bar.hat == 2 else "..x...x...x...x."
        quiet = 0.65 if bar.hat == 1 or kit in ("ambient", "idm_pluck") else 1.0
        for at, mark in enumerate(pattern):
            if mark != ".":
                yield at, "hat", quiet * (HAT_ACCENT if mark == "X" else HAT)
    if bar.open_hat and kit not in ("ambient", "lofi", "jazzhop", "cinematic", "idm_pluck"):
        for at in (2, 6, 10, 14):
            yield at, "open_hat", OPEN_HAT
    if bar.clap and kit != "ambient":
        clap_gain = CLAP * 0.72 if kit == "cinematic" else CLAP
        for at in (4, 12):
            yield at, "clap", clap_gain
        if kit == "dnb":
            for at, ghost in ((7, 0.32), (9, 0.44), (15, 0.30)):
                yield at, "snare", SNARE * ghost
        elif kit == "pluck_garage":
            yield 11, "perc", PERC * 0.65
    if bar.perc:
        for at in song.perc_steps:
            yield at, "perc", PERC * (0.6 if kit == "ambient" else 1.0)
    if bar.fill and kit != "ambient":
        for i, at in enumerate((12, 13, 14, 15)):
            yield at, "snare", SNARE * (0.55 + 0.15 * i)


def drum_hit_offset(
    song: Song, at: int, voice: str, bar_index: int | None, step: int, sample_rate: int
) -> int | None:
    pos = at * step
    if at % 2 == 1 and voice != "kick":
        pos += swing_samples(song.kit, sample_rate)
    degradation = song.degradation
    if bar_index is not None and degradation > 0.05:
        seed = zlib.crc32(f"d:{bar_index}:{at}:{voice}:{song.seed & 0xFFFF}".encode())
        if voice in ("clap", "hat", "perc") and (seed % 1000) / 1000.0 < 0.18 * degradation:
            return None
        max_ms = 24.0 if voice == "kick" else 38.0
        if voice != "kick" or (degradation >= 0.45 and (seed & 3) == 0):
            raw = (((seed >> 8) % 201) - 100) / 100.0
            pos += round(raw * max_ms * degradation * sample_rate / 1000.0)
    return pos % (STEPS * step)


def drum_transitions(song: Song, bar: Bar, step: int) -> Iterator[tuple[int, str, float]]:
    if bar.crash and song.kit not in ("lofi", "jazzhop", "ambient"):
        yield 0, "crash", CRASH
    if bar.roll == 1:
        yield 0, "riser", RISER
        for at in (0, 2, 4, 6):
            yield at * step, "snare", SNARE * (0.3 + 0.02 * at)
        for at in range(8, 16):
            yield at * step, "snare", SNARE * (0.35 + 0.03 * (at - 8))
    elif bar.roll == 2:
        for at in range(12):
            yield at * step, "snare", SNARE * (0.6 + 0.025 * at)
        for at in range(8):
            yield 12 * step + at * step // 2, "snare", SNARE * (0.9 + 0.0125 * at)


def final_drum_hits(song: Song) -> Iterator[tuple[str, float]]:
    yield "kick", KICK * (0.6 if song.kit == "ambient" else 1.0)
    if song.kit not in ("lofi", "jazzhop", "ambient", "chiptune"):
        yield "crash", CRASH
