"""Mix a :class:`~codemusic.compose.Song` down to a 44.1 kHz 16-bit stereo WAV.

Powered by vectorized NumPy slice operations, genre-specific drum sequencers,
stereo Schroeder reverb, ping-pong echo, and sidechain envelopes tailored to
each language's musical sound kit.
"""

from __future__ import annotations

import math
import wave
from collections.abc import Callable
from io import BytesIO

import numpy as np

from . import synth
from .compose import STEPS, TAIL_SECONDS, Bar, Song
from .drums import (
    KICK_PATTERNS,
    drum_hit_offset,
    drum_pattern,
    drum_transitions,
    final_drum_hits,
    swing_samples,
)
from .drums import SAMPLE_RATE as SAMPLE_RATE


class RenderCancelled(Exception):
    """The caller cancelled before the complete WAV was returned."""


BASS, LEAD, PAD, STAB = 0.42, 0.33, 0.16, 0.16
MASTER = 1.08
DELAY_STEPS, DELAY_FEEDBACK = 3, 0.36

_KIT_PUMP: dict[str, float] = {
    "house": 0.85,
    "techno": 0.78,
    "industrial": 0.72,
    "synthwave": 0.65,
    "electro": 0.52,
    "pluck_garage": 0.34,
    "dnb": 0.28,
    "lofi": 0.26,
    "jazzhop": 0.18,
    "cinematic": 0.16,
    "idm_pluck": 0.14,
    "chiptune": 0.12,
    "ambient": 0.10,
}

_KIT_REVERB: dict[str, float] = {
    "ambient": 0.38,
    "cinematic": 0.34,
    "idm_pluck": 0.28,
    "synthwave": 0.26,
    "pluck_garage": 0.25,
    "lofi": 0.22,
    "jazzhop": 0.22,
    "dnb": 0.20,
    "electro": 0.16,
    "techno": 0.16,
    "house": 0.14,
    "industrial": 0.14,
    "chiptune": 0.06,
}


def _mix(dest: np.ndarray, start: int, src: np.ndarray, gain: float = 1.0) -> None:
    if src.size == 0 or start >= dest.size:
        return
    if start < 0:
        src = src[-start:]
        start = 0
    end = min(dest.size, start + src.size)
    if end <= start:
        return
    dest[start:end] += src[: end - start] * np.float32(gain)


def _mix_wrapped(dest: np.ndarray, start: int, src: np.ndarray, gain: float) -> None:
    room = dest.size - start
    _mix(dest, start, src, gain)
    if src.size > room > 0:
        _mix(dest, 0, src[room:], gain)


