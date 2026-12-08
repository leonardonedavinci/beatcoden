"""Verify bundled CC0-1.0 hybrid sample pack loading and deterministic synthesis."""

import numpy as np
import pytest

from codemusic.core import samples, synth
from codemusic.core.analyze import analyze_text
from codemusic.core.compose import compose_score
from codemusic.core.render import SAMPLE_RATE, render_wav


def test_sample_pack_provides_drums_and_pitched_instruments():
    assert samples.drum_sample("chiptune", "kick", SAMPLE_RATE) is None
    for kit in (
        "lofi", "jazzhop", "house", "synthwave", "techno",
        "electro", "industrial", "dnb", "cinematic", "idm_pluck",
    ):
        hit = samples.drum_sample(kit, "kick", SAMPLE_RATE)
        assert hit is not None and hit.size > 0 and float(np.max(np.abs(hit))) > 0.2

    for inst in ("piano", "harp", "strings", "pizzbass", "arcobass", "horn"):
        note = samples.pitched_sample(inst, 220.0, SAMPLE_RATE // 2, SAMPLE_RATE)
        assert note is not None and note.size == SAMPLE_RATE // 2
        assert float(np.max(np.abs(note))) > 0.1


@pytest.mark.parametrize("lang", ["python", "kotlin", "haskell", "java", "c", "rust", "asm"])
def test_hybrid_render_is_deterministic_across_genres(lang):
    code = (
        b"def play(steps):\n    for i in range(steps):\n"
        b"        if i % 2 == 0:\n            return i\n"
    )
    analysis = analyze_text(code, language_hint=lang)
    score = compose_score(analysis)
    first = render_wav(score)
    second = render_wav(score)
    assert first == second
    assert len(first) > 44_100


def test_synth_pitched_samples_respect_degradation_grit():
    clean = synth.lead(SAMPLE_RATE, 440.0, 11_025, "code", grit=0.0, kit="lofi")
    degraded = synth.lead(SAMPLE_RATE, 440.0, 11_025, "code", grit=0.8, kit="lofi")
    assert clean.shape == degraded.shape
    assert not np.array_equal(clean, degraded)
