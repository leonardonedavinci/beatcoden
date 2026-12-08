"""Export a :class:`~codemusic.compose.Song` to a standard Format-1 MIDI file.

Zero external dependencies: writes raw Standard MIDI File (SMF) binary chunks
with separate tracks for Lead, Bass, Chords and Drums so developers can open
their code's score directly in Ableton, FL Studio, Logic or GarageBand.
"""

from __future__ import annotations

import struct

from .compose import STEPS, Song
from .drums import (
    SAMPLE_RATE,
    drum_hit_offset,
    drum_pattern,
    drum_transitions,
    final_drum_hits,
    swing_samples,
)

TPB = 480  # ticks per quarter note
STEP_TICKS = TPB // 4  # 120 ticks per 16th note

# General MIDI program numbers (0-based) matched to each sound kit:
# (lead_program, bass_program, pad_program)
_GM_PROGRAMS: dict[str, tuple[int, int, int]] = {
    "lofi": (4, 33, 4),  # Electric Piano 1, Finger Bass, Rhodes
    "jazzhop": (4, 32, 5),  # Rhodes, Acoustic Bass, Electric Piano 2
    "house": (81, 38, 90),  # Saw Lead, Synth Bass 1, Polysynth
    "techno": (81, 38, 89),  # Saw Lead, Synth Bass 1, Warm Pad
    "electro": (80, 38, 89),  # Square Lead, Synth Bass 1, Warm Pad
    "industrial": (80, 39, 95),  # Square/Dist Lead, Synth Bass 2, Sweep Pad
    "cinematic": (0, 43, 48),  # Acoustic Grand, Contrabass, String Ensemble 1
    "synthwave": (81, 38, 90),  # Saw Lead, Synth Bass 1, Polysynth
    "pluck_garage": (4, 38, 49),  # Electric Piano, Sub Bass, Strings 2
    "idm_pluck": (46, 32, 48),  # Orchestral Harp, Acoustic Bass, Strings 1
    "dnb": (81, 38, 89),  # Lead, Sub/Synth Bass, Warm Pad
    "chiptune": (80, 80, 80),  # Square Lead (8-bit)
    "ambient": (11, 39, 94),  # Vibraphone/Bell, Synth Bass 2, Halo Pad
}

_GM_DRUMS = {
    "kick": (36, 120, 60),
    "snare": (38, 250, 40),
    "clap": (39, 238, 60),
    "hat": (42, 460, 40),
    "open_hat": (46, 500, 60),
    "crash": (49, 460, 120),
    "perc": (37, 425, 40),
}


def _vlq(value: int) -> bytes:
    """Encode non-negative integer as MIDI variable-length quantity."""
    value = max(0, int(value))
    out = [value & 0x7F]
    value >>= 7
    while value:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.reverse()
    return bytes(out)


