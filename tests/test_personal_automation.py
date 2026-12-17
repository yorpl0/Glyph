from datetime import datetime
from types import SimpleNamespace

import pytest

from assistant import runner, qwen
from assistant.actions import apps
from assistant.app import Engine, handlers
from assistant.contracts import Context, Result
from assistant.events import Events
from assistant.personal import Personal
from assistant.routines import Routines
from assistant.voice_rules import trigger


def build(path):
    aliases = {k: [k] for k in "spotify steam discord notepad firefox calculator".split()}
    auto = SimpleNamespace(events=Events(path, None), routines=Routines(
        path, lambda plan: runner.validate(plan, handlers(), registered=aliases.__contains__)))
    ui = SimpleNamespace(prompts=[], messages=[], runs=[], allow=True, status="verified")

    def execute(plan, *args):
        ui.runs.append(plan["steps"])
        return [Result(ui.status, "test") for s in plan["steps"]]

    ui.approve = lambda *args: ui.prompts.append(args[-1]) or ui.allow
    ui.emit = lambda _, state, msg: ui.messages.append((state, msg))
    engine = Engine(ui, auto.routines.lookup, aliases=aliases, execute=execute,
                    recognize=lambda value, stop: value, model=qwen.Qwen("Lightweight"))
    engine.personal = Personal(path, auto, engine)

    def say(text, source="voice"):
        engine.process(Context("test", source), text)
        return ui.messages[-1][0]
    return say, engine, auto, ui


@pytest.mark.parametrize("phrase", [
    "When I say gaming mode, launch Steam, close Firefox and lower the volume.",
    "when i say gaming mode open steam close firefox and lower the volume",
    "remember that gaming mode means open steam then close firefox then lower volume",
    "create routine gaming mode to launch steam, close firefox and lower volume",
])
def test_phrase(tmp_path, phrase):
    say, engine, auto, ui = build(tmp_path)
    assert say(phrase) == "done", ui.messages
    assert not ui.runs and "firefox" in ui.prompts[0]
    assert say("gaming mode") == "done"
    assert ui.runs == [[dict(action="open_app", app="steam"), dict(action="close_app", app="firefox"),
                        dict(action="adjust_volume", delta=-10)]]
    assert say("change routine gaming mode to play some drake") == "done", ui.messages
    assert say("gaming mode") == "done"
    assert ui.runs[-1] == [dict(action="music", query="drake")]


@pytest.mark.parametrize("phrase", [
    "when i say office mode open unknownapp", "when i say office mode, shutdown",
    "when i say office mode, open firefox and type hello", "every day at 29:60 open spotify",
    "when i launch unregistered, open steam", "every morning at 9, open unknown",
])
def test_no_partial_save(tmp_path, phrase):
    say, _, auto, ui = build(tmp_path)
    assert say(phrase) == "clarify"
    assert not auto.routines.names() and not auto.events.list() and not ui.runs


def test_review(tmp_path):
    say, _, auto, ui = build(tmp_path)
    ui.allow = False
    assert say("whenever my headphones connect open spotify") == "denied"
    assert say("enable learning") == "denied"
    assert not list(tmp_path.iterdir())
    ui.allow = True
    assert say("whenever my headphones connect open spotify") == "done"
    assert say("when i launch a game, minimize everything else") == "done"
    assert say("pause automation headphones connected") == "done"
    assert not auto.events.list()[0]["enabled"]
    assert say("enable automation headphones connected") == "done"
    assert say("remove automation headphones connected") == "done"
    assert len(auto.events.list()) == 1
    assert say("on game launch", "event") == "done"
    assert ui.runs == [[dict(action="minimize_for_game")]]


@pytest.mark.parametrize(("words", "expected"), [
    ("morning at nine", "09:00"), ("day at 9:30 pm", "21:30"), ("evening at six", "18:00"),
    ("day at 12 am", "00:00"), ("day at 12 p.m.", "12:00"), ("day at 23:59", "23:59"),
])
def test_clock(words, expected):
    assert trigger(f"every {words}, open firefox", {}) == ("daily", expected, "open firefox")


def test_daily(tmp_path):
    say, _, auto, ui = build(tmp_path)
    assert say("when i say work mode, open notepad and calculator") == "done"
    assert say("every morning at 9 run work mode") == "done"
    assert say("move automation work mode to 10:30") == "done"
    assert not ui.runs
    log = []
    for day in [1, 1, 2]:
        e = Events(tmp_path, lambda *args: log.append(args[0]), now=lambda: datetime(2026, 2, day, 10, 30))
        e._poll()
        e._poll()
    assert log == ["work mode"] * 2


