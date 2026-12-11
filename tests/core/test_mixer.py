import wave
from io import BytesIO

import numpy as np
import pytest

from codemusic.core.analyze import analyze_text
from codemusic.core.compose import compose_score
from codemusic.core.render import SAMPLE_RATE, RenderCancelled, render_wav


@pytest.mark.parametrize("language", ["javascript", "python", "rust", "sql", "abap"])
def test_stems_preserve_timing_and_reconstruct_stereo(language):
    song = compose_score(analyze_text(b"answer = 42\n" * 17, language_hint=language))
    stereo = render_wav(song)
    stems = render_wav(song, stems=True)
    assert stems == render_wav(song, stems=True)
    with wave.open(BytesIO(stems)) as reader:
        assert reader.getnchannels() == 6
        assert reader.getframerate() == SAMPLE_RATE
        assert reader.getsampwidth() == 2
        assert reader.getnframes() * 4 == len(stereo) - 44
    data = np.frombuffer(stems, dtype="<i2", offset=44).reshape(-1, 6).astype("float32")
    assert np.all(np.max(np.abs(data), axis=0) > 0)
    # Match the browser's four unity gains, stereo routing and soft clipping.
    mix = data[:, :2].sum(axis=1, keepdims=True) + data[:, 2:4] + data[:, 4:6]
    master = 32000 * np.tanh(mix / 8192)
    reference = np.frombuffer(stereo, dtype="<i2", offset=44).reshape(-1, 2)
    # Four quantized inputs can each add half a step before the final tanh.
    assert np.max(np.abs(master - reference)) < 9


def test_stem_render_can_be_cancelled():
    song = compose_score(analyze_text(b"x = 1"))
    with pytest.raises(RenderCancelled):
        render_wav(song, lambda: True, stems=True)
