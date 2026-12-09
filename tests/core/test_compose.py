from dataclasses import replace
from importlib.util import find_spec

import pytest

from codemusic.core.analyze import BLANK, analyze_text
from codemusic.core.compose import Bar, arrange


@pytest.fixture
def compose():
    assert find_spec("codemusic.core.compose") is not None, "Score composer is missing"
    from codemusic.core.compose import compose_score

    return compose_score


@pytest.mark.parametrize(
    ("kit", "kicks", "claps", "snares"),
    [
        ("cinematic", [0, 6, 8, 14, 16, 22, 24, 32], [4, 12, 20, 28], [28, 29, 30, 31]),
        ("ambient", [0, 8, 16, 24, 32], [], []),
    ],
)
def test_midi_uses_wav_drum_arrangement(compose, monkeypatch, kit, kicks, claps, snares):
    from codemusic.core import midi

    pattern = (Bar("one", kick=True, clap=True), Bar("two", kick=True, clap=True, fill=True))
    song = replace(compose(analyze_text(b"x = 1")), kit=kit, bars=pattern, degradation=0.0)
    hits = {36: [], 39: [], 38: []}
    original = midi._track_chunk

    def capture(events, name):
        if name == "Drums":
            for tick, (status, pitch, _velocity) in events:
                if status == 0x99 and pitch in hits:
                    hits[pitch].append(tick // midi.STEP_TICKS)
        return original(events, name)

    monkeypatch.setattr(midi, "_track_chunk", capture)
    assert midi.render_midi(song).startswith(b"MThd")
    assert hits == {36: kicks, 39: claps, 38: snares}


@pytest.mark.parametrize(
    ("source", "expected_bars"),
    [
        (b"x", 4),
        (b"\n" * 1_999 + b"x", 4),
        (b"\n".join(f"value_{i} = {i}".encode() for i in range(20)), 8),
        (b"\n".join(f"value_{i} = {i}".encode() for i in range(50)), 16),
        ((b"x" * 49 + b"\n") * 2_000, 40),
    ],
    ids=["short", "sparse", "small", "medium", "boundary"],
)
def test_score_scales_duration_with_code_size_and_places_rhythm_and_melody(
    compose, source, expected_bars
):
    analysis = analyze_text(source)
    score = compose(analysis)
    assert 6 <= score.duration_seconds <= 90
    assert len(score.bars) == expected_bars
    assert score.bass
    assert any(bar.kick for bar in score.bars)
    voiced = [index for index, line in enumerate(analysis.lines) if line.kind != BLANK]
    played = [note.line for note in score.lead]
    if len(analysis.lines) <= sum(bar.lead for bar in score.bars) * 16:
        assert played == voiced
    else:
        assert played == sorted(set(played))
        assert set(played) <= set(voiced)
    assert 1 <= len(played) <= 40 * 16
    steps = [note.step for note in score.lead]
    assert steps == sorted(steps)
    assert min(steps) >= 0
    assert max(steps) < len(score.bars) * 16


def test_sparse_code_repeats_only_when_requested(compose):
    analysis = analyze_text(b"\n\nx\n")
    assert [note.line for note in compose(analysis).lead] == [2]

    riff = compose(analysis, repeat=True)
    assert riff.repeat
    assert len(riff.lead) >= 16
    assert {note.line for note in riff.lead} == {2}


def test_music_survives_line_endings_with_raw_source_hash_kept():
    from codemusic.core.analyze import analyze_text
    from codemusic.core.compose import compose_score
    from codemusic.core.render import render_wav

    first = analyze_text(b"value = 42\nprint(value)", "python")
    endings = (
        b"value = 42\nprint(value)\n",
        b"value = 42\r\nprint(value)\r\n",
        b"value = 42\nprint(value)\n\n",
    )
    for ending in endings:
        second = analyze_text(ending, "python")
        assert first.digest != second.digest
        assert render_wav(compose_score(first)) == render_wav(compose_score(second))


def test_text_uses_a_neutral_mix_and_genre_variants_have_distinct_bass():
    from dataclasses import replace

    from codemusic.core.analyze import analyze_text
    from codemusic.core.compose import build_breakdown, compose_score

    text = analyze_text(b"Bring in the bass after eight bars.", "text")
    song = compose_score(text)
    assert song.degradation == 0
    assert not build_breakdown(text, song)["quality"]["applicable"]

    analysis = analyze_text(b"value = 42\nprint(value)", "python")
    for first, second in [("kotlin", "swift"), ("css", "php"), ("powershell", "perl")]:
        one = compose_score(replace(analysis, language=first))
        two = compose_score(replace(analysis, language=second))
        assert [(note.step, note.midi) for note in one.bass] != [
            (note.step, note.midi) for note in two.bass
        ]


def test_short_code_is_significantly_shorter_than_long_code(compose):
    short_score = compose(analyze_text(b"def phase(step):\n    return (step % 16) / 16"))
    medium_lines = [f"def step_{i}(value):\n    return value + {i}\n".encode() for i in range(30)]
    long_lines = [f"def step_{i}(value):\n    return value + {i}\n".encode() for i in range(250)]
    medium_score = compose(analyze_text(b"\n".join(medium_lines)))
    long_score = compose(analyze_text(b"\n".join(long_lines)))
    assert short_score.duration_seconds < 15
    assert 20 < medium_score.duration_seconds < 45
    assert 60 < long_score.duration_seconds <= 90
    assert (
        short_score.duration_seconds
        < medium_score.duration_seconds
        < long_score.duration_seconds
    )


def test_score_is_deterministic_and_structure_changes_the_melody(compose):
    short = analyze_text(b"x = 1")
    nested = analyze_text(b"def f():\n    for x in y:\n        if x:\n            print(x)")
    initial = compose(short)
    rich = compose(nested)
    assert compose(short) == initial
    assert [note.midi for note in rich.lead] != [note.midi for note in initial.lead]
    assert {note.kind for note in rich.lead} == {"code", "keyword"}


def test_bad_code_introduces_audible_degradation_while_clean_code_stays_pure(compose):
    clean_source = (
        b"def night_drive(bars=8):\n"
        b"    score = []\n"
        b"    for index in range(bars):\n"
        b"        if index % 2 == 0:\n"
        b"            score.append(index)\n"
        b"    return score\n"
    )
    bad_source = (
        b"def f(a,b,c,d,e):\n"
        b"    if a:\n"
        b"        if b:\n"
        b"            if c:\n"
        b"                if d:\n"
        b"                    if e:\n"
        b"                        try: x=a+b;y=c+d;z=e+x;"
        b"print(x,y,z,a,b,c,d,e,x,y,z,a,b,c,d,e,x,y,z,a,b,c,d,e)\n"
        b"                        except: pass # HACK TODO\n"
    )
    clean_score = compose(analyze_text(clean_source))
    bad_score = compose(analyze_text(bad_source))

    assert clean_score.degradation == 0.0
    assert all(note.detune_cents == 0 and note.jitter_ms == 0.0 for note in clean_score.lead)
    assert all(note.detune_cents == 0 and note.jitter_ms == 0.0 for note in clean_score.bass)

    assert bad_score.degradation >= 0.6
    assert any(note.detune_cents != 0 for note in bad_score.lead)
    assert any(note.jitter_ms != 0.0 for note in bad_score.lead)
    assert any(note.detune_cents != 0 for note in bad_score.bass)


def test_different_languages_pick_distinct_genres_and_build_timeline(compose):
    from codemusic.core.compose import build_breakdown
    from codemusic.core.midi import render_midi

    py = analyze_text(b"def greet(name):\n    return f'hi {name}'\n")
    rs = analyze_text(b'fn main() {\n    let mut n = 1;\n    println!("{}", n);\n}\n')
    go = analyze_text(b'package main\nimport "fmt"\nfunc main() { fmt.Println(1) }\n')
    asm = analyze_text(b"section .text\nglobal _start\n_start:\n    mov eax, 1\n    int 0x80\n")
    sh = analyze_text(b"#!/bin/bash\nfor x in a b; do echo $x; done\n")

    py_song = compose(py)
    rs_song = compose(rs)
    go_song = compose(go)
    asm_song = compose(asm)
    sh_song = compose(sh)

    assert py_song.genre == "ChillSynth / Lo-Fi Beats" and py_song.kit == "lofi"
    assert rs_song.genre == "Cyberpunk / Industrial DarkSynth" and rs_song.kit == "industrial"
    assert go_song.genre == "Minimal Techno / Motorik" and go_song.kit == "techno"
    assert asm_song.genre == "8-bit Chiptune / Demoscene" and asm_song.kit == "chiptune"
    assert sh_song.genre == "Liquid Drum & Bass" and sh_song.kit == "dnb"

    midi_bytes = render_midi(py_song)
    assert midi_bytes.startswith(b"MThd")
    assert b"MTrk" in midi_bytes

    breakdown = build_breakdown(py, py_song)
    assert breakdown["language"] == "python"
    assert breakdown["genre"] == "ChillSynth / Lo-Fi Beats"
    assert breakdown["verdict"]
    assert breakdown["sections"]
    assert breakdown["timeline"]
    assert breakdown["quality"]["reasons"]


@pytest.mark.parametrize("bars", [8, 16, 24, 32, 40])
def test_long_tracks_have_one_bar_intro_and_the_melody_starts_in_bar_two(bars):
    layout = arrange(bars)

    assert len(layout) == bars
    assert [bar.section for bar in layout].count("intro") == 1
    assert layout[0].section == "intro" and not layout[0].lead
    assert layout[1].section == "main" and layout[1].lead and layout[1].crash
    assert arrange(bars) == layout


@pytest.mark.parametrize("bars", [4, 5])
def test_short_tracks_have_no_intro(bars):
    assert all(bar.section == "main" and bar.lead for bar in arrange(bars))


def test_abap_plays_eurodance_with_an_offbeat_bass(compose):
    from codemusic.core.compose import LANGUAGE_GROOVES

    source = b"REPORT zdance.\nLOOP AT lt_beats INTO DATA(ls_beat).\nENDLOOP.\n"
    song = compose(analyze_text(source))
    assert song.genre == "90s Eurodance" and song.kit == "house"
    assert 130 <= song.bpm <= 138
    assert all(groove.startswith("-") for groove in LANGUAGE_GROOVES["abap"])