def test_edges(tmp_path, monkeypatch):
    log, buds, windows = [], {"existing"}, {"game1"}
    monkeypatch.setattr(apps, "game", lambda n: n.startswith("game"))
    monkeypatch.setattr(apps, "registered", lambda n: n == "steam")
    e = Events(tmp_path, lambda *args: log.append(args[0]), devices=lambda: buds, visible=lambda _: windows)
    e.add("one", "headphones", "")
    e.add("two", "app", "*")
    e.add("three", "app", "steam")
    e._poll()
    assert not log
    buds.add("new")
    windows.add("steam")
    e._poll()
    assert log == ["one", "three"]
    windows.add("game2")
    e._poll()
    e._poll()
    assert log == ["one", "three", "two"]


def test_learning(tmp_path):
    say, engine, auto, ui = build(tmp_path)
    say("open steam")
    assert not list(tmp_path.iterdir())
    say("enable learning")
    ui.status = "failed"
    say("open firefox")
    assert not engine.personal.data.get("app")
    ui.status = "verified"
    for _ in range(2):
        say("opens 45")
    assert engine.corrections["opens 45"]["app"] == "spotify", ui.messages
    say("play some drake")
    for _ in range(3):
        say("open notepad and calculator")
    assert auto.routines.lookup("my usual setup")
    say, engine, auto, ui = build(tmp_path)
    assert engine.session.group == ("notepad", "calculator")
    assert engine.session.music == "drake"
    for request in ("open my usual app", "open my usual apps", "play my usual music"):
        assert say(request) == "done"
    assert ui.runs[0][0]["app"] == "spotify"
    assert ui.runs[1][0]["apps"] == ["notepad", "calculator"]
    assert ui.runs[2][0]["query"] == "drake"
    say("forget learned preferences")
    assert not build(tmp_path)[1].session.music
    assert say("play my usual music") == "clarify"
    assert auto.routines.lookup("my usual setup")


def test_work_group(tmp_path):
    say, _, auto, ui = build(tmp_path)
    assert say("remember my work applications are firefox and discord") == "done"
    assert say("every morning at nine open my work applications") == "done"
    assert auto.events.list()[0]["name"] == "my work applications"
    assert say("open my work applications") == "done"
    assert ui.runs == [[dict(action="launch_group", apps=["firefox", "discord"])]]
    assert say("every morning at nine open my work applications") == "clarify"
    assert len(auto.events.list()) == 1


def test_game_minimize_rechecks_windows(monkeypatch):
    import win32gui
    from assistant.actions.group import minimize_for_game
    from assistant.contracts import Target
    windows = {"game": [], "firefox": [Target(1, -1, "firefox"), Target(2, -1, "firefox")]}
    calls = []
    monkeypatch.setattr(apps, "targets_for", lambda _: windows)
    monkeypatch.setattr(apps, "game_names", lambda: {"game"})
    monkeypatch.setattr(apps, "_identify", lambda hwnd: windows["firefox"][0])
    monkeypatch.setattr(win32gui, "IsIconic", lambda hwnd: hwnd in calls)
    monkeypatch.setattr(win32gui, "ShowWindow", lambda hwnd, flag: calls.append(hwnd))
    ctx = Context("game", "event")
    assert minimize_for_game({}, ctx).status == "failed"
    assert not calls
    windows["game"].append(Target(3, -1, "game"))
    assert minimize_for_game({}, ctx).status == "verified"
    assert calls == [1]


def test_reviewed_app_trigger_deferred_until_launch_finishes(tmp_path, monkeypatch):
    from assistant.app import Application
    from assistant.automation import Automation
    monkeypatch.setattr(apps, "is_unlocked", lambda: True)
    calls = []
    ctx = Context("one", "voice")
    app = SimpleNamespace(pending=ctx, closing=False, ui=SimpleNamespace(),
                          submit=lambda *args: calls.append(args) or True)
    app.auto = Automation(app, tmp_path)
    key = app.auto.events.add("work", "app", "*")
    assert app.auto.trigger("work", "event", key)
    assert not calls
    Application.finish(app, ctx)
    assert calls == [("work", "event")]


def test_device_error_does_not_block_clock_or_retrigger(tmp_path):
    log, errors = [], []
    devices = iter([{"buds"}, None, {"buds"}])
    def read():
        found = next(devices)
        if found is None:
            raise OSError("offline")
        return found
    now = iter(datetime(2026, 2, 1, 9, minute) for minute in (0, 1, 2))
    e = Events(tmp_path, lambda *args: log.append(args[0]), devices=read,
               now=lambda: next(now), on_error=errors.append)
    e.add("buds", "headphones", "")
    e.add("work", "daily", "09:01")
    for _ in range(3):
        e._poll()
    assert len(errors) == 1 and log == ["work"]
