from assistant.actions import apps
from assistant.contracts import Target, Context

T = Target(11, 2, "notepad")
OPEN = {"action": "open_app", "app": T.app}


def test_delayed_focus(monkeypatch):
    import win32gui
    seen = iter([0, 0, T.hwnd])
    monkeypatch.setattr(apps, "_identify", lambda _: T)
    monkeypatch.setattr(apps, "foreground", lambda: None)
    monkeypatch.setattr(win32gui, "IsIconic", lambda _: False)
    monkeypatch.setattr(win32gui, "IsWindowVisible", lambda _: True)
    monkeypatch.setattr(win32gui, "GetForegroundWindow", lambda: next(seen))
    monkeypatch.setattr(win32gui, "SetForegroundWindow", lambda _: None)
    assert apps.restore(T)


def test_stop_during_focus(monkeypatch):
    import win32gui
    ctx = Context("id", "voice")
    monkeypatch.setattr(apps, "_identify", lambda _: T)
    monkeypatch.setattr(apps, "targets", lambda _: [T])
    monkeypatch.setattr(apps, "foreground", lambda: None)
    monkeypatch.setattr(win32gui, "IsIconic", lambda _: False)
    monkeypatch.setattr(win32gui, "SetForegroundWindow", lambda _: ctx.stop.set())
    assert apps.window(OPEN, ctx).status == "cancelled"


def test_duplicate_alias(monkeypatch):
    monkeypatch.setattr(apps, "_registry", lambda: {
        app: apps.App(("editor",), ()) for app in ("notepad", "vscode")})
    assert apps.aliases()["editor"] == ["notepad", "vscode"]


def test_unknown(monkeypatch):
    monkeypatch.setattr(apps, "registered", lambda _: False)
    assert apps.window(OPEN, Context("id", "text")).status == "failed"


def test_open(monkeypatch):
    ctx = Context("id", "text")
    calls = []
    windows = [T]
    monkeypatch.setattr(apps, "registered", lambda _: True)
    monkeypatch.setattr(apps, "launch", calls.append)
    monkeypatch.setattr(apps, "targets", lambda _: windows)
    monkeypatch.setattr(apps, "_identify", lambda _: T)
    monkeypatch.setattr(apps, "restore", lambda t, stop: t == T)
    assert apps.window(OPEN, ctx).target == T
    assert not calls
    windows.append(Target(12, 2, "notepad"))
    assert apps.window(OPEN, ctx).status == "failed"
    windows.clear()
    assert apps.window(OPEN, ctx, timeout=0).status == "unverified"
    assert calls == ["notepad"]


def test_stale_window(monkeypatch):
    monkeypatch.setattr(apps, "registered", lambda _: True)
    monkeypatch.setattr(apps, "targets", lambda _: [T])
    monkeypatch.setattr(apps, "_identify", lambda _: Target(T.hwnd, 99, "notepad"))
    assert apps.window(OPEN, Context("id", "text")).status == "failed"


def test_close_to_tray(monkeypatch):
    import win32gui
    monkeypatch.setattr(apps, "_identify", lambda _: T)
    monkeypatch.setattr(win32gui, "IsWindowVisible", lambda _: True)
    assert not apps._changed(T, "close_app")
    monkeypatch.setattr(win32gui, "IsWindowVisible", lambda _: False)
    assert apps._changed(T, "close_app")


def test_close_prompt(monkeypatch):
    monkeypatch.setattr(apps, "registered", lambda _: True)
    monkeypatch.setattr(apps, "targets", lambda _: [T])
    monkeypatch.setattr(apps, "_identify", lambda _: T)
    calls = []
    monkeypatch.setattr(apps, "_change", lambda t, a: calls.append(a))
    clock = iter([0, 3])
    from types import SimpleNamespace
    monkeypatch.setattr(apps, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    result = apps.window(dict(OPEN, action="close_app"), Context("id", "text"))
    assert result.status == "unverified" and calls == ["close_app"]