class _Renderer:
    def __init__(self, song: Song, sr: int, checkpoint: Callable[[], None]) -> None:
        self.song = song
        self.sr = sr
        self.checkpoint = checkpoint
        self.kit_name = song.kit
        self.grit = round(song.degradation, 1)
        self.step = max(1, round(sr * 60.0 / song.bpm / 4))
        self.bar = STEPS * self.step
        self.body = len(song.bars) * self.bar
        self.total = self.body + int(sr * TAIL_SECONDS)

    # -- drums ---------------------------------------------------------------

    def _kit(self) -> dict[str, np.ndarray]:
        tune = synth.hz(24 + self.song.root_pc)
        while tune < 40.0:
            tune *= 2.0
        if tune > 60.0:
            tune *= 2.0 / 3.0
        sr = self.sr
        k = self.kit_name
        return {
            "kick": synth.kick(sr, tune, kit=k),
            "hat": synth.hat(sr, open_=False, kit=k),
            "open_hat": synth.hat(sr, open_=True, kit=k),
            "clap": synth.clap(sr, kit=k),
            "snare": synth.snare(sr, kit=k),
            "crash": synth.crash(sr, kit=k),
            "perc": synth.perc(sr, self.song.perc_voice, kit=k),
        }

    def _drum_bar(
        self, kit: dict[str, np.ndarray], bar: Bar, bar_index: int | None = None
    ) -> np.ndarray:
        buf = synth.silence(self.bar)
        for at, voice, gain in drum_pattern(self.song, bar):
            offset = drum_hit_offset(self.song, at, voice, bar_index, self.step, self.sr)
            if offset is not None:
                _mix_wrapped(buf, offset, kit[voice], gain)
        return buf

    def drums(self) -> np.ndarray:
        song, step, bar_len = self.song, self.step, self.bar
        kit = self._kit()
        bus = synth.silence(self.total)
        cache: dict[tuple, np.ndarray] = {}
        sloppy = song.degradation > 0.05
        for index, bar in enumerate(song.bars):
            self.checkpoint()
            start = index * bar_len
            if sloppy:
                bus[start : start + bar_len] = self._drum_bar(kit, bar, bar_index=index)
            else:
                key = (bar.kick, bar.hat, bar.open_hat, bar.clap, bar.perc, bar.fill)
                if key not in cache:
                    cache[key] = self._drum_bar(kit, bar)
                bus[start : start + bar_len] = cache[key]

        for index, bar in enumerate(song.bars):
            self.checkpoint()
            start = index * bar_len
            for offset, voice, gain in drum_transitions(song, bar, step):
                sound = synth.riser(self.sr, 2 * bar_len) if voice == "riser" else kit[voice]
                _mix(bus, start + offset, sound, gain)

        for voice, gain in final_drum_hits(song):
            _mix(bus, self.body, kit[voice], gain)
        return bus

    # -- bass ----------------------------------------------------------------

    def bass(self) -> np.ndarray:
        bus = synth.silence(self.total)
        cache: dict[tuple, np.ndarray] = {}
        grit = self.grit
        k = self.kit_name
        bass_kit = "techno" if self.song.language == "perl" else k
        swing = swing_samples(k, self.sr)
        for note in self.song.bass:
            self.checkpoint()
            key = (
                note.midi,
                note.detune_cents,
                note.accent,
                note.slide_from,
                note.gate,
                note.cutoff,
            )
            if key not in cache:
                pitch = note.midi + note.detune_cents / 100.0
                cache[key] = synth.acid(
                    self.sr,
                    synth.hz(pitch),
                    int(self.step * note.gate),
                    note.accent,
                    note.cutoff,
                    synth.hz(note.slide_from) if note.slide_from is not None else 0.0,
                    grit=grit,
                    kit=bass_kit,
                )
            jitter = round(note.jitter_ms * self.sr / 1000.0)
            sw = swing if (note.step % 2 == 1) else 0
            start = max(0, note.step * self.step + sw + jitter)
            _mix(bus, start, cache[key], BASS)
        return bus

    # -- lead, pad, stabs, echo & stereo reverb ------------------------------

    def _echo(self, left: np.ndarray, right: np.ndarray) -> None:
        base_fb = 0.16 if self.kit_name == "chiptune" else DELAY_FEEDBACK
        amount = base_fb * (1.0 - 0.85 * self.song.degradation)
        if amount <= 0.01:
            return
        delay = DELAY_STEPS * self.step
        fb = np.float32(amount)
        for start in range(delay, left.size, delay):
            self.checkpoint()
            end = min(left.size, start + delay)
            size = end - start
            echo_l = left[start - delay : start - delay + size].copy()
            echo_r = right[start - delay : start - delay + size].copy()
            left[start:end] += echo_r * fb
            right[start:end] += echo_l * fb

    def _reverb(self, left: np.ndarray, right: np.ndarray) -> None:
        wet = _KIT_REVERB.get(self.kit_name, 0.16) * (1.0 - 0.80 * self.song.degradation)
        if wet <= 0.02:
            return
        # Multi-tap stereo diffuse reflection network (fast vectorized slices)
        taps_l = ((0.029, 0.45), (0.061, 0.32), (0.107, 0.22), (0.173, 0.14))
        taps_r = ((0.037, 0.45), (0.071, 0.32), (0.119, 0.22), (0.191, 0.14))
        rev_l = np.zeros_like(left)
        rev_r = np.zeros_like(right)
        for sec, gain in taps_l:
            d = int(self.sr * sec)
            if d < left.size:
                rev_l[d:] += left[:-d] * np.float32(gain)
        for sec, gain in taps_r:
            d = int(self.sr * sec)
            if d < right.size:
                rev_r[d:] += right[:-d] * np.float32(gain)
        left += rev_l * np.float32(wet)
        right += rev_r * np.float32(wet)

    def music(self, *, split: bool = False) -> tuple[np.ndarray, ...]:
        song, sr, step, bar_len = self.song, self.sr, self.step, self.bar
        left = synth.silence(self.total)
        right = synth.silence(self.total)
        grit = self.grit
        k = self.kit_name
        width = 1.0 - 0.65 * song.degradation

        swing = swing_samples(k, sr)
        notes: dict[tuple, np.ndarray] = {}
        for note in song.lead:
            self.checkpoint()
            note_grit = max(grit, round(note.heat, 1)) if note.heat >= 0.45 else grit
            key = (note.midi, note.detune_cents, note.kind, note.steps, note_grit)
            if key not in notes:
                pitch = note.midi + note.detune_cents / 100.0
                notes[key] = synth.lead(
                    sr,
                    synth.hz(pitch),
                    int(step * (note.steps + 0.5)),
                    note.kind,
                    grit=note_grit,
                    kit=k,
                )
            pan = note.pan * width
            angle = (pan + 1.0) * math.pi / 4.0
            level = LEAD * note.velocity
            jitter = round(note.jitter_ms * sr / 1000.0)
            sw = swing if (note.step % 2 == 1) else 0
            start = max(0, note.step * step + sw + jitter)
            _mix(left, start, notes[key], level * math.cos(angle))
            _mix(right, start, notes[key], level * math.sin(angle))
        self._echo(left, right)
        lead = ()
        if split:
            # Reverb is linear. Applying it to both buses separately keeps the
            # lead's tails out of the chord bus when the lead is muted.
            self._reverb(left, right)
            lead = (left, right)
            left, right = synth.silence(self.total), synth.silence(self.total)

        fade = 2 * step
        chord_base = song.bass_root + 24
        pads: dict[tuple, np.ndarray] = {}
        stabs: dict[tuple, np.ndarray] = {}
        pad_boost = (
            1.35 if k in ("ambient", "cinematic", "lofi", "jazzhop", "pluck_garage", "idm_pluck")
            else 1.0
        )
        for index, bar in enumerate(song.bars):
            self.checkpoint()
            triad = song.triad(index, chord_base)
            start = index * bar_len
            if bar.pad:
                if triad not in pads:
                    pads[triad] = synth.pad(
                        sr, [synth.hz(m) for m in triad], bar_len + fade, fade, grit=grit, kit=k
                    )
                for channel in (left, right):
                    _mix(channel, start, pads[triad], PAD * bar.pad * pad_boost)
            if bar.stab and k != "ambient":
                if triad not in stabs:
                    stabs[triad] = synth.stab(sr, [synth.hz(m + 12) for m in triad], kit=k)
                for at in song.stab_steps:
                    _mix(left, start + at * step, stabs[triad], STAB * 0.92)
                    _mix(right, start + at * step, stabs[triad], STAB * 1.08)

        self._reverb(left, right)
        return (*lead, left, right)

    # -- master --------------------------------------------------------------

    def _pump(self, depth: float, fill: bool = False) -> np.ndarray:
        """Build a bar-length sidechain envelope triggered at actual kick steps."""
        env = np.ones(self.bar, dtype=np.float32)
        kicks = KICK_PATTERNS.get(self.kit_name, (0, 4, 8, 12))
        ramp = max(1, int(self.sr * 0.003))
        hit_len = min(self.bar, 4 * self.step)
        idx = np.arange(hit_len, dtype=np.float32)
        duck = 1.0 - depth * np.exp(-idx / self.sr * 14.0) * np.minimum(1.0, idx / ramp)
        for at in kicks:
            if fill and at >= 12:
                continue
            pos = at * self.step
            take = min(hit_len, self.bar - pos)
            if take > 0:
                env[pos : pos + take] = np.minimum(env[pos : pos + take], duck[:take])
        return env

    def write(self, out: wave.Wave_write, *, stems: bool = False) -> None:
        out.setnchannels(6 if stems else 2)
        out.setsampwidth(2)
        out.setframerate(self.sr)
        self.checkpoint()
        drums = self.drums()
        self.checkpoint()
        bass = self.bass()
        self.checkpoint()
        *lead, left, right = self.music(split=stems)
        self.checkpoint()

        # Subtle warm vinyl crackle on clean Lo-Fi / Jazz-Hop tracks
        if self.kit_name in ("lofi", "jazzhop") and self.song.degradation < 0.35:
            raw_noise = synth._noise(self.total, self.song.seed & 0xFFFF)
            dust = synth._highpass(raw_noise, 5200.0, self.sr)
            clicks = np.where(np.abs(dust) > 0.72, dust * 0.018, 0.0).astype(np.float32)
            left += clicks
            right += clicks

        fade = min(self.total, int(self.sr * 0.35))
        if fade > 0:
            ramp = np.linspace(1.0, 0.0, fade, dtype=np.float32)
            for bus in (drums, bass, *lead, left, right):
                bus[-fade:] *= ramp

        pump_depth = _KIT_PUMP.get(self.kit_name, 0.65)
        pump_normal = self._pump(pump_depth, fill=False)
        pump_fill = self._pump(pump_depth, fill=True)
        bars = self.song.bars
        for start in range(0, self.total, self.bar):
            self.checkpoint()
            end = min(self.total, start + self.bar)
            index = start // self.bar
            d = drums[start:end]
            b = bass[start:end]
            lt = left[start:end]
            rt = right[start:end]
            can_pump = (
                index < len(bars)
                and bars[index].kick
                and pump_depth >= 0.22
                and (end - start) == self.bar
            )
            if stems:
                # Interleaved drums, bass, lead L/R, chords L/R. Keep 12 dB
                # headroom before the client's gain controls and tanh master.
                envelope = (pump_fill if bars[index].fill else pump_normal) if can_pump else 1.0
                frame = np.empty((end - start, 6), dtype="<i2")
                for channel, bus in enumerate((drums, bass, *lead, left, right)):
                    samples = bus[start:end] * (MASTER * 8192)
                    if channel:
                        samples *= envelope
                    frame[:, channel] = np.clip(np.rint(samples), -32768, 32767)
                out.writeframes(frame.tobytes())
                continue
            if can_pump:
                pump = pump_fill if bars[index].fill else pump_normal
                mix_l = np.tanh(MASTER * (d + (b + lt) * pump))
                mix_r = np.tanh(MASTER * (d + (b + rt) * pump))
            else:
                mix_l = np.tanh(MASTER * (d + b + lt))
                mix_r = np.tanh(MASTER * (d + b + rt))

            stereo = np.empty((end - start) * 2, dtype="<i2")
            stereo[0::2] = (mix_l * 32000.0).astype("<i2")
            stereo[1::2] = (mix_r * 32000.0).astype("<i2")
            out.writeframes(stereo.tobytes())


def render_wav(
    song: Song, is_cancelled: Callable[[], bool] | None = None, *, stems: bool = False
) -> bytes:
    def checkpoint() -> None:
        if is_cancelled is not None and is_cancelled():
            raise RenderCancelled

    checkpoint()
    with BytesIO() as data:
        with wave.open(data, "wb") as out:
            _Renderer(song, SAMPLE_RATE, checkpoint).write(out, stems=stems)
        result = data.getvalue()
        checkpoint()
        return result
