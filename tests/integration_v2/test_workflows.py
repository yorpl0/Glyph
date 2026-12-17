"""End-to-end workflow checks with a synchronous test queue and fake desktop."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from assistant import events, schedules
from assistant.actions import apps, group, input
from assistant.app import Engine
from assistant.automation import Automation
from assistant.contracts import Context, Result, Target

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
EDITOR = Target(10, 11, "notepad")
VOLUME = {"action": "set_volume", "value": 25}
POWER = {"action": "power", "mode": "sleep"}


@pytest.fixture
def session(monkeypatch, tmp_path):
    """Wire real Automation, Routines, Engine and runner. No widget or OS hooks."""
    state = SimpleNamespace(log=[], effects=[], approvals=[], requests=[], allow=False,
                            unlocked=True, busy=False, running=set(), active=None)
    monkeypatch.setattr(apps, "registered", lambda app: app in {"notepad", "chrome"})
    monkeypatch.setattr(apps, "is_unlocked", lambda: state.unlocked)
    monkeypatch.setattr(apps, "ready", lambda app: app in state.running)
    monkeypatch.setattr(apps, "targets_for", lambda names: {n: [EDITOR] if n in state.running else [] for n in names})
    monkeypatch.setattr(apps, "foreground", lambda: state.active)
    monkeypatch.setattr(apps, "targets", lambda app: [EDITOR] if app == EDITOR.app else [])

    def approve(request, index, summary):
        state.approvals.append((request, index, summary))
        return state.allow

    def effect(step, ctx):
        state.effects.append(step)
        return Result("verified", "Simulated")

    def submit(name, source):
        if state.busy:
            return False
        ctx = Context(str(len(state.requests)), source)
        state.requests.append(ctx)
        state.engine.process(ctx, name)
        return True

    state.ui = SimpleNamespace(
        info=SimpleNamespace(set=state.log.append), approve=approve,
        emit=lambda _id, status, msg: state.log.append((status, msg)),
        post=lambda fn, *args: fn(*args),
    )
    state.submit = submit
    state.auto = Automation(state, tmp_path)
    state.engine = Engine(
        state.ui, state.auto.routines.lookup,
        actions={"set_volume": effect, "power": effect, "launch_group": group.launch_group,
                 "focus": apps.window, "click": input.perform},
        aliases=lambda: {"notepad": ["notepad"]},
        choose=lambda *_: pytest.fail("Saved workflows must run offline"),
    )
    yield state
    state.auto.close()


def test_saved_conditional_rechecks_state_and_approval(session, tmp_path):
    s = session
    s.auto.routines.save("study", {"steps": [
        {"action": "if", "condition": {"kind": "app_running", "app": "notepad"},
         "then": [POWER], "else": [VOLUME]},
        VOLUME,
    ]})
    # Re-open the persisted store; the original saved state has no open window.
    s.auto.close()
    s.auto = Automation(s, tmp_path)
    s.engine.lookup = s.auto.routines.lookup
    s.engine.process(Context("typed", "text"), "run study")
    assert s.effects == [VOLUME, VOLUME]
    s.running.add("notepad")
    s.auto.jobs.add("study", NOW)
    s.auto.jobs.tick(NOW)
    assert len(s.approvals) == 1 and "sleep" in s.approvals[0][2]
    assert s.log[-1][0] == "denied"
    assert s.effects == [VOLUME, VOLUME]
    assert s.requests[-1].last is s.requests[-1].active is None


def test_scheduled_runs_once_after_restart_and_skips_expired(session, tmp_path):
    s = session
    s.auto.routines.save("normal", {"steps": [VOLUME]})
    s.auto.routines.save("late", {"steps": [POWER]})
    s.auto.jobs.add("late", NOW - timedelta(seconds=61))
    s.auto.jobs.add("normal", NOW)
    jobs = schedules.Schedules(tmp_path, s.auto.trigger)
    assert [j["status"] for j in jobs.tick(NOW)] == ["missed", "submitted"]
    assert jobs.tick(NOW) == []
    assert schedules.Schedules(tmp_path, s.auto.trigger).tick(NOW) == []
    assert s.effects == [VOLUME] and not s.approvals
    assert [ctx.source for ctx in s.requests] == ["schedule"]


@pytest.mark.parametrize("blocked", ["locked", "busy"])
def test_skip_instead_of_deferring(session, blocked):
    s = session
    s.unlocked, s.busy = blocked != "locked", blocked == "busy"
    s.auto.routines.save("study", {"steps": [VOLUME]})
    s.auto.jobs.add("study", NOW)
    assert s.auto.jobs.tick(NOW)[0]["status"] == "skipped"
    s.unlocked, s.busy = True, False
    s.auto.jobs.tick(NOW)
    assert not s.requests and not s.effects


def test_process_and_completed_download_dedup(session, monkeypatch, tmp_path):
    s = session
    s.auto.routines.save("study", {"steps": [VOLUME]})
    watcher = s.auto.events
    monkeypatch.setattr(events, "monotonic", lambda: 1)
    watcher.processes = lambda: set(s.running)
    watcher.watch = lambda *_: SimpleNamespace(stop=lambda: None, join=lambda **kw: None)
    watcher.add("study", "process", "notepad")
    watcher.add("study", "download", str(tmp_path))
    watcher._poll()
    s.running.add("notepad.exe")
    watcher._poll()
    watcher._poll()
    assert s.effects == [VOLUME]
    src, dest = tmp_path / "report.part", tmp_path / "report.pdf"
    src.write_bytes(b"x")
    src.rename(dest)
    for _ in range(2):
        watcher._moved(src, dest)
        for _ in range(3):
            watcher._poll()
    assert s.effects == [VOLUME, VOLUME]
    assert [ctx.source for ctx in s.requests] == ["event", "event"]


@pytest.mark.parametrize("cancel", [False, True])
def test_group_then_explicit_focus(session, monkeypatch, cancel):
    s = session
    launches = []

    def launch(name):
        s.running.add(name)
        launches.append(name)
        if cancel:
            s.requests[-1].stop.set()

    def restore(target, stop):
        s.active = target
        return True

    monkeypatch.setattr(apps, "launch", launch)
    monkeypatch.setattr(apps, "restore", restore)
    monkeypatch.setattr(apps, "_identify", lambda hwnd: EDITOR)
    s.auto.routines.save("workspace", {"steps": [
        {"action": "launch_group", "apps": ["chrome", "notepad"]},
        {"action": "focus", "app": "notepad"},
    ]})
    s.submit("workspace", "routine")
    if cancel:
        assert launches == ["chrome"] and s.active is None
    else:
        assert launches == ["chrome", "notepad"] and s.active == EDITOR
        assert s.log[-1][0] == "done"


def test_review_recording_and_replay_after_window_moves(session, monkeypatch):
    s = session
    s.active = EDITOR
    button = SimpleNamespace(automation_id="apply", control_type="Button", runtime_id=88,
                             element=SimpleNamespace(CurrentIsPassword=False))
    clicks = []
    mouse = SimpleNamespace(press=clicks.append, release=clicks.append)
    location = [(12, 20)]
    monkeypatch.setattr(input, "_under", lambda target, point: target == s.active)
    monkeypatch.setattr(input, "_at", lambda point: button)
    monkeypatch.setattr(input, "_focused", lambda: button)
    monkeypatch.setattr(input, "resolve", lambda target, selector: location[0])
    monkeypatch.setattr(input, "_mouse", lambda: (mouse, SimpleNamespace(left=1)))
    recorder = s.auto.recorder
    recorder._halt.clear()
    recorder._target = EDITOR
    recorder._append(location[0], "click", "left")
    draft = recorder.stop()
    assert not clicks and not s.auto.routines.names()
    s.auto.routines.save("apply formatting", draft)
    location[0] = (800, 600)
    s.allow = True
    s.engine.process(Context("replay", "routine", EDITOR), "apply formatting")
    assert clicks == [1, 1] and mouse.position == location[0]
    assert s.approvals and s.log[-1][0] == "done"
