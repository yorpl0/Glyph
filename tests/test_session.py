from unittest.mock import Mock
import pytest

from assistant import hybrid, runner
from assistant.actions import apps, group, system
from assistant.contracts import Context, Result, Target
from assistant.session import Session
from tests.integration_v1.test_pipeline import pipeline
from tests.support import window

NAMES = ("discord", "firefox", "spotify")
ALIASES = {n: [n] for n in NAMES}


def test_followups_through_engine():
    ui, log = Mock(), []
    ui.approve.return_value = True
    engine = pipeline(ui, log)
    engine.aliases = ALIASES
    engine.actions["launch_group"] = lambda s,c: Result(
        "verified", "ready", window("spotify"), (window("discord"), window("firefox")))

    def say(text):
        engine.process(Context("id", "text", active=window("firefox")), text)

    say("open discord, firefox and spotify")
    say("go back to what I was doing")
    assert log.pop() == {"action":"focus","app":"firefox"}
    say("minimize the first two")
    assert log == [{"action":"minimize","app":app} for app in NAMES[:2]]
    log.clear()
    say("close the fourth")
    assert not log
    say("close everything I just opened")
    assert log == [{"action":"close_app","app":app} for app in NAMES[:2]]
    ui.approve.assert_called_once()
    say("bring it back")
    assert log[-1] == {"action":"open_app","app":"firefox"}
    say("brightness 30")
    say("actually make it fifty")
    assert log[-1] == {"action":"set_brightness","value":50}
    say("turn it down a little")
    assert log[-1] == {"action":"adjust_volume","delta":-10}
    say("make it 42")
    assert log[-1] == {"action":"set_volume","value":42}


def test_failure_forgets_old_batch():
    session = Session(group=NAMES, opened={"discord":window("discord")})
    session.remember([{"action":"open_app","app":"spotify"}], [Result("failed","missing")], None)
    assert not session.opened and not session.group
    assert session.followup("close everything I just opened", Context("a","voice"), ALIASES).kind == "clarify"


@pytest.mark.parametrize("names", [NAMES[:1], NAMES])
def test_replacement_blocks_entire_close(names):
    session = Session(opened={name:window(name) for name in names})
    ctx = Context("a","voice")
    decision = session.followup("close everything I just opened", ctx, ALIASES)
    approve, act = Mock(), Mock()
    results = runner.run(decision.plan, ctx, {"close_app":act}, approve, Mock(),
                         registered=lambda _:True, foreground=window,
                         targets=lambda n:[Target(11, 45, n) if n == names[-1] else window(n)])
    assert results[0].status == "failed"
    approve.assert_not_called()
    act.assert_not_called()


def test_relative_volume(monkeypatch):
    endpoint = Mock()
    endpoint.GetMasterVolumeLevelScalar.side_effect = [.96, 1.]
    monkeypatch.setattr(system, "_endpoint", lambda:endpoint)
    ctx = Context("a","voice")
    for amount in (False, 0, -51, 1.2, 15):
        result, = runner.run({"steps":[{"action":"adjust_volume","delta":amount}]},
                             ctx, system.HANDLERS, Mock(), Mock())
        assert result.status == ("verified" if amount == 15 else "failed")
    endpoint.SetMasterVolumeLevelScalar.assert_called_once_with(1., None)


@pytest.mark.parametrize("changed", [True, False])
def test_focus_recovery_never_relaunches(monkeypatch, changed):
    t = window("discord")
    launch, restore = Mock(), Mock(side_effect=[False, True])
    monkeypatch.setattr(apps, "registered", lambda _:True)
    monkeypatch.setattr(apps, "targets", Mock(side_effect=[[], [t], [t]]))
    monkeypatch.setattr(apps, "launch", launch)
    monkeypatch.setattr(apps, "restore", restore)
    monkeypatch.setattr(apps, "_identify", Mock(side_effect=[t, None if changed else t]))
    result = apps.window({"action":"open_app","app":"discord"}, Context("a","voice"), timeout=1)
    launch.assert_called_once_with("discord")
    assert restore.call_count == (1 if changed else 2)
    assert result.opened == (() if changed else (t,))
    assert result.status == ("unverified" if changed else "verified")


@pytest.mark.parametrize("fails", [True, False])
def test_group_only_tracks_new_windows(monkeypatch, fails):
    running = {"firefox"}
    def launch(name):
        if fails and name == "spotify":
            raise OSError()
        running.add(name)
    monkeypatch.setattr(apps, "registered", lambda _:True)
    monkeypatch.setattr(apps, "targets", lambda n:[window(n)] if n in running else [])
    monkeypatch.setattr(apps, "launch", launch)
    monkeypatch.setattr(apps, "targets_for", lambda names:{n:apps.targets(n) for n in names})
    show = Mock(return_value=window("firefox" if fails else "spotify"))
    monkeypatch.setattr(group, "_show_windows", show)
    ctx = Context("a","voice")
    result = group.launch_group({"apps":list(NAMES)},ctx)
    show.assert_called_once_with(list(NAMES[:2] if fails else NAMES), ctx)
    assert result.status == ("failed" if fails else "verified")
    assert result.opened == (() if fails else (window("discord"),window("spotify")))


@pytest.mark.parametrize("second", ["discord", "steam", "firefox"])
def test_plan_uses_each_named_app_once(monkeypatch, second):
    ui, log = Mock(), []
    engine = pipeline(ui, log)
    monkeypatch.setattr(apps, "aliases", lambda:ALIASES)
    monkeypatch.setattr(apps, "targets", lambda app:[window(app)])
    engine.aliases = apps.aliases
    engine.model.propose = Mock(return_value={"steps":[{"action":"minimize","target":"discord"},
                                                      {"action":"focus","target":second}]})
    ui.approve.return_value = False
    phrase = "Keep Discord out of sight with Firefox in front"
    engine.process(Context("a","text"),phrase)
    assert not log
    engine.model.propose.assert_called_once()
    if second == "firefox":
        ui.approve.assert_called_once()
        ui.approve.return_value = True
        engine.process(Context("b","text"),phrase)
        assert log == [{"action":"minimize","app":"discord"},{"action":"focus","app":"firefox"}]
    else:
        ui.approve.assert_not_called()


def test_model_cannot_add_close():
    assert hybrid.window_plan({"steps":[{"action":"close_app","target":"discord"},
                                        {"action":"focus","target":"firefox"}]},
                              {"discord":"discord","firefox":"firefox"}) is None


def test_generated_commands_and_followups():
    from tests.stress_glyph import check, direct_cases, followups, ALIASES as catalog
    from assistant.qwen import Qwen
    assert check(direct_cases(), Qwen("Lightweight"), catalog) == 0
    assert followups() == 0


@pytest.mark.parametrize("words", ["the first 2 apps","the first two windows","the first two"])
def test_voice_count(words):
    plan = Session(group=NAMES).followup("hide "+words, Context("a","voice"), ALIASES).plan
    assert [step["app"] for step in plan["steps"]] == list(NAMES[:2])
