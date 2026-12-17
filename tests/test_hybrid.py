import json
from unittest.mock import Mock, patch
from threading import Event

import pytest

from assistant import discovery, hybrid, preferences, qwen, runner
from assistant.actions import media
from assistant.contracts import Context
from tests.integration_v1.test_pipeline import pipeline


NAMES = {"notepad":["notepad"],"spotify":["spotify"],"discord":["discord"],
         "epic games":["epic_games_launcher"], "deadlock":["deadlock"]}


def route(phrase, **kw):
    model = kw.pop("model", qwen.Qwen("Lightweight"))
    return hybrid.plan(phrase, Context("test","text"), NAMES, lambda _:None, model, Mock(), **kw)


@pytest.mark.parametrize("phrase,action,target",[
    ("open epic games","open_app","epic_games_launcher"),
    ("bring up Spotify","open_app","spotify"),
    ("make notepad bigger","maximize","notepad"),
    ("Hide Discord","minimize","discord"),
    ("Play some Drake.","music","Drake"),
    ("Play Strokes on Spotify.","music","Strokes"),
    ('Play "God\'s Plan" on Spotify.',"music","God's Plan"),
    ("Play “One Dance” by Drake","music","One Dance by Drake"),
    ("Play Don't Stop Me Now","music","Don't Stop Me Now"),
    ("Play Shut Up and Dance","music","Shut Up and Dance"),
    ("Play Let It Be","music","Let It Be"),
    ("Search Spotify for Drake","spotify_search","Drake"),
    ("play music by Adele","music","Adele"),
    ("I'd like to listen to some Kendrick Lamar","music","Kendrick Lamar"),
    ("Search YouTube for cats","youtube_search","cats"),
    ("watch cats on YouTube","youtube","cats"),
])
def test_templates(phrase,action,target):
    decision, review = route(phrase)
    assert not review
    field = "query" if action in media.HANDLERS else "app"
    assert decision.plan == {"steps":[{"action":action, field:target}]}


@pytest.mark.parametrize("phrase",[
    "Opens 45","Open it","Open Steam or Epic Games","Play something by him",
    "Start the game","Don't bring up Spotify","How do I open Paint?",
    "Open Discord instead of Steam","Open Notepad if Discord is closed",
    "Play some","Open Notepad then erase files","play some Drake then close unknownapp",
    "Is Spotify already running?","Open notepad and do magic",
])
def test_reject(phrase):
    model = qwen.Qwen()
    model.predict = Mock(side_effect=AssertionError)
    assert route(phrase,model=model)[0].plan is None


@pytest.mark.parametrize("title,query", [("some Drake","Drake"), ("Shut Up and Dance","Shut Up and Dance"),
                                         ('"One Dance" by Drake',"One Dance by Drake")])
def test_music_at_end_of_chain(title,query):
    result, review = route("Open Spotify and Notepad. Then set volume to 25% and play " + title)
    assert not review
    assert result.plan == {"steps":[{"action":"launch_group","apps":["spotify","notepad"]},
                                   {"action":"set_volume","value":25},
                                   {"action":"music","query":query}]}


@pytest.mark.parametrize("phrase", [
    "Play Drake close Discord and close Firefox",
    "Play Drake, close Discord, and close Firefox.",
    "Play some Drake then close Discord then close Firefox",
    "Play Drake. Close Discord. Close Firefox.",
    "Play Drake, then close Discord and Firefox.",
])
def test_playback_before_closes(phrase):
    ui, log = Mock(), []
    engine = pipeline(ui,log,recognize=lambda *_:phrase)
    engine.aliases = dict(NAMES,firefox=["firefox"])
    ui.approve.return_value = True
    engine.process(Context("recording","voice"), b"pcm")
    assert log == [{"action":"music","query":"Drake"},
                   {"action":"close_app","app":"discord"},
                   {"action":"close_app","app":"firefox"}]
    ui.approve.assert_called_once_with("recording", 2, "Close these windows?\n\ndiscord, firefox")


def test_playback_close_guards():
    from assistant.contracts import Result
    ui, log = Mock(), []
    engine = pipeline(ui,log)
    engine.aliases = dict(NAMES,firefox=["firefox"])
    command = "Play Drake close Discord and close Firefox"
    engine.actions["music"] = Mock(return_value=Result("unverified","Sent Spotify playback request."))
    engine.process(Context("a","text"),command)
    ui.approve.assert_not_called()
    assert not log
    engine.actions["music"].return_value = Result("verified","Spotify · Drake")
    ui.approve.return_value = False
    engine.process(Context("b","text"),command)
    assert ui.approve.call_count == 1 and not log
    assert engine.last_music == "Drake"
    assert route('Play "Drake close Discord"')[0].plan == {
        "steps":[{"action":"music","query":"Drake close Discord"}]}
    assert not route("Play Drake and don't close Discord")[0].plan


def test_fuzzy_requires_permission():
    ui, log = Mock(), []
    app = pipeline(ui,log)
    app.aliases = NAMES
    ui.approve.return_value = False
    app.process(Context("one","text"),"Open Spotifi")
    assert not log and "spotify" in ui.approve.call_args.args[-1]
    ui.approve.return_value = True
    app.process(Context("two","text"),"Open Spotifi")
    assert log==[{"action":"open_app","app":"spotify"}]
    assert not hybrid.fuzzy("noteped",{"notepad":["one"],"notepod":["two"]})


