"""The reading voices mixed of two of the model's own (`app.voice.worker.MIXES`). No model."""

import struct
from array import array
from types import SimpleNamespace

import pytest

from app.voice import worker

# Ten voices as the model's file has them: 2 x 3 numbers of each, then 1 x 2 of each.
FIRST, SECOND = [[at] * 6 for at in range(10)], [[at, 100 + at] for at in range(10)]


def whole(first, second) -> bytes:
    floats = array("f", [one for part in (first, second) for voice in part for one in voice])
    return struct.pack("<6q", len(first), 2, 3, len(second), 1, 2) + floats.tobytes()


def test_each_mix_is_half_and_half_of_two_after_the_models_own():
    halves = [(one + other) / 2 for one, other in worker.MIXES]
    assert halves[:2] == [0.5, 1.5] and len(halves) == 12
    assert worker.with_mixes(whole(FIRST, SECOND)) == whole(
        FIRST + [[half] * 6 for half in halves], SECOND + [[half, 100 + half] for half in halves]
    )


@pytest.mark.parametrize("written", [True, False])
def test_a_mixed_voice_that_cannot_be_made_is_read_by_its_first(monkeypatch, tmp_path, written):
    at = tmp_path / "reading"
    at.mkdir()
    (at / "voice.bin").write_bytes(whole(FIRST, SECOND))
    if not written:
        (at / "voices-mixed.new").mkdir()  # (a file cannot be written there)
    opened, asked = [], []

    def generate(_text, how):
        asked.append(how.sid)
        raise worker.Failed("enough")

    sherpa = SimpleNamespace(
        OfflineTtsConfig=lambda: SimpleNamespace(model=SimpleNamespace(), validate=lambda: True),
        OfflineTtsSupertonicModelConfig=lambda *files: opened.append(files),
        OfflineTts=lambda _: SimpleNamespace(generate=generate),
        GenerationConfig=SimpleNamespace,
    )
    monkeypatch.setattr(worker.Sherpa, "_package", staticmethod(lambda _: sherpa))
    speech = worker.Sherpa(tmp_path)
    for voice in (9, 10, 21):
        with pytest.raises(worker.Failed, match="enough"):
            speech.say("Hi.", "en", voice)
    ((*others, voices),) = opened
    assert len(others) == 6
    assert voices == str(at / ("voices-mixed.bin" if written else "voice.bin"))
    assert asked == ([9, 10, 21] if written else [9, 0, 4])
    if written:
        assert (at / "voices-mixed.bin").stat().st_size == 48 + 22 * 8 * 4
        assert not (at / "voices-mixed.new").exists()
