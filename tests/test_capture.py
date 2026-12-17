from contextlib import contextmanager
from threading import Event

import pytest

from assistant.capture import Capture


def test_mic_preference_and_no_wrong_device(monkeypatch):
    from assistant.capture import microphones, _stream
    import sounddevice as sd
    monkeypatch.setattr(sd, "query_hostapis", lambda: [
        {"name": "Windows DirectSound"}, {"name": "Windows WASAPI"}])
    monkeypatch.setattr(sd, "query_devices", lambda: [
        {"name": "Headset", "max_input_channels": 1, "hostapi": host}
        for host in (0, 1)])
    assert microphones()["Headset"] == [1, 0]
    with pytest.raises(OSError, match="Reconnect"):
        with _stream(None, "Disconnected"):
            pytest.fail("Should not switch microphones")


def test_meter():
    levels = []
    @contextmanager
    def stream(callback):
        callback(b"\x00\x80", 1, None, False)
        cap.released.set()
        yield
    cap = Capture(lambda _: None, None, None, lambda _: None,
                  stream=stream, on_level=levels.append)
    cap._record()
    assert levels == [32768]


def test_clip_is_immutable_and_sent_before_device_close():
    events = []
    @contextmanager
    def stream(callback):
        callback(b"ab", 1, None, False)
        cap.released.set()
        yield
        callback(b"cd", 1, None, True)
        events.append("closed")
    cap = Capture(events.append, None, None, events.append, events.append, stream=stream)
    cap._record()
    assert events == [True, False, b"ab", "closed"]


@pytest.mark.parametrize("operation", ["release", "stop", "close", "overflow"])
def test_voice(operation):
    ready = Event()
    calls = []
    @contextmanager
    def stream(callback):
        callback(b"xx", 1, None, operation == "overflow")
        ready.set()
        yield
    cap = Capture(calls.append, None, lambda: calls.append("stop"),
                  calls.append, calls.append, stream=stream)
    cap._press("f8")
    cap._press("f8")
    assert ready.wait(1)
    if operation == "release":
        cap._release("f8")
        cap._release("f8")
    if operation == "stop":
        for key in ("ctrl_l", "alt_l", "esc"):
            cap._press(key)
    if operation == "close":
        cap.close()
    cap.worker.join(1)
    assert not cap.worker.is_alive()
    assert calls.count(b"xx") == int(operation == "release")
    assert True in calls and False in calls
    if operation == "stop":
        assert "stop" in calls
    if operation == "overflow":
        assert "interrupted" in calls[-1]


@pytest.mark.parametrize("failure", [PermissionError(), OSError()])
def test_mic_failure_keeps_shortcuts(failure):
    def unavailable(callback):
        raise failure
    errors, seen = [], []
    cap = Capture(None, lambda: seen.append("bar"), lambda: seen.append("stop"),
                  lambda value: None, errors.append, stream=unavailable)
    cap._press("f8")
    cap.worker.join(1)
    cap._release("f8")
    cap._press("ctrl")
    cap._press("space")
    cap._release("space")
    cap._press("alt")
    cap._press("esc")
    assert errors and seen == ["bar", "stop"]
    with pytest.raises(ValueError):
        Capture(None, None, None, None, show="f8")