def test_model_guard_and_whole_plan():
    ui,log = Mock(),[]
    app = pipeline(ui,log)
    app.aliases = NAMES
    app.model.predict = Mock(return_value={"action":"minimize","target":"Discord"})
    ui.approve.return_value = False
    app.process(Context("id","text"),"open Notepad then put Discord away")
    assert not log
    ui.approve.assert_called_once()
    ui.approve.return_value = True
    app.process(Context("id","text"),"open Notepad then put Discord away")
    assert [s["action"] for s in log]==["open_app","minimize"]
    for response in ({"action":"power","target":"Discord"},
                     {"action":"open_app","target":"spotify"},
                     {"action":"minimize","target":"discord","extra":"oops"},
                     {"action":"music","target":"Discord"},None):
        app.model.predict.return_value = response
        app.process(Context("id","text"),"put Discord away")
    assert len(log)==2


def test_no_late_model_dispatch():
    ctx = Context("id","text")
    ui,log = Mock(),[]
    app = pipeline(ui,log)
    def late(text,names,stop):
        stop.set()
        return {"action":"minimize","target":"notepad"}
    app.model.predict = late
    app.process(ctx,"put Notepad away")
    assert ctx.stop.is_set() and not log
    ui.approve.assert_not_called()


def test_memory(tmp_path):
    file = tmp_path/"preferences.json"
    file.write_text(json.dumps(dict(mode="Gaming",speech="Moonshine",aliases={"notes":"notepad"})))
    mode,run,aliases = preferences.load(file)
    assert (mode,run)==("Moonshine","Gaming")
    app = pipeline(Mock(),log:=[])
    app.nicknames = aliases
    app.process(Context("id","text"),"open notes")
    assert log[0]["app"]=="notepad"
    assert route("play more by him", last_music="Drake")[0].plan["steps"][0]["query"]=="Drake"
    assert not route("play more by him")[0].plan
    file.write_text("not valid json")
    assert preferences.load(file)==("Whisper","Balanced",{})


def test_manifests(tmp_path):
    library = tmp_path/"secondary"/"steamapps"
    (library/"common"/"Deadlock").mkdir(parents=True)
    root = tmp_path/"steamapps"
    root.mkdir()
    (root/"libraryfolders.vdf").write_text(f'"path" "{library.parent}"')
    manifest = library/"appmanifest_1422450.acf"
    manifest.write_text('"name" "Deadlock" "appid" "1422450" "installdir" "Deadlock" "StateFlags" "4"')
    assert list(discovery.steam_games(tmp_path))==[("Deadlock","steam://rungameid/1422450",library/"common"/"Deadlock")]
    manifest.write_text('"name" "Deadlock" "appid" "1" "installdir" "Deadlock" "StateFlags" "4"')
    assert not list(discovery.steam_games(tmp_path))
    item = dict(AppName="TestGame",DisplayName="Test Game",InstallLocation=str(library),LaunchExecutable="game.exe")
    path = root/"example.item"
    path.write_text(json.dumps(item))
    assert list(discovery.epic_games(root))[0][1].startswith("com.epicgames.launcher://apps/TestGame?")
    path.write_text(json.dumps(dict(item,AppName="bad?x=1")))
    assert not list(discovery.epic_games(root))


def test_media_handoff_and_stop():
    ctx = Context("id","text")
    step = {"action":"music","query":"Drake"}
    runner.validate({"steps":[step]},media.HANDLERS)
    with patch.object(media,"videos",return_value=["a"*11,"b"*11]) as videos, patch("os.startfile",create=True) as run:
        with patch.object(media,"spotify",return_value=Mock(status="unverified")) as client:
            media.play(step,ctx)
            client.assert_called_once_with(step,ctx)
            videos.assert_not_called()
            run.assert_not_called()
        step = {"action":"youtube","query":"cats"}
        assert media.play(step,ctx).status == "unverified"
        assert "youtube.com/watch?v=" in run.call_args.args[0]
        ctx.stop.set()
        assert media.play(step,ctx).status == "cancelled"
        run.assert_called_once()


def test_spotify_controls():
    assert route("play music")[0].plan["steps"] == [{"action":"spotify_resume"}]
    with patch("os.startfile",create=True) as launch:
        media.spotify_search("A & B")
        launch.assert_called_once_with("spotify:search:A%20%26%20B")
    root, page, grid, row, button = (Mock() for _ in range(5))
    page.window_text.return_value = "Search for Strokes | Spotify"
    root.descendants.return_value = [page]
    page.descendants.side_effect = [[grid],[]]
    grid.children.return_value = [row]
    row.window_text.return_value = "The Strokes"
    detail = Mock()
    detail.window_text.return_value = "Artist"
    row.descendants.side_effect = [[button],[detail]]
    assert media.search_control(root,"Strokes") is button
    assert hybrid.model_step({"action":"youtube","target":"Drake"},"I'm in the mood for Drake",{})["action"]=="music"


def test_spotify_song_precedes_album_and_artist():
    root, page, grid = Mock(), Mock(), Mock()
    root.descendants.return_value = [page]
    page.window_text.return_value = "Search for God's+Plan | Spotify"
    page.descendants.return_value = [grid]
    rows = []
    for text in ("Album • Drake", "Artist", "Explicit Song • Drake"):
        row, detail, button = Mock(), Mock(), Mock()
        row.window_text.return_value = "God’s Plan"
        detail.window_text.return_value = text
        row.descendants.side_effect = [[button],[detail]]
        rows.append(row)
    grid.children.return_value = rows
    assert media.search_control(root,"God's Plan") is button
    assert media.playing_matches("Now playing: God's Plan by Drake","Gods Plan by Drake")
    assert not media.playing_matches("Now playing: God's Plan by Someone Else","Gods Plan by Drake")
    assert not media.playing_matches("Now playing: God's Plan Remix by Drake","God's Plan")


def test_disabled_no_model_start():
    assert qwen.Qwen("Lightweight").predict("show notepad",["notepad"],Event()) == {}
