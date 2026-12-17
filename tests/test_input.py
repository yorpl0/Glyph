from types import SimpleNamespace
import sys
import pytest

from assistant.actions import input
from assistant.contracts import Context, Target

T = Target(1, 2, "notepad")


def test_focus_theft(monkeypatch):
    monkeypatch.setattr(input.apps, "foreground", lambda: None)
    assert input.perform(dict(action="click"), Context("id", "text", T)).status == "failed"


def test_literal_and_focus(monkeypatch):
    typed = []
    monkeypatch.setattr(input, "_literal", typed.append)
    monkeypatch.setattr(input, "_text_value", lambda: "".join(typed))
    monkeypatch.setattr(input, "_focus_id", lambda *a, **kw: 1)
    ctx = Context("id", "text", T)
    assert input._type("{+}😊", T, ctx.stop).status == "verified"
    assert "".join(typed) == "{+}😊"
    typed.clear()
    monkeypatch.setattr(input, "_focus_id", lambda *a, **kw: 2 if typed else 1)
    assert input._type("abc", T, ctx.stop).status == "failed"
    assert typed == ["a"]


def test_password(monkeypatch):
    monkeypatch.setattr(input.apps, "foreground", lambda: T)
    monkeypatch.setattr(input, "_focused", lambda: SimpleNamespace(element=SimpleNamespace(CurrentIsPassword=True)))
    assert input._focus_id(T) is None


def test_keys(monkeypatch):
    ctx = Context("id", "text", T)
    calls = []
    fake = SimpleNamespace(press=lambda k: ctx.stop.set(), release=calls.append)
    monkeypatch.setattr(input, "_focus_id", lambda target: 1)
    monkeypatch.setattr(input, "_keyboard", lambda: (fake, SimpleNamespace(ctrl="ctrl")))
    assert input.shortcut(["ctrl", "s"], T, ctx.stop).status == "cancelled"
    assert calls == ["ctrl"]
    assert input.shortcut(["nope"], T, ctx.stop).status == "failed"


def test_offscreen(monkeypatch):
    monkeypatch.setattr(input.apps, "foreground", lambda: T)
    monkeypatch.setattr(input, "_mouse", lambda: (None, None))
    monkeypatch.setattr(input, "_on_screen", lambda point: False)
    ctx = Context("id", "text", T)
    assert input.perform(dict(action="move", x=-10000, y=0), ctx).status == "failed"


@pytest.mark.parametrize("count", [0, 2])
def test_missing_or_ambiguous_control(monkeypatch, count):
    window = SimpleNamespace(descendants=lambda **kw: [object()] * count)
    desktop = SimpleNamespace(window=lambda **kw: window)
    monkeypatch.setitem(sys.modules, "pywinauto", SimpleNamespace(Desktop=lambda **kw: desktop))
    with pytest.raises(ValueError):
        input.resolve(T, {"control_type": "Button", "name": "Confirm"})
