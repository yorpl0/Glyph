from threading import Event
from types import SimpleNamespace
import wave

import pytest

from assistant import speech

PCM = b"\x00\x10" * 16000


def test_live_gpu_fallback_and_hints(monkeypatch):
    monkeypatch.delenv("ASSISTANT_DEVICE", raising=False)
    calls = []
    def fake(pcm,stop,**kw):
        calls.append(kw["device"])
        assert "Lifafa" in kw["hint"]
        if kw["device"]=="cuda":
            raise RuntimeError("GPU unavailable")
        return "play Lifafa"
    monkeypatch.setattr(speech, "transcribe", fake)
    voice = speech.Recognizer("small", vocabulary="Lifafa")
    assert voice(PCM,Event()) == "play Lifafa"
    assert voice(PCM,Event()) == "play Lifafa"
    assert calls == ["cuda", "cpu", "cpu"]
    assert speech.Recognizer("small", gaming=True).device=="cpu"
    assert speech.Recognizer("moonshine").device=="cpu"
    stop = Event()
    stop.set()
    assert voice(PCM,stop) == "" and len(calls)==3


def test_gpu_decode_options(monkeypatch):
    def decode(audio, **kw):
        assert kw["beam_size"] == 3 and kw["temperature"] == 0
        assert kw["vad_filter"] and not kw["condition_on_previous_text"]
        return [],None
    assert speech.transcribe(PCM,Event(),device="cuda",engine=SimpleNamespace(transcribe=decode))==""


def test_silence_and_cancel(monkeypatch):
    stop = Event()
    monkeypatch.setattr(speech, "_engine", lambda *a: pytest.fail("unexpected model load"))
    for data in (b"", bytes(4096), b"\x04\x00" * 200):
        assert speech.transcribe(data, stop) == ""
    with pytest.raises(ValueError):
        speech.transcribe(b"0", stop)
    stop.set()
    assert speech.transcribe(PCM, stop) == ""


def test_engine_and_late_cancellation(monkeypatch):
    stop = Event()
    def transcribe(audio, **kwargs):
        assert kwargs["vad_filter"] and kwargs["initial_prompt"] == "Code"
        assert len(audio) == 16000
        return [SimpleNamespace(text="  Open VS Code ")], None
    engine = SimpleNamespace(transcribe=transcribe)
    assert speech.transcribe(PCM, stop, engine=engine, hint="Code") == "Open VS Code"
    def cancel(*a, **kw):
        stop.set()
        return [SimpleNamespace(text="Cancel")], None
    engine.transcribe = cancel
    assert speech.transcribe(PCM, stop, engine=engine) == ""
    stop.clear()
    monkeypatch.setattr(speech, "_engine", lambda *a: (_ for _ in ()).throw(FileNotFoundError()))
    with pytest.raises(RuntimeError, match="Typed input"):
        speech.transcribe(PCM, stop)


def test_evaluate(tmp_path, monkeypatch):
    path = tmp_path / "sample.wav"
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", ""))
        f.writeframes(PCM)
    monkeypatch.setattr(speech, "transcribe", lambda *a, **kw: "VS Code 50")
    report = speech.evaluate([dict(file=path, app="VS Code", number="5")] * 4, "fake", "cpu")
    assert report["matches"]["app"] == [4,4]
    assert report["matches"]["number"] == [0,4]
    assert report["p95_ms"] is not None
