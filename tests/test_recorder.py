from types import SimpleNamespace
import pytest
from assistant import recorder
from assistant.contracts import Target, Context

T = Target(1, 2, "notepad")


def test_draft_and_replay(monkeypatch):
    rec = recorder.Recorder()
    rec._halt.clear()
    rec._target = T
    monkeypatch.setattr(recorder.apps, "foreground", lambda: T)
    mouse_calls = []
    mouse = SimpleNamespace(press=mouse_calls.append, release=mouse_calls.append)
    info = SimpleNamespace(automation_id="test", control_type="Button", runtime_id=1,
                           element=SimpleNamespace(CurrentIsPassword=False))
    adapter = recorder.input
    monkeypatch.setattr(adapter, "_under", lambda *args: True)
    monkeypatch.setattr(adapter, "_at", lambda p: info)
    monkeypatch.setattr(adapter, "_focused", lambda: info)
    monkeypatch.setattr(adapter, "resolve", lambda *args: (40, 40))
    monkeypatch.setattr(adapter, "_mouse", lambda: (mouse, SimpleNamespace(left=1)))
    rec._append((4, 5), "click", "left")
    rec._append(None, "shortcut", ("ctrl", "alt", "esc"))
    rec._append((9, 1), "scroll", 1)
    rec._append((9, 1), "scroll", 1)
    steps = rec.stop()["steps"]
    assert len(steps) == 2 and steps[1]["amount"] == 2 and not mouse_calls
    assert steps[0]["selector"] == {"auto_id": "test", "control_type": "Button"}
    assert adapter.perform(steps[0], Context("id", "routine", T)).status == "verified"
    assert mouse.position == (40, 40)
    info.element.CurrentIsPassword = True
    with pytest.raises(ValueError):
        recorder._selector(T, (1, 1))


def test_recording_boundary(monkeypatch):
    rec = recorder.Recorder()
    monkeypatch.setattr(recorder.apps, "foreground", lambda: None)
    with pytest.raises(ValueError):
        rec.start(T)
    rec._target = T
    rec._halt.clear()
    rec._append((1, 2), "click", "left")
    assert not rec.recording
    rec.discard()
    assert rec.stop() == {"steps": []}