def _track_chunk(events: list[tuple[int, bytes]], name: str) -> bytes:
    """Sort absolute-tick MIDI events and pack into an MTrk chunk."""
    body = bytearray()
    name_bytes = name.encode("ascii", errors="ignore")
    body.extend(b"\x00\xff\x03" + _vlq(len(name_bytes)) + name_bytes)

    # Sort by tick, placing note-offs before note-ons at identical ticks.
    events.sort(key=lambda item: (item[0], 0 if (item[1][0] & 0xF0) == 0x80 else 1))
    cursor = 0
    for tick, data in events:
        delta = max(0, tick - cursor)
        body.extend(_vlq(delta))
        body.extend(data)
        cursor = max(cursor, tick)

    body.extend(b"\x00\xff\x2f\x00")  # End of Track
    return b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def render_midi(song: Song) -> bytes:
    """Serialize ``song`` into a complete multi-track Format-1 `.mid` byte string."""
    lead_prog, bass_prog, pad_prog = _GM_PROGRAMS.get(song.kit, (81, 38, 89))
    us_per_beat = max(1, round(60_000_000 / song.bpm))
    step_ms = 60_000.0 / song.bpm / 4.0
    step_samples = max(1, round(SAMPLE_RATE * 60.0 / song.bpm / 4))
    swing_ticks = round(swing_samples(song.kit, SAMPLE_RATE) * STEP_TICKS / step_samples)

    # Track 0: Tempo & time signature
    tempo_events: list[tuple[int, bytes]] = [
        (0, b"\xff\x58\x04\x04\x02\x18\x08"),  # 4/4
        (0, b"\xff\x51\x03" + us_per_beat.to_bytes(3, "big")),
    ]

    # Track 1: Lead (channel 0)
    lead_events: list[tuple[int, bytes]] = [(0, bytes([0xC0, lead_prog]))]
    for note in song.lead:
        jitter_ticks = round((note.jitter_ms / step_ms) * STEP_TICKS)
        swing = swing_ticks if note.step % 2 else 0
        start = max(0, note.step * STEP_TICKS + jitter_ticks + swing)
        dur = max(30, note.steps * STEP_TICKS)
        midi_pitch = max(0, min(127, note.midi))
        vel = max(25, min(127, round(note.velocity * 115)))
        lead_events.append((start, bytes([0x90, midi_pitch, vel])))
        lead_events.append((start + dur, bytes([0x80, midi_pitch, 0])))

    # Track 2: Bass (channel 1)
    bass_events: list[tuple[int, bytes]] = [(0, bytes([0xC1, bass_prog]))]
    for bnote in song.bass:
        jitter_ticks = round((bnote.jitter_ms / step_ms) * STEP_TICKS)
        swing = swing_ticks if bnote.step % 2 else 0
        start = max(0, bnote.step * STEP_TICKS + jitter_ticks + swing)
        dur = max(20, round(bnote.gate * STEP_TICKS))
        midi_pitch = max(0, min(127, bnote.midi))
        vel = 112 if bnote.accent else 88
        bass_events.append((start, bytes([0x91, midi_pitch, vel])))
        bass_events.append((start + dur, bytes([0x81, midi_pitch, 0])))

    # Track 3: Chords / Pads (channel 2)
    chord_events: list[tuple[int, bytes]] = [(0, bytes([0xC2, pad_prog]))]
    chord_base = song.bass_root + 24
    bar_ticks = STEPS * STEP_TICKS
    for idx, bar in enumerate(song.bars):
        if not bar.pad:
            continue
        start = idx * bar_ticks
        vel = max(35, min(105, round(bar.pad * 85)))
        for p in song.triad(idx, chord_base):
            mp = max(0, min(127, p))
            chord_events.append((start, bytes([0x92, mp, vel])))
            chord_events.append((start + bar_ticks - 10, bytes([0x82, mp, 0])))

    # Track 4: Drums (GM channel 9 = Percussion)
    drum_events: list[tuple[int, bytes]] = []

    def drum(tick: int, voice: str, gain: float) -> None:
        pitch, velocity_scale, duration = _GM_DRUMS[voice]
        velocity = max(1, min(127, round(gain * velocity_scale)))
        drum_events.append((tick, bytes([0x99, pitch, velocity])))
        drum_events.append((tick + duration, bytes([0x89, pitch, 0])))

    for idx, bar in enumerate(song.bars):
        base = idx * bar_ticks
        for at, voice, gain in drum_pattern(song, bar):
            samples = drum_hit_offset(song, at, voice, idx, step_samples, SAMPLE_RATE)
            if samples is not None:
                drum(base + round(samples * STEP_TICKS / step_samples), voice, gain)
        for samples, voice, gain in drum_transitions(song, bar, step_samples):
            if voice in _GM_DRUMS:
                drum(base + round(samples * STEP_TICKS / step_samples), voice, gain)
    for voice, gain in final_drum_hits(song):
        drum(len(song.bars) * bar_ticks, voice, gain)

    tracks = [
        _track_chunk(tempo_events, "Tempo"),
        _track_chunk(lead_events, "Code Lead"),
        _track_chunk(bass_events, "Code Bass"),
        _track_chunk(chord_events, "Harmony"),
        _track_chunk(drum_events, "Drums"),
    ]
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), TPB)
    return header + b"".join(tracks)
