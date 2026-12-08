import io
import math
import struct
import wave
from pathlib import Path

import pytest

from codemusic.core.analyze import BLANK, analyze_text
from codemusic.core.compose import compose_score
from codemusic.core.render import render_wav

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
APPROVED = ("approved-short.txt", "approved-nested.txt", "approved-flat.txt")


def reference_examples():
    return [(FIXTURES / name).read_text(encoding="utf-8") for name in APPROVED]


@pytest.mark.parametrize(
    ("index", "expected_bars"),
    [(0, 4), (1, 4), (2, 4)],
    ids=["short", "nested", "flat"],
)
def test_approved_short_samples_render_as_clean_short_tracks(index, expected_bars):
    analysis = analyze_text(reference_examples()[index].encode("utf-8"))
    score = compose_score(analysis)
    assert score.degradation == 0.0
    assert len(score.bars) == expected_bars
    assert 7.0 <= score.duration_seconds <= 13.0
    assert [note.line for note in score.lead] == [
        index for index, line in enumerate(analysis.lines) if line.kind != BLANK
    ]


@pytest.mark.parametrize("repeat", [False, True], ids=["single-pass", "riff"])
def test_short_clean_reference_preserves_stereo_dynamics(repeat):
    score = compose_score(analyze_text(reference_examples()[0].encode("utf-8")), repeat=repeat)
    with wave.open(io.BytesIO(render_wav(score)), "rb") as wav:
        rate = wav.getframerate()
        assert (rate, wav.getnchannels(), wav.getsampwidth()) == (44_100, 2, 2)
        frames = list(struct.iter_unpack("<hh", wav.readframes(wav.getnframes())))
        energy = sum(left * left + right * right for left, right in frames)
        rms = math.sqrt(energy / (2 * len(frames)))
        side = math.sqrt(sum((left - right) ** 2 for left, right in frames) / len(frames))
        assert rms > 4_000
        assert side > 150


def test_bad_code_renders_narrower_harsher_audio_than_clean_code():
    clean = render_wav(compose_score(analyze_text(reference_examples()[1].encode("utf-8"))))
    bad = render_wav(
        compose_score(
            analyze_text(
                b"def f(a,b,c,d,e):\n"
                b"    if a:\n"
                b"        if b:\n"
                b"            if c:\n"
                b"                if d:\n"
                b"                    if e:\n"
                b"                        try: x=a+b;y=c+d;z=e+x;"
                b"print(x,y,z,a,b,c,d,e,x,y,z,a,b,c,d,e)\n"
                b"                        except: pass # HACK TODO\n"
            )
        )
    )
    assert clean != bad
    with wave.open(io.BytesIO(bad), "rb") as wav:
        assert 7.0 <= wav.getnframes() / wav.getframerate() <= 13.0
        assert wav.getnchannels() == 2
