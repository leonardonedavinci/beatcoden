"""CC0-1.0 studio sample bank and vectorized NumPy pitch-shifter.

Provides 4 recorded drum families (Roland TR-808, LinnDrum LM-2, Modern Acoustic
Breakbeat, Orchestral Percussion) and 6 multi-sampled acoustic instruments
(Upright Piano, Concert Harp, Violin Section, Contrabass Pizzicato & Arco,
French Horn) stored in ``pack.npz`` with zero extra runtime dependencies.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import cache
from importlib.resources import files
from math import log2

import numpy as np

PACK_SR = 44_100

_ANCHORS: dict[str, tuple[int, ...]] = {
    "piano": (45, 53, 61, 69, 77, 85),
    "harp": (48, 55, 62, 69, 76, 83),
    "strings": (55, 62, 69, 76),
    "pizzbass": (28, 36, 45),
    "arcobass": (36, 40, 49),
    "horn": (50, 57, 60),
}

_KIT_DRUM_FAMILY: dict[str, str] = {
    "lofi": "acou",
    "jazzhop": "acou",
    "dnb": "acou",
    "pluck_garage": "acou",
    "idm_pluck": "acou",
    "house": "linn",
    "synthwave": "linn",
    "techno": "808",
    "electro": "808",
    "industrial": "808",
    "ambient": "808",
    "cinematic": "orch",
}


@cache
def _load_pack() -> dict[str, np.ndarray]:
    pack_file = files(__package__).joinpath("pack.npz")
    with pack_file.open("rb") as handle, np.load(handle) as data:
        return {
            key: (data[key].astype(np.float32) / 32768.0)
            for key in data.files
        }


def _midi_from_hz(freq_hz: float) -> float:
    return 69.0 + 12.0 * log2(max(16.0, freq_hz) / 440.0)


def _hz_from_midi(midi: float) -> float:
    return float(440.0 * (2.0 ** ((midi - 69.0) / 12.0)))


def _resample_speed(src: np.ndarray, ratio: float, out_len: int) -> np.ndarray:
    """Resample ``src`` at playback speed ``ratio`` via vectorized linear interpolation."""
    if out_len <= 0 or src.size == 0:
        return np.zeros(max(0, out_len), dtype=np.float32)
    pos = np.arange(out_len, dtype=np.float64) * ratio
    valid = pos < (src.size - 1)
    out = np.zeros(out_len, dtype=np.float32)
    if not np.any(valid):
        return out
    p = pos[valid]
    idx = p.astype(np.int64)
    frac = (p - idx).astype(np.float32)
    out[valid] = src[idx] * (1.0 - frac) + src[idx + 1] * frac
    return out


def _extend_loop(src: np.ndarray, min_len: int) -> np.ndarray:
    """Extend a sustained sample seamlessly using crossfaded reverse-body looping."""
    if src.size >= min_len or src.size < 4096:
        return src
    lo = int(src.size * 0.25)
    hi = int(src.size * 0.80)
    body = src[lo:hi]
    if body.size < 2048:
        return src
    xfade = min(int(PACK_SR * 0.08), body.size // 4)
    rev = body[::-1]
    out = src[:hi].copy()
    flip = True
    while out.size < min_len:
        seg = rev if flip else body
        flip = not flip
        ramp = np.linspace(0.0, 1.0, xfade, dtype=np.float32)
        blended = out[-xfade:] * (1.0 - ramp) + seg[:xfade] * ramp
        out = np.concatenate((out[:-xfade], blended, seg[xfade:]))
    return out


def drum_sample(kit: str, voice: str, sr: int) -> np.ndarray | None:
    """Return a raw CC0 drum hit for ``kit`` and ``voice``, or ``None`` for synthesized kits."""
    family = _KIT_DRUM_FAMILY.get(kit)
    if family is None:
        return None
    raw = _load_pack().get(f"{family}_{voice}")
    if raw is None:
        return None
    if sr == PACK_SR:
        return raw.copy()
    out_len = max(1, round(raw.size * sr / PACK_SR))
    return _resample_speed(raw, PACK_SR / sr, out_len)


def pitched_sample(
    instrument: str,
    freq_hz: float,
    n: int,
    sr: int,
    grit: float = 0.0,
    sustain: bool = False,
    slide_from_hz: float = 0.0,
) -> np.ndarray | None:
    """Pitch-shift the nearest multi-sampled CC0 anchor note to ``freq_hz``."""
    anchors = _ANCHORS.get(instrument)
    if not anchors or n <= 0:
        return None
    target_midi = _midi_from_hz(freq_hz)
    anchor_midi = min(anchors, key=lambda m: abs(m - target_midi))
    src = _load_pack().get(f"{instrument}_{anchor_midi}")
    if src is None:
        return None

    anchor_hz = _hz_from_midi(anchor_midi)
    ratio = (freq_hz / anchor_hz) * (PACK_SR / sr)
    needed_src = int(n * max(ratio, 1.0)) + 8
    if sustain and src.size < needed_src:
        src = _extend_loop(src, needed_src)

    if grit > 0.0 or slide_from_hz > 0.0:
        speed = np.full(n, ratio, dtype=np.float64)
        if slide_from_hz > 0.0:
            glide = min(n, max(1, int(sr * 0.045)))
            start_ratio = (slide_from_hz / anchor_hz) * (PACK_SR / sr)
            speed[:glide] = np.geomspace(max(0.05, start_ratio), max(0.05, ratio), glide)
        if grit > 0.0:
            speed *= 1.0 - 0.022 * grit * np.linspace(0.0, 1.0, n, dtype=np.float64)
        pos = np.cumsum(speed)
        valid = pos < (src.size - 1)
        out = np.zeros(n, dtype=np.float32)
        if np.any(valid):
            p = pos[valid]
            idx = p.astype(np.int64)
            frac = (p - idx).astype(np.float32)
            out[valid] = src[idx] * (1.0 - frac) + src[idx + 1] * frac
        return out

    return _resample_speed(src, ratio, n)


def chord_samples(
    instrument: str,
    freqs: Sequence[float],
    n: int,
    sr: int,
    grit: float = 0.0,
    sustain: bool = True,
) -> np.ndarray | None:
    """Layer multi-sampled CC0 notes for a triad/seventh chord."""
    if n <= 0 or not freqs:
        return None
    acc = np.zeros(n, dtype=np.float32)
    spread = 0.018 * grit
    for idx, freq in enumerate(freqs):
        detune = 1.0 + ((-1 if idx % 2 else 1) * spread)
        note = pitched_sample(instrument, freq * detune, n, sr, grit=grit, sustain=sustain)
        if note is None:
            return None
        acc += note
    return acc
