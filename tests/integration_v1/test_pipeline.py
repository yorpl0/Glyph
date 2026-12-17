from unittest.mock import Mock
from functools import partial
from assistant import runner
from assistant.local_model import Unavailable
from assistant.app import Engine, handlers
from assistant.contracts import Context, Result
from tests.support import window


def pipeline(ui, log, **kwargs):
    def act(step, ctx):
        log.append(step)
        return Result("verified", "OK", window())
    return Engine(ui, lambda _: None, actions=dict.fromkeys(handlers(), act),
                  aliases={"notepad": ["notepad"]},
                  execute=partial(runner.run, registered=lambda _: True,
                                  foreground=window, targets=lambda app: [window(app)]), **kwargs)


def test_close_list_with_one_decision():
    for phrase in ("Close Discord,Firefox and Spotify.", "Close Discord and Firefox and Spotify",
                   "Close Discord, close Firefox, and close Spotify"):
        for allow in (True, False):
            ui, log = Mock(), []
            ui.approve.return_value = allow
            engine = pipeline(ui, log, recognize=lambda *_: phrase)
            names = ("discord", "firefox", "spotify")
            engine.aliases = {app: [app] for app in names}
            engine.process(Context("id", "voice"), b"audio")
            ui.approve.assert_called_once_with("id", 1, "Close these windows?\n\ndiscord, firefox, spotify")
            assert log == ([{"action":"close_app","app":app} for app in names] if allow else [])


def test_both_inputs_use_same_pipeline():
    ui, log = Mock(), []
    ui.approve.return_value = True
    command = 'open Notepad and type "bread and butter"'
    engine = pipeline(ui, log, recognize=lambda *_: command)
    for source, payload in (("text", command), ("voice", b"audio")):
        ctx = Context(source, source)
        engine.process(ctx, payload)
        assert ctx.last == window()
    assert log[:2] == log[2:] and len(log) == 4
    assert log[1]["text"] == "bread and butter"
    assert ui.approve.call_count == 2


def test_no_partial_commands_or_silence():
    ui, log = Mock(), []
    engine = pipeline(ui, log, recognize=lambda *_: "")
    for phrase in ("don't open notepad", "open notepad then do magic"):
        engine.process(Context("id", "text"), phrase)
    engine.process(Context("id", "voice"), b"silence")
    assert not log


def test_one_recording_multiple_commands():
    from assistant.actions import apps
    ui, log = Mock(), []
    engine = pipeline(ui, log, recognize=lambda words, _: words)
    engine.aliases = {"spotify": ["spotify"], "notepad": ["notepad"],
                      **{name: ["firefox"] for name in apps._DEFAULTS["firefox"].names}}
    for words, launches in (
        ("Open Spotify, Notepad and the browser. Then set volume to thirty percent.",
         [{"action":"launch_group","apps":["spotify","notepad","firefox"]}]),
        ("Launch Spotify and Notepad. Open browser, then set volume to 30%.",
         [{"action":"launch_group","apps":["spotify","notepad"]},{"action":"open_app","app":"firefox"}])):
        log.clear()
        engine.process(Context("id", "voice"), words)
        assert log == launches + [{"action":"set_volume","value":30}]
    for words in ("Open Spotify and unknownxyz", "Open Spotify. Don't open Notepad.",
                  "Open Spotify and Notepad and do magic"):
        log.clear()
        engine.process(Context("id", "voice"), words)
        assert not log
    ui.approve.assert_not_called()


def test_stop_discards_late_results():
    ui, log = Mock(), []
    def late(text, options, stop):
        stop.set()
        return "open_app"
    def speech(audio, stop):
        stop.set()
        return "Open notepad"
    engine = pipeline(ui, log, recognize=speech, choose=late)
    for source, payload in (("text", "bring up notepad"), ("voice", b"pcm")):
        ctx = Context("id", source)
        engine.process(ctx, payload)
        assert ctx.stop.is_set()
    assert not log


def test_partial_feedback():
    ui, log = Mock(), []
    ui.approve.return_value = False
    pipeline(ui, log).process(Context("id", "text"), "open notepad then type test")
    assert len(log) == 1
    assert ui.emit.call_args.args[1] == "denied"
    assert "1 verified" in ui.emit.call_args.args[2]


