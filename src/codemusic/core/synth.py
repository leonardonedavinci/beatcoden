"""Vectorized 44.1 kHz studio DSP synthesizers powered by NumPy and SciPy.

Implements distinct instruments and drum voices across 11 genre sound kits:
* FM Rhodes & glassy FM bells (Lo-Fi, Jazz-Hop, Ambient)
* Karplus-Strong physical plucked strings (Future Garage, IDM/Functional)
* Authentic 8-bit NES/C64 Pulse, Triangle & tracker arpeggios (Chiptune)
* Cyberpunk Reese/FM growl bass & industrial drums (Rust/C/Zig)
* 80s Synthwave gated-reverb snare & chorus polysynth (C#/Lua)
* Symphonic ensemble strings/brass pads (Java/C++/Scala)
* Liquid Drum & Bass sub-bass & crisp breakbeat snares (Bash/DevOps)
* Classic 303 Acid & French House filter grooves (JS/TS/Go/PHP)
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy.signal import butter, lfilter

from . import samples

TAU = float(2.0 * np.pi)


def hz(midi: float) -> float:
    return float(440.0 * (2.0 ** ((midi - 69.0) / 12.0)))


def silence(n: int) -> np.ndarray:
    return np.zeros(max(0, int(n)), dtype=np.float32)


def normalize(buf: np.ndarray, peak: float = 1.0) -> np.ndarray:
    if buf.size == 0:
        return buf
    top = float(np.max(np.abs(buf)))
    if top <= 1e-9:
        return buf
    return (buf * (peak / top)).astype(np.float32, copy=False)


def _noise(n: int, seed: int) -> np.ndarray:
    rng = np.random.Generator(np.random.PCG64(seed))
    return rng.uniform(-1.0, 1.0, size=max(0, n)).astype(np.float32)


def _envelope_fade(n: int, attack: int, release: int) -> np.ndarray:
    env = np.ones(n, dtype=np.float32)
    a = min(max(1, attack), n)
    r = min(max(1, release), n)
    env[:a] = np.linspace(0.0, 1.0, a, endpoint=False, dtype=np.float32)
    if r > 0:
        env[n - r :] *= np.linspace(1.0, 0.0, r, endpoint=True, dtype=np.float32)
    return env


def _lowpass(sig: np.ndarray, cutoff: float, sr: int, order: int = 2) -> np.ndarray:
    nyq = 0.5 * sr
    norm = min(0.95, max(0.002, cutoff / nyq))
    b, a = butter(order, norm, btype="low")
    return lfilter(b, a, sig).astype(np.float32)


def _highpass(sig: np.ndarray, cutoff: float, sr: int, order: int = 2) -> np.ndarray:
    nyq = 0.5 * sr
    norm = min(0.95, max(0.002, cutoff / nyq))
    b, a = butter(order, norm, btype="high")
    return lfilter(b, a, sig).astype(np.float32)


def _bandpass(sig: np.ndarray, low_hz: float, high_hz: float, sr: int) -> np.ndarray:
    nyq = 0.5 * sr
    lo = min(0.90, max(0.005, low_hz / nyq))
    hi = min(0.96, max(lo + 0.02, high_hz / nyq))
    b, a = butter(2, [lo, hi], btype="band")
    return lfilter(b, a, sig).astype(np.float32)


def _crush(buf: np.ndarray, grit: float) -> np.ndarray:
    """Apply lo-fi sample-and-hold decimation and amplitude quantization for poor code."""
    if grit < 0.22 or buf.size == 0:
        return buf
    hold = 1 + int(grit * 10)
    levels = max(3.0, 22.0 - 17.0 * grit)
    idx = (np.arange(buf.size) // hold) * hold
    held = buf[idx]
    return (np.round(held * levels) / levels).astype(np.float32)


# -- Drum synthesisers (kit-aware) -------------------------------------------


def kick(sr: int, tune: float = 50.0, kit: str = "techno") -> np.ndarray:
    if kit == "chiptune":
        n = int(sr * 0.14)
        t = np.arange(n, dtype=np.float32) / sr
        freq = 55.0 + 260.0 * np.exp(-t * 48.0)
        phase = np.cumsum(freq / sr)
        sq = np.where((phase % 1.0) < 0.5, 1.0, -1.0).astype(np.float32)
        out = sq * np.exp(-t * 16.0) * _envelope_fade(n, 2, int(sr * 0.01))
        return normalize(out.astype(np.float32), 0.9)

    sample = samples.drum_sample(kit, "kick", sr)
    if sample is not None:
        # Subtle tuned sub layer reinforces root-key punch underneath the recorded kick.
        n = sample.size
        t = np.arange(n, dtype=np.float32) / sr
        sub = np.sin(np.cumsum(TAU * (tune + 55.0 * np.exp(-t * 40.0)) / sr)) * np.exp(-t * 11.0)
        sub_gain = 0.22 if kit in ("lofi", "jazzhop", "ambient") else 0.30
        out = sample + sub_gain * sub.astype(np.float32)
        if kit == "industrial":
            out = np.tanh(2.5 * out)
        elif kit in ("lofi", "jazzhop", "ambient"):
            out = _lowpass(out, 2400.0, sr)
        out = out * _envelope_fade(n, 2, min(n // 4, int(sr * 0.018)))
        return normalize(out.astype(np.float32), 0.95)

    dur = 0.26 if kit in ("dnb", "lofi", "jazzhop") else 0.34
    n = int(sr * dur)
    t = np.arange(n, dtype=np.float32) / sr
    click = 180.0 if kit in ("lofi", "jazzhop", "ambient") else 400.0
    freq = tune + 120.0 * np.exp(-t * 32.0) + click * np.exp(-t * 280.0)
    phase = np.cumsum(TAU * freq / sr)
    drive = 2.6 if kit == "industrial" else (1.3 if kit in ("lofi", "jazzhop", "ambient") else 1.8)
    decay = 9.5 if kit == "dnb" else 7.5
    raw = np.tanh(drive * np.sin(phase) * np.exp(-t * decay))
    if kit in ("lofi", "jazzhop", "ambient"):
        raw = _lowpass(raw, 2200.0, sr)
    out = raw * _envelope_fade(n, 4, int(sr * 0.02))
    return normalize(out.astype(np.float32), 0.95)


def hat(sr: int, open_: bool = False, kit: str = "techno") -> np.ndarray:
    if kit == "chiptune":
        n = int(sr * (0.14 if open_ else 0.035))
        src = _noise(n, 19 if open_ else 13)
        # Step-hold noise mimics 8-bit LFSR clock.
        idx = (np.arange(n) // 4) * 4
        t = np.arange(n, dtype=np.float32) / sr
        out = src[idx] * np.exp(-t * (22.0 if open_ else 90.0))
        return normalize(out.astype(np.float32), 0.85)

    sample = samples.drum_sample(kit, "open_hat" if open_ else "hat", sr)
    if sample is not None:
        out = sample
        if kit in ("lofi", "jazzhop", "ambient"):
            out = _lowpass(out, 7800.0, sr)
        elif kit == "industrial":
            out = np.tanh(1.8 * out)
        return normalize(out.astype(np.float32))

    n = int(sr * (0.28 if open_ else 0.06))
    t = np.arange(n, dtype=np.float32) / sr
    src = _noise(n, 11 if open_ else 7)
    hp_cut = 4500.0 if kit in ("lofi", "jazzhop") else 7200.0
    bright = _highpass(src, hp_cut, sr)
    if kit in ("lofi", "jazzhop"):
        bright = _lowpass(bright, 9500.0, sr)
    decay = 16.0 if open_ else (65.0 if kit in ("lofi", "jazzhop") else 85.0)
    out = bright * np.exp(-t * decay) * _envelope_fade(n, 2, max(2, int(sr * 0.005)))
    return normalize(out.astype(np.float32))


def clap(sr: int, kit: str = "techno") -> np.ndarray:
    if kit == "synthwave":
        # Classic 80s gated-reverb LinnDrum snare!
        n = int(sr * 0.34)
        t = np.arange(n, dtype=np.float32) / sr
        wash = _bandpass(_noise(n, 29), 500.0, 6500.0, sr) * np.exp(-t * 5.2)
        gate = _envelope_fade(n, 3, int(sr * 0.07))
        sn = samples.drum_sample(kit, "snare", sr)
        if sn is not None:
            body = np.zeros(n, dtype=np.float32)
            take = min(n, sn.size)
            body[:take] = sn[:take]
            return normalize(((0.92 * body + 0.55 * wash) * gate).astype(np.float32))
        body = np.sin(np.cumsum(TAU * (190.0 + 110.0 * np.exp(-t * 55.0)) / sr)) * np.exp(-t * 22.0)
        return normalize(((0.65 * body + 0.85 * wash) * gate).astype(np.float32))

    if kit == "chiptune":
        n = int(sr * 0.12)
        t = np.arange(n, dtype=np.float32) / sr
        src = _noise(n, 23)
        idx = (np.arange(n) // 6) * 6
        out = src[idx] * np.exp(-t * 28.0) * _envelope_fade(n, 2, int(sr * 0.01))
        return normalize(out.astype(np.float32))

    snare_kits = ("lofi", "jazzhop", "dnb", "industrial", "cinematic", "pluck_garage")
    voice = "snare" if kit in snare_kits else "clap"
    sample = samples.drum_sample(kit, voice, sr)
    if sample is not None:
        out = sample
        if kit in ("lofi", "jazzhop"):
            out = _lowpass(out, 4600.0, sr)
        elif kit == "industrial":
            out = np.tanh(2.4 * out)
        return normalize(out.astype(np.float32))

    if kit in ("lofi", "jazzhop", "dnb", "industrial", "cinematic", "pluck_garage"):
        # Snare / rim-snare tailored to genre
        dur = 0.15 if kit == "dnb" else (0.18 if kit in ("lofi", "jazzhop") else 0.24)
        n = int(sr * dur)
        t = np.arange(n, dtype=np.float32) / sr
        base_f = 220.0 if kit == "dnb" else (165.0 if kit in ("lofi", "jazzhop") else 185.0)
        tone = np.sin(np.cumsum(TAU * (base_f + 95.0 * np.exp(-t * 60.0)) / sr)) * np.exp(-t * 28.0)
        snare_noise = _bandpass(_noise(n, 31), 700.0, 5800.0 if kit != "lofi" else 3600.0, sr)
        ndecay = 26.0 if kit == "dnb" else 18.0
        mix = 0.65 * tone + 0.75 * snare_noise * np.exp(-t * ndecay)
        if kit == "industrial":
            mix = np.tanh(2.4 * mix)
        return normalize((mix * _envelope_fade(n, 2, int(sr * 0.015))).astype(np.float32))

    # Classic techno/house multi-burst clap
    n = int(sr * 0.22)
    t = np.arange(n, dtype=np.float32) / sr
    band = _bandpass(_noise(n, 23), 750.0, 2600.0, sr)
    env = np.where(t < 0.033, np.exp(-np.mod(t, 0.011) * 220.0), np.exp(-(t - 0.033) * 26.0))
    out = band * env * _envelope_fade(n, 2, int(sr * 0.02))
    return normalize(out.astype(np.float32))


def snare(sr: int, kit: str = "techno") -> np.ndarray:
    sample = samples.drum_sample(kit, "snare", sr)
    if sample is not None:
        return normalize(sample.astype(np.float32))
    n = int(sr * 0.16)
    t = np.arange(n, dtype=np.float32) / sr
    tone = np.sin(np.cumsum(TAU * (185.0 + 90.0 * np.exp(-t * 60.0)) / sr)) * np.exp(-t * 32.0)
    rattle = _highpass(_noise(n, 31), 1400.0, sr) * np.exp(-t * 24.0)
    out = (0.7 * rattle + 0.6 * tone) * _envelope_fade(n, 2, int(sr * 0.01))
    return normalize(out.astype(np.float32))


def perc(sr: int, voice: str, kit: str = "techno") -> np.ndarray:
    if voice in ("rim", "tom"):
        sample = samples.drum_sample(kit, voice, sr)
        if sample is not None:
            return normalize(sample.astype(np.float32))
    seconds, start, end, sweep, decay = {
        "rim": (0.05, 1900.0, 1700.0, 200.0, 95.0),
        "tom": (0.26, 190.0, 105.0, 30.0, 13.0),
        "blip": (0.14, 520.0, 400.0, 60.0, 28.0),
    }[voice]
    n = int(sr * seconds)
    t = np.arange(n, dtype=np.float32) / sr
    freq = end + (start - end) * np.exp(-t * sweep)
    phase = np.cumsum(TAU * freq / sr)
    out = np.sin(phase) * np.exp(-t * decay) * _envelope_fade(n, 2, max(2, int(sr * 0.005)))
    return normalize(out.astype(np.float32))


def crash(sr: int, kit: str = "techno") -> np.ndarray:
    sample = samples.drum_sample(kit, "crash", sr)
    if sample is not None:
        return normalize(sample.astype(np.float32))
    n = int(sr * 1.4)
    t = np.arange(n, dtype=np.float32) / sr
    bright = _highpass(_noise(n, 43), 3800.0, sr)
    out = bright * np.exp(-t * 3.2) * _envelope_fade(n, 4, int(sr * 0.05))
    return normalize(out.astype(np.float32))


def riser(sr: int, n: int) -> np.ndarray:
    if n <= 0:
        return silence(0)
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)
    src = _bandpass(_noise(n, 59), 400.0, 5500.0, sr)
    sweep = np.sin(np.cumsum(TAU * (220.0 * (8.0 ** t)) / sr))
    out = (0.65 * src + 0.35 * sweep) * (t * t)
    return normalize(out.astype(np.float32))


# -- Pitched multi-genre instruments -----------------------------------------

_BASS_CUTOFFS = (180.0, 260.0, 380.0, 540.0, 780.0, 1150.0)


def acid(
    sr: int,
    freq: float,
    n: int,
    accent: bool,
    cutoff_level: int,
    slide_from: float = 0.0,
    grit: float = 0.0,
    kit: str = "techno",
) -> np.ndarray:
    """Synthesize one bass note matched to ``kit``."""
    if n <= 0:
        return silence(0)
    t = np.arange(n, dtype=np.float32) / sr
    inst_freq = np.full(n, freq, dtype=np.float32)
    if slide_from > 0.0:
        glide = min(n, max(1, int(sr * 0.045)))
        inst_freq[:glide] = np.geomspace(slide_from, freq, glide).astype(np.float32)

    phase = np.cumsum(inst_freq / sr)
    fade = _envelope_fade(n, max(2, int(sr * 0.003)), max(2, int(sr * 0.012)))
    gain = 1.0 if accent else 0.78

    if kit == "chiptune":
        # Authentic 16-step quantized NES Triangle bass
        tri = 2.0 * np.abs(2.0 * (phase % 1.0) - 1.0) - 1.0
        tri = np.round(tri * 7.5) / 7.5
        out = (tri * gain * fade).astype(np.float32)
        return _crush(out, grit) if grit >= 0.3 else out

    if kit in ("jazzhop", "lofi", "idm_pluck"):
        upright = samples.pitched_sample(
            "pizzbass", freq, n, sr, grit=grit, slide_from_hz=slide_from
        )
        if upright is not None:
            sub = 0.30 * np.sin(TAU * phase) * np.exp(-t * 6.5)
            warm = _lowpass(upright + sub.astype(np.float32), 1400.0 if accent else 950.0, sr)
            out = (np.tanh((1.2 + 3.8 * grit) * warm) * gain * fade).astype(np.float32)
            return _crush(out, grit * 0.8) if grit >= 0.35 else out

    if kit == "cinematic":
        bowed = samples.pitched_sample(
            "arcobass", freq, n, sr, grit=grit, sustain=True, slide_from_hz=slide_from
        )
        if bowed is not None:
            sub = 0.28 * np.sin(TAU * phase)
            warm = _lowpass(bowed + sub.astype(np.float32), 1600.0 if accent else 1100.0, sr)
            out = (np.tanh((1.15 + 3.5 * grit) * warm) * gain * fade).astype(np.float32)
            return _crush(out, grit * 0.8) if grit >= 0.35 else out

    if kit in ("lofi", "jazzhop", "dnb", "pluck_garage", "ambient"):
        # Warm sub + plucked 2nd harmonic finger/sub bass (with Reese warmth on DnB)
        p_rad = TAU * phase
        harm = 0.35 * np.sin(2.0 * p_rad) * np.exp(-t * 9.0)
        reese = 0.28 * np.sin(TAU * (phase * 1.008)) if kit == "dnb" else 0.0
        sub = np.sin(p_rad) + harm + reese
        drive = (1.65 if kit == "dnb" else 1.3) + 4.5 * grit
        out = (np.tanh(drive * sub) * gain * fade).astype(np.float32)
        return _crush(out, grit * 0.8) if grit >= 0.35 else out

    if kit == "electro":
        # Clean robotic 80s Kraftwerk analog pulse-saw octave bass
        sq = np.where((phase % 1.0) < 0.5, 0.65, -0.65)
        saw_e = 0.55 * (2.0 * (phase % 1.0) - 1.0)
        cut = _BASS_CUTOFFS[cutoff_level] * (2.6 if accent else 1.7)
        shaped_e = _lowpass((sq + saw_e).astype(np.float32), min(sr * 0.42, cut), sr)
        out = (np.tanh((1.25 + 4.0 * grit) * shaped_e) * gain * fade).astype(np.float32)
        return _crush(out, grit * 0.8) if grit >= 0.35 else out

    if kit == "industrial":
        # Cyberpunk Reese / FM growl bass
        saw1 = 2.0 * (phase % 1.0) - 1.0
        saw2 = 2.0 * ((phase * 1.012) % 1.0) - 1.0
        fm_mod = np.sin(TAU * phase * 2.0) * (1.8 if accent else 1.0) * np.exp(-t * 8.0)
        growl = 0.55 * (saw1 + saw2) + 0.55 * np.sin(TAU * phase + fm_mod)
        shaped = _lowpass(growl.astype(np.float32), _BASS_CUTOFFS[cutoff_level] * 1.8, sr)
        out = (np.tanh((2.4 + 4.5 * grit) * shaped) * gain * fade).astype(np.float32)
        return _crush(out, grit * 0.8) if grit >= 0.35 else out

    # Acid / Synthwave / House / Cinematic resonant saw-pulse bass
    saw = 2.0 * (phase % 1.0) - 1.0
    sub_sq = np.where(((phase * 0.5) % 1.0) < 0.5, 0.35, -0.35)
    raw = (saw + sub_sq).astype(np.float32)
    base_cut = _BASS_CUTOFFS[cutoff_level]
    bright = _lowpass(raw, min(sr * 0.42, base_cut * (3.6 if accent else 2.4)), sr)
    dark = _lowpass(raw, base_cut, sr)
    env = np.exp(-t / (0.075 if accent else 0.11)).astype(np.float32)
    swept = dark + (bright - dark) * env
    out = (np.tanh((1.7 + 5.0 * grit) * swept) * gain * fade).astype(np.float32)
    return _crush(out, grit * 0.75) if grit >= 0.35 else out


def _karplus_strong(sr: int, freq: float, n: int, bright: bool, grit: float) -> np.ndarray:
    """Physical modeling plucked string (harp / guitar / harpsichord)."""
    period = max(4, round(sr / max(30.0, freq)))
    burst = _noise(period, int(freq * 13) & 0xFFFF)
    if not bright:
        burst = _lowpass(burst, min(sr * 0.4, freq * 6.0), sr, order=1)
    out = np.zeros(n, dtype=np.float32)
    buf = burst.copy()
    damping = 0.994 if bright else 0.988
    # Compute blocks of one period at a time in vectorized slices!
    pos = 0
    while pos < n:
        take = min(period, n - pos)
        out[pos : pos + take] = buf[:take]
        shifted = np.roll(buf, -1)
        buf = damping * 0.5 * (buf + shifted)
        pos += take
    if grit > 0.0:
        out = np.tanh((1.5 + 4.5 * grit) * out).astype(np.float32)
    return normalize(out, 0.9)


def lead(
    sr: int, freq: float, n: int, kind: str, grit: float = 0.0, kit: str = "techno"
) -> np.ndarray:
    """Synthesize one melody note matched to ``kit`` and line ``kind``."""
    if n <= 0:
        return silence(0)
    t = np.arange(n, dtype=np.float32) / sr
    is_comment = kind == "comment"
    bright = kind == "keyword"

    # Pitch droop / tape sag when code is poor
    scale = (1.0 - (0.024 * grit) * (t / max(0.01, t[-1]))) if grit > 0.0 else 1.0
    inst_freq = freq * scale
    phase = np.cumsum(inst_freq / sr)
    attack_s = 0.015 if is_comment else 0.003
    release_s = 0.032 if is_comment else 0.018
    fade = _envelope_fade(n, max(2, int(sr * attack_s)), max(2, int(sr * release_s)))
    comment_gain = 0.56 if is_comment else 1.0

    if kit == "chiptune":
        if is_comment:
            # Soft 8-bit NES Triangle murmur for comments
            tri = 2.0 * np.abs(2.0 * (phase % 1.0) - 1.0) - 1.0
            tri = np.round(tri * 7.5) / 7.5
            out = (0.62 * tri * np.exp(-t * 3.0) * fade).astype(np.float32)
            return _crush(out, grit) if grit >= 0.3 else out
        # Authentic 8-bit NES Pulse (12.5% on keywords, 25% on normal code)
        duty = 0.125 if bright else 0.25
        vib = 1.0 + 0.006 * np.sin(TAU * 6.5 * t)
        p_chip = np.cumsum((inst_freq * vib) / sr)
        pulse = np.where((p_chip % 1.0) < duty, 0.85, -0.85).astype(np.float32)
        out = pulse * np.exp(-t * 2.8) * fade
        return _crush(out.astype(np.float32), grit) if grit >= 0.25 else out.astype(np.float32)

    if kit == "idm_pluck" and grit < 0.55:
        harp = samples.pitched_sample("harp", freq, n, sr, grit=grit)
        if harp is not None:
            cut_h = freq * 4.0 + 900.0 if is_comment else (freq * 7.5 + 1600.0)
            use_raw = bright and not is_comment
            shaped = harp if use_raw else _lowpass(harp, min(sr * 0.42, cut_h), sr)
            if grit > 0.0:
                shaped = np.tanh((1.3 + 3.8 * grit) * shaped).astype(np.float32)
            out = normalize(shaped * fade, 0.92 * comment_gain)
            return _crush(out, grit) if grit >= 0.25 else out
        ks = _karplus_strong(sr, freq, n, bright and not is_comment, grit)
        return (_crush(ks, grit) if grit >= 0.25 else ks) * fade * comment_gain

    if kit in ("lofi", "jazzhop", "ambient", "cinematic", "pluck_garage"):
        inst = "harp" if (kit == "ambient" and bright) else "piano"
        sampled = samples.pitched_sample(inst, freq, n, sr, grit=grit)
        if sampled is not None:
            cutoff = (
                3900.0 if kit == "lofi"
                else 5200.0 if kit == "pluck_garage"
                else 5800.0 if kit == "jazzhop"
                else 7500.0
            )
            if is_comment:
                cutoff *= 0.48
            elif not bright:
                cutoff *= 0.72
            shaped = _lowpass(sampled, min(sr * 0.44, cutoff), sr)
            if grit > 0.0:
                shaped = np.tanh((1.2 + 4.2 * grit) * shaped).astype(np.float32)
            out = normalize((shaped * fade).astype(np.float32), 0.92 * comment_gain)
            return _crush(out, grit) if grit >= 0.25 else out

    if is_comment:
        p = TAU * freq * t
        tone = np.sin(p) + 0.25 * np.sin(2.0 * p) + 0.1 * np.sin(3.0 * p)
        if grit > 0.0:
            tone = np.tanh((1.0 + 3.0 * grit) * tone)
        out = (0.55 * tone * np.exp(-t * 3.5) * fade).astype(np.float32)
        return _crush(out, grit) if grit >= 0.3 else out

    if kit == "electro":
        # Clean Kraftwerk-style analog square+saw lead without industrial distortion
        sq_l = np.where((phase % 1.0) < (0.25 if bright else 0.5), 0.65, -0.65)
        saw_l = 0.45 * (2.0 * ((phase * 1.004) % 1.0) - 1.0)
        cut_e = min(sr * 0.42, freq * (7.0 if bright else 4.2) + 1400.0)
        filt_e = _lowpass((sq_l + saw_l).astype(np.float32), cut_e, sr)
        if grit > 0.0:
            filt_e = np.tanh((1.1 + 4.0 * grit) * filt_e).astype(np.float32)
        out = (filt_e * np.exp(-t * 3.8) * fade).astype(np.float32)
        return _crush(out, grit) if grit >= 0.25 else out

    # Synthwave / House / Techno / Industrial / Cinematic / DnB detuned chorus saws
    detune_ratio = (1.009 if kit in ("synthwave", "cinematic") else 1.006) + 0.032 * grit
    p2 = np.cumsum((inst_freq * detune_ratio) / sr)
    p3 = np.cumsum((inst_freq * (0.993 if kit in ("synthwave", "cinematic") else 2.0)) / sr)
    saw1 = 2.0 * (phase % 1.0) - 1.0
    saw2 = 2.0 * (p2 % 1.0) - 1.0
    saw3 = 2.0 * (p3 % 1.0) - 1.0
    third_gain = 0.55 if kit in ("synthwave", "cinematic") else (0.35 if bright else 0.0)
    raw = (0.5 * (saw1 + saw2) + third_gain * saw3).astype(np.float32)

    hi_cut = min(sr * 0.42, freq * (9.0 if bright else 5.5) + 1800.0)
    lo_cut = min(sr * 0.35, freq * 1.8 + (900.0 if bright else 380.0))
    bright_sig = _lowpass(raw, hi_cut, sr)
    dark_sig = _lowpass(raw, lo_cut, sr)
    f_env = np.exp(-t / (0.16 if bright else 0.10)).astype(np.float32)
    filtered = dark_sig + (bright_sig - dark_sig) * f_env
    if kit == "industrial" or grit > 0.0:
        drive = (1.8 if kit == "industrial" else 1.0) + 4.5 * grit
        filtered = np.tanh(drive * filtered).astype(np.float32)
    amp_decay = 2.6 if kit in ("cinematic", "synthwave") else (3.5 if bright else 4.8)
    out = (filtered * np.exp(-t * amp_decay) * fade).astype(np.float32)
    return _crush(out, grit) if grit >= 0.25 else out


def pad(
    sr: int, freqs: Sequence[float], n: int, fade: int, grit: float = 0.0, kit: str = "techno"
) -> np.ndarray:
    """Synthesize a sustained chord matched to ``kit``."""
    if n <= 0 or not freqs:
        return silence(n)
    t = np.arange(n, dtype=np.float32) / sr
    env = _envelope_fade(n, fade, fade)

    if kit == "chiptune":
        # Authentic C64/NES rapid tracker chord arpeggio (55 Hz cycling)!
        rate = max(1, int(sr / 55.0))
        step_idx = (np.arange(n) // rate) % len(freqs)
        freq_arr = np.asarray(freqs, dtype=np.float32)[step_idx]
        if grit > 0.0:
            freq_arr = freq_arr * (1.0 + 0.02 * grit * np.sin(TAU * 9.0 * t))
        phase = np.cumsum(freq_arr / sr)
        sq = np.where((phase % 1.0) < 0.25, 0.7, -0.7).astype(np.float32)
        return normalize((sq * env).astype(np.float32), 0.85)

    if kit in ("lofi", "jazzhop"):
        sampled = samples.chord_samples("piano", freqs, n, sr, grit=grit, sustain=True)
        if sampled is not None:
            warm = _lowpass(sampled, 2600.0 if kit == "lofi" else 3600.0, sr)
            tremolo = 1.0 - 0.10 * np.sin(TAU * 3.8 * t)
            return normalize((warm * tremolo * env).astype(np.float32))

    if kit in ("cinematic", "ambient", "pluck_garage", "idm_pluck"):
        sampled = samples.chord_samples("strings", freqs, n, sr, grit=grit, sustain=True)
        if sampled is not None:
            if kit == "cinematic":
                brass = samples.chord_samples("horn", freqs[:2], n, sr, grit=grit, sustain=True)
                if brass is not None:
                    sampled = sampled + 0.55 * brass
            pad_cut = (
                3600.0 if kit == "cinematic"
                else 2600.0 if kit in ("pluck_garage", "idm_pluck")
                else 2200.0
            )
            warm = _lowpass(sampled, pad_cut, sr)
            return normalize((warm * env).astype(np.float32))

    # Ensemble Supersaw / Strings / Brass pad
    spread = 0.005 + 0.026 * grit
    detunes = (
        (1.0 - spread, 1.0, 1.0 + spread) if kit == "cinematic" else (1.0 - spread, 1.0 + spread)
    )
    acc = np.zeros(n, dtype=np.float32)
    for idx, f in enumerate(freqs):
        for d_idx, det in enumerate(detunes):
            offset = (idx * 3 + d_idx) * 0.17
            phase = (offset + f * det * t) % 1.0
            acc += 2.0 * phase - 1.0
    cutoff = 1650.0 if kit in ("cinematic", "synthwave") else 1050.0
    warm = _lowpass(acc, cutoff, sr)
    return normalize((warm * env).astype(np.float32))


def stab(sr: int, freqs: Sequence[float], kit: str = "techno") -> np.ndarray:
    """Synthesize a rhythmic chord hit matched to ``kit``."""
    n = int(sr * 0.22)
    if n <= 0 or not freqs:
        return silence(0)
    t = np.arange(n, dtype=np.float32) / sr
    if kit in ("lofi", "jazzhop", "pluck_garage", "idm_pluck", "cinematic", "house"):
        inst = "harp" if kit == "idm_pluck" else ("horn" if kit == "cinematic" else "piano")
        sampled = samples.chord_samples(inst, freqs, n, sr, sustain=False)
        if sampled is not None:
            shaped = _lowpass(sampled, 2600.0 if kit == "lofi" else 4400.0, sr)
            out = shaped * _envelope_fade(n, 2, int(sr * 0.035))
            return normalize(out.astype(np.float32))
    acc = np.zeros(n, dtype=np.float32)
    for f in freqs:
        if kit in ("lofi", "jazzhop", "pluck_garage", "ambient"):
            acc += np.sin(TAU * f * t + 1.6 * np.exp(-t * 14.0) * np.sin(TAU * 2.0 * f * t))
        else:
            acc += 2.0 * ((f * t) % 1.0) - 1.0
            acc += 2.0 * ((f * 1.006 * t) % 1.0) - 1.0
    shaped = _lowpass(acc, 3800.0 if kit != "lofi" else 2200.0, sr)
    out = shaped * np.exp(-t * 12.0) * _envelope_fade(n, 4, int(sr * 0.02))
    return normalize(out.astype(np.float32))
