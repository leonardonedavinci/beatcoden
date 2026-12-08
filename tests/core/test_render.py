import io
import wave
from importlib.util import find_spec

import pytest

from codemusic.core.analyze import analyze_text
from codemusic.core.compose import STEPS, TAIL_SECONDS, compose_score


@pytest.fixture
def renderer():
    assert find_spec("codemusic.core.render") is not None, "WAV renderer is missing"
    from codemusic.core import render

    return render


def test_complete_wav_has_expected_frames_and_deterministic_signal(renderer):
    score = compose_score(analyze_text(b"def f(x):\n    if x:\n        return x"))
    first = renderer.render_wav(score)
    with wave.open(io.BytesIO(first), "rb") as wav:
        frames = wav.getnframes()
        assert 6 <= frames / wav.getframerate() <= 90
        step = round(wav.getframerate() * 60 / score.bpm / 4)
        assert frames == len(score.bars) * STEPS * step + TAIL_SECONDS * wav.getframerate()
        assert wav.getnchannels() == 2
        assert len(wav.readframes(frames)) == frames * wav.getsampwidth() * wav.getnchannels()
        wav.rewind()
        samples = wav.readframes(wav.getframerate())
        assert any(samples)
    assert renderer.render_wav(score) == first


def test_short_fast_genre_respects_the_eight_second_wav_floor(renderer):
    score = compose_score(analyze_text(b'echo "hello"\n', language_hint="bash"))
    assert score.bpm >= 164

    with wave.open(io.BytesIO(renderer.render_wav(score)), "rb") as wav:
        assert 8 <= wav.getnframes() / wav.getframerate() <= 90


@pytest.mark.parametrize("cutoff", [1, 5])
def test_cancellation_prevents_returning_a_wav_before_and_during_render(renderer, cutoff):
    score = compose_score(analyze_text(b"x"))
    calls = 0

    def cancelled():
        nonlocal calls
        calls += 1
        return calls >= cutoff

    with pytest.raises(renderer.RenderCancelled):
        renderer.render_wav(score, cancelled)
    assert calls == cutoff


def test_cancellation_is_checked_before_returning_complete_bytes(renderer):
    score = compose_score(analyze_text(b"x"))
    calls = 0

    def count():
        nonlocal calls
        calls += 1
        return False

    renderer.render_wav(score, count)
    last_checkpoint = calls
    with pytest.raises(renderer.RenderCancelled):
        renderer.render_wav(score, lambda: count() or calls == last_checkpoint * 2)
