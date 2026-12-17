"""The combinations matter more than a list of complete example sentences."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest

from assistant import commands, discovery, hybrid
from assistant.actions import apps
from assistant.contracts import Context
from tests.integration_v1.test_pipeline import pipeline


ALIASES = {n: [n] for n in ("firefox", "discord", "spotify", "notepad")}
ALIASES.update({"new editor": ["new_editor"], "snip and sketch": ["snip"],
                "rocket league": ["game"], "editor": ["first", "second"]})


def plan(text):
    decision, review = hybrid.plan(text, Context("id","voice"), ALIASES, lambda _:None,
                                   SimpleNamespace(mode="Lightweight"), lambda *_:None,
                                   game=lambda name: name == "game")
    assert not review
    return decision.plan


@pytest.mark.parametrize("music", [
    "play some Drake", "can you please play Drake", "put on some Drake",
    "I wanna listen to some Drake", "play some music by Drake", "play a song by Drake",
    "I'd like to hear Drake", "play some Drake on Spotify",
])
@pytest.mark.parametrize("join", [" and then ", " then ", ", ", ". ", " and ", " after that ",
                                  ", followed by ", " and also ", " "])
@pytest.mark.parametrize("window,action", [
    ("open","open_app"), ("launch","open_app"), ("pull up","open_app"), ("close","close_app"),
    ("quit","close_app"), ("switch to","focus"), ("hide","minimize"), ("maximize","maximize"),
])
def test_mix(music, join, window, action):
    assert plan(f"{music}{join}{window} New Editor") == {"steps":[
        {"action":"music","query":"Drake"}, {"action":action,"app":"new_editor"}]}


def test_long_sequence_and_group_binding():
    text = ("Could you please play some Drake and then open Firefox Discord Spotify, "
            "then maximize it and turn the volume down to 30 percent, "
            "after that hide Discord and finally")
    assert not plan(text)
    assert plan(text.removesuffix(" and finally")) == {"steps":[
        {"action":"music","query":"Drake"},
        {"action":"launch_group","apps":["firefox","discord","spotify"]},
        {"action":"maximize","app":"spotify"}, {"action":"set_volume","value":30},
        {"action":"minimize","app":"discord"}]}


@pytest.mark.parametrize("text", [
    "play some Drake and then open something unknown",
    "play some Drake and then open editor",
    "open Firefox or Discord", "play some Drake then don't open Firefox",
    "don't play some Drake then open Discord", "play some Drake and then delete my files",
    "open Spotify then play some Drake then exit missing",
])
def test_no_unrequested_fallback(text):
    assert not plan(text)


def test_games_titles_and_literals():
    assert plan("play Rocket League and open Discord")["steps"][0] == {"action":"open_app","app":"game"}
    assert plan("play the game Rocket League then open Firefox")["steps"][0]["app"] == "game"
    assert plan("open Snip and Sketch and Discord")["steps"][0]["apps"] == ["snip","discord"]
    assert plan('play "Run and Open Firefox" then launch New Editor')["steps"][0]["query"] == "Run and Open Firefox"
    assert plan("play Don't Stop Me Now and launch Discord")["steps"][0]["query"] == "Don't Stop Me Now"
    assert plan("play some Drake then search for open Firefox and close Discord")["steps"][-1] == {
        "action":"search_web","query":"open Firefox and close Discord"}
    assert plan("open Notepad then type play Drake and close Firefox")["steps"][-1]["text"] == "play Drake and close Firefox"


@pytest.mark.parametrize("text", [
    "play some Drake and then open New Editor", "play some Drake open New Editor",
    "open Discord and New Editor", "please get New Editor running",
])
def test_refresh_before_interpretation(monkeypatch, text):
    catalog = {"discord":["discord"]}
    monkeypatch.setattr(apps, "aliases", lambda:dict(catalog))
    rescan = Mock(side_effect=lambda _:catalog.update({"new editor":["new_editor"]}))
    monkeypatch.setattr(apps, "refresh_for", rescan)
    monkeypatch.setattr(apps, "game", lambda _:False)
    engine = pipeline(Mock(),log:=[],recognize=lambda *_:text)
    engine.aliases = apps.aliases
    for _ in range(2):
        log.clear()
        engine.process(Context("id","voice"), b"sample")
        assert log and "new_editor" in str(log[-1])
    rescan.assert_called_once()


def test_known_literal_and_invalid_entries_do_not_refresh(tmp_path):
    assert not commands.unknown_target("play some Drake and then open new editor", ALIASES)
    assert not commands.unknown_target("type open unknown and close Discord", ALIASES)
    assert not commands.unknown_target('play "Run and Open New App"', ALIASES)
    for file in ["uninstall.exe","cmd.exe","example.lnk","setup.exe","pythonw.exe","update.exe"]:
        path = tmp_path / file
        path.touch()
        assert not discovery.executable(path)


@pytest.mark.parametrize("text", [
    "Put on some Drake and pull up Spatifi and Firefox",
    "Play Drake then open Firefox and Spatifi",
])
def test_corrected_list_requires_review_before_any_action(text):
    ui, log = Mock(), []
    engine = pipeline(ui, log, recognize=lambda *_:text)
    engine.aliases = ALIASES
    ui.approve.return_value = False
    engine.process(Context("one","voice"), b"sample")
    assert not log
    prompt = ui.approve.call_args.args[-1].casefold()
    assert "drake" in prompt and "spotify" in prompt and "firefox" in prompt
    ui.approve.return_value = True
    engine.process(Context("two","voice"), b"sample")
    assert log[0]["action"] == "music" and set(log[1]["apps"]) == {"spotify", "firefox"}


def test_display_name_variants_preserve_ambiguity(monkeypatch):
    monkeypatch.setattr(apps, "_registry", lambda: {
        "writer":apps.App(("word 2016",), ("winword.exe",)),
        "writer2":apps.App(("word 2021",), ("writer.exe",)),
        "plus":apps.App(("notepad++",), ("notepad++.exe",)),
        "game":apps.App(("rocket league®",), ()),
    })
    names = apps.aliases()
    assert names["notepad plus plus"] == ["plus"]
    assert names["rocket league"] == ["game"]
    assert names["word"] == ["writer", "writer2"]
    assert not hybrid.resolve("word", names)
