from types import SimpleNamespace
import sys
import pytest

from assistant.actions import system
from assistant.contracts import Context


@pytest.mark.parametrize("value", [0, 100, -1, 101, True, 0.5])
def test_volume(monkeypatch, value):
    calls = []
    fake = SimpleNamespace(SetMasterVolumeLevelScalar=lambda v, _: calls.append(v),
                           GetMasterVolumeLevelScalar=lambda: calls[0])
    monkeypatch.setattr(system, "_endpoint", lambda: fake)
    result = system.system(dict(action="set_volume", value=value), Context("id", "text"))
    if type(value) is int and value in (0, 100):
        assert result.status == "verified" and calls == [value / 100]
    else:
        assert result.status == "failed" and not calls


def test_devices_missing(monkeypatch):
    monkeypatch.setattr(system, "_endpoint", lambda: None)
    monkeypatch.setitem(sys.modules, "screen_brightness_control", SimpleNamespace(list_monitors=lambda: []))
    for action in ("set_volume", "set_brightness"):
        assert system.system(dict(action=action, value=10), Context("id", "text")).status == "failed"


def test_external_effects(monkeypatch):
    calls = []
    monkeypatch.setattr(system, "_power", calls.append)
    monkeypatch.setattr(system, "_media", calls.append)
    for step in [dict(action="power", mode="sleep"), dict(action="media", key="next")]:
        assert system.system(step, Context("id", "text")).status == "unverified"
    assert calls == ["sleep", "next"]