def test_transcript_precedes_routing_and_keeps_misheard_words():
    for words in ("Open Notepad.", "Open Note Pad!", "Open Spot If I.", ""):
        ui = Mock()
        pipeline(ui, [], recognize=lambda *_: words).process(Context("id", "voice"), b"pcm")
        events = [call.args for call in ui.emit.call_args_list]
        assert events[1] == ("id", "transcript", words)
        assert events[-1][1] in ("done", "clarify")


def test_spotify_correction_requires_explicit_voice_approval():
    ui, log = Mock(), []
    engine = pipeline(ui, log, recognize=lambda audio, _: audio, choose=Mock(side_effect=AssertionError))
    engine.aliases = {"spotify": ["spotify"]}
    ui.approve.return_value = False
    engine.process(Context("1", "voice"), "Opens 45.")
    assert not log and "open spotify" in ui.approve.call_args.args[-1]
    ui.approve.return_value = True
    engine.process(Context("2", "voice"), "Opens 45.")
    assert log == [{"action": "open_app", "app": "spotify"}]
    engine.process(Context("3", "text"), "opens 45")
    engine.process(Context("4", "voice"), "Don't open Spotify")
    assert len(log) == 1
    engine.process(Context("5", "voice"), "Set volume to 45.")
    engine.process(Context("6", "voice", window()), "Type opens 45")
    assert log[1:] == [{"action":"set_volume","value":45},{"action":"type_text","text":"opens 45"}]


def test_jev_unknown_wording_and_local_fast_path():
    ui, log = Mock(), []
    choose = Mock(return_value="open_app")
    engine = pipeline(ui, log, choose=choose)
    engine.process(Context("1", "text"), "Open Notepad")
    choose.assert_not_called()
    engine.process(Context("2", "text"), "Open up Notepad")
    assert choose.call_args.args[0] == "open up <app>"
    assert len(log) == 2 and "JEV" in ui.emit.call_args.args[-1]


def test_local_fallback_scope(monkeypatch):
    monkeypatch.setattr("assistant.jev.api_key", lambda: "")
    ui, log, model = Mock(), [], Mock()
    engine = pipeline(ui, log, model=model)
    for phrase in ("open notepad", "don't bring up notepad", "bring up unknown"):
        engine.process(Context("id", "text"), phrase)
    model.predict.assert_not_called()
    model.predict.return_value = "open_app", .95
    engine.process(Context("id", "text"), "bring up notepad")
    assert model.predict.call_args.args[0] == "bring up <app>"
    assert "GLiNER" in ui.emit.call_args.args[-1]
    assert len(log) == 2
    ui.approve.assert_not_called()


def test_local_review_and_rejection(monkeypatch):
    monkeypatch.setattr("assistant.jev.api_key", lambda: "")
    ui, log, model = Mock(), [], Mock()
    engine = pipeline(ui, log, model=model)
    for answer in (("open_app", .1), ("close_app", .99), ("clarify", .9)):
        model.predict.return_value = answer
        engine.process(Context("id", "text"), "show notepad")
    model.predict.return_value = "open_app", .55
    engine.process(Context("id", "text"), "open notepad then show notepad")
    ui.approve.assert_not_called()
    ui.approve.return_value = False
    engine.process(Context("id", "text"), "show notepad")
    assert not log and "open notepad" in ui.approve.call_args.args[-1]
    ui.approve.return_value = True
    engine.process(Context("id", "text"), "show notepad")
    assert log == [{"action": "open_app", "app": "notepad"}]


def test_local_error_and_stop(monkeypatch):
    monkeypatch.setattr("assistant.jev.api_key", lambda: "")
    ui, log, model = Mock(), [], Mock()
    engine = pipeline(ui, log, model=model)
    model.predict.side_effect = Unavailable("offline model missing")
    engine.process(Context("id", "text"), "bring up notepad")
    ui.emit.assert_called_with("id", "error", "offline model missing")
    def cancelled(text, choices, stop):
        stop.set()
        return "open_app", .99
    model.predict.side_effect = cancelled
    engine.process(Context("id", "text"), "bring up notepad")
    assert not log
