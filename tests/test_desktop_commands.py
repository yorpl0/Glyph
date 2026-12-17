"""Phases 7 and 8. Window identities, UIA controls and downloads are synthetic."""
from itertools import permutations
from unittest.mock import Mock
import pytest

from assistant import hybrid, qwen, runner
from assistant.actions import apps, layout, integrations as tools
from assistant.contracts import Context, Target
from assistant.session import Session
from tests.support import window
from tests.integration_v1.test_pipeline import pipeline

NAMES = ("discord","spotify","firefox","notepad","steam","deadlock")
ALIASES = {name:[name] for name in NAMES}
ALIASES["vs code"] = ["vscode"]


def plan(text,active=None):
    ctx = Context("id","voice",active)
    return (Session().followup(text,ctx,ALIASES) or
            hybrid.plan(text,ctx,ALIASES,lambda _:None,qwen.Qwen("Lightweight"),Mock(),
                        steam=lambda app:app=="deadlock")[0]).plan


@pytest.mark.parametrize("text,step", [
    ("Take me to the Cobalt tab",dict(action="find_tab",query="cobalt")),
    ("jump to the firefox tab named Orchid",dict(action="find_tab",query="orchid")),
    ("show the newest file in downloads",dict(action="latest_download",open=False)),
    ("find the last file in my downloads folder",dict(action="latest_download",open=False)),
    ("place firefox beside spotify",dict(action="tile_windows",apps=["firefox","spotify"])),
    ("tile firefox and steam horizontally",dict(action="tile_windows",apps=["firefox","steam"])),
    ("show steam and spotify next to each other",dict(action="tile_windows",apps=["steam","spotify"])),
    ("put discord next to steam",dict(action="tile_windows",apps=["discord","steam"])),
    ("Find the tab where I was watching YouTube",dict(action="find_tab",query="youtube")),
    ("switch to my YouTube tab in Firefox",dict(action="find_tab",query="youtube")),
    ("mute my mic in Discord",dict(action="discord_mic",enabled=False)),
    ("unmute my Discord microphone",dict(action="discord_mic",enabled=True)),
    ("Play my liked songs and shuffle them",dict(action="liked_songs",shuffle=True)),
    ("Play my like songs and shuffle them.",dict(action="liked_songs",shuffle=True)),
    ("shuffle liked songs on Spotify",dict(action="liked_songs",shuffle=True)),
    ("play liked songs",dict(action="liked_songs",shuffle=False)),
    ("Open my most recently downloaded file",dict(action="latest_download",open=True)),
    ("Show my latest download",dict(action="latest_download",open=False)),
    ("Launch Deadlock through Steam",dict(action="open_app",app="deadlock")),
    ("Move Discord to my second monitor",dict(action="move_monitor",apps=["discord"],monitor=2)),
    ("Move that to monitor two",dict(action="move_monitor",apps=["discord"],monitor=2)),
    ("mute my microphone",dict(action="discord_mic",enabled=False)),
    ("Put Firefox and VS Code side by side",dict(action="tile_windows",apps=["firefox","vscode"])),
])
def test_desktop_phrases(text,step):
    assert plan(text,window("discord"))=={"steps":[step]}


@pytest.mark.parametrize("text",[
    "undo what you just did","move that to monitor two","don't shuffle liked songs",
    "don't unmute my discord mic","put firefox and firefox side by side",
    "put discord and missing side by side","open firefox via steam","mute my microphone",
    "open firefox but keep firefox in the background","close everything except an unknown app",
    "do that with steam instead","don't open my last download",
])
def test_unclear_requests(text):
    assert not plan(text)


def test_permutations():
    for a,b in permutations(NAMES,2):
        for cmd in (f"open {a} and {b} side by side",f"launch {a} and {b} then put them side by side"):
            assert plan(cmd)=={"steps":[dict(action="launch_group",apps=[a,b]),dict(action="tile_windows",apps=[a,b])]}
        assert plan(f"open {a} but keep {b} in the background")=={"steps":[
            dict(action="minimize",app=b),dict(action="open_app",app=a)]}
    assert plan("play my liked songs and shuffle them then open firefox")["steps"]==[
        dict(action="liked_songs",shuffle=True),dict(action="open_app",app="firefox")]


def test_repeat_action():
    log=[]
    engine=pipeline(Mock(),log)
    engine.aliases=ALIASES
    engine.process(Context("a","text"),"Open Discord")
    engine.process(Context("b","text"),"Actually, do that with Steam instead")
    assert log==[dict(action="open_app",app=a) for a in ("discord","steam")]


@pytest.mark.parametrize("case",["accepted","denied","ambiguous","missing","replaced"])
def test_close_except(monkeypatch,case):
    ui,log=Mock(),[]
    engine=pipeline(ui,log)
    engine.aliases=ALIASES
    visible={name:[window(name)] for name in NAMES[:3]}
    if case=="ambiguous":
        visible["discord"].append(Target(22,44,"discord"))
    if case=="missing":
        visible["spotify"]=[]
    if case=="replaced":
        visible["firefox"]=[Target(22,44,"firefox")]
    monkeypatch.setattr(apps,"_registry",lambda:visible)
    monkeypatch.setattr(apps,"targets_for",lambda _:visible)
    ui.approve.return_value=case!="denied"
    engine.process(Context("a","text"),"Close everything except Spotify")
    if case in ("accepted","denied"):
        ui.approve.assert_called_once()
        assert "spotify" not in ui.approve.call_args.args[2]
    else:
        ui.approve.assert_not_called()
    assert log==([dict(action="close_app",app=a) for a in ("discord","firefox")] if case=="accepted" else [])


def test_layout_guard(monkeypatch):
    targets=[window(n) for n in NAMES[:2]]
    expected=(0,1,(-1,-1),(-1,-1),(0,0,800,600))
    changed=(*expected[:-1],(12,12,900,605))
    ctx=Context("a","voice",undo={t:(changed,expected) for t in targets})
    monkeypatch.setattr(layout,"placement",lambda t:expected if t==targets[0] else changed)
    setter=Mock()
    monkeypatch.setattr(layout.gui,"SetWindowPlacement",setter)
    assert layout.restore(ctx.undo,ctx.stop).status=="failed"
    setter.assert_not_called()
    assert layout.rectangles((-1081,10,0,701),2)==[(-1081,10,-541,701),(-541,10,0,701)]


def ui_app(monkeypatch,name):
    t=window(name)
    monkeypatch.setattr(apps,"targets",lambda _:[t])
    monkeypatch.setattr(apps,"_identify",lambda _:t)
    monkeypatch.setattr(apps,"foreground",lambda:t)
    monkeypatch.setattr(apps,"focus_window",lambda *_:True)
    root=Mock()
    monkeypatch.setattr(tools,"root_for",lambda _:root)
    return root


def test_discord_mute_is_idempotent(monkeypatch):
    root=ui_app(monkeypatch,"discord")
    button=Mock()
    button.window_text.return_value="Mute (Ctrl+Shift+M)"
    button.invoke.side_effect=lambda:setattr(button.window_text,"return_value","Unmute")
    root.descendants.return_value=[button]
    ctx=Context("a","voice")
    for _ in range(2):
        assert tools.discord_mic({"enabled":False},ctx).status=="verified"
    button.invoke.assert_called_once()
    results=runner.run(plan("unmute my discord mic"),ctx,tools.HANDLERS,lambda *_:False,Mock())
    assert results[0].status=="denied"
    button.invoke.assert_called_once()


@pytest.mark.parametrize("count",[0,1,2])
def test_unique_firefox_tab(monkeypatch,count):
    root=ui_app(monkeypatch,"firefox")
    tab=Mock()
    tab.window_text.return_value="YouTube - music"
    tab.parent.return_value.element_info.control_type="Window"
    fake=Mock()
    fake.window_text.return_value="YouTube"
    fake.parent.return_value.element_info.control_type="Document"
    root.descendants.return_value=[tab]*count+[fake]
    result=tools.find_tab({"query":"youtube"},Context("a","voice"))
    assert (result.status=="verified")==(count==1)
    assert tab.select.call_count==(count==1)
    fake.select.assert_not_called()


def test_playlist(monkeypatch):
    root=ui_app(monkeypatch,"spotify")
    start=Mock()
    monkeypatch.setattr(tools.os,"startfile",start)
    play,toggle=Mock(),Mock()
    play.window_text.return_value="Play Liked Songs"
    toggle.window_text.return_value="Enable shuffle"
    play.invoke.side_effect=lambda:setattr(play.window_text,"return_value","Pause Liked Songs")
    toggle.invoke.side_effect=lambda:setattr(toggle.window_text,"return_value","Disable shuffle")
    root.descendants.return_value=[play,toggle]
    ctx=Context("a","voice")
    ctx.stop.wait=Mock(return_value=False)
    assert tools.liked_songs({"shuffle":True},ctx).status=="verified"
    play.invoke.assert_called_once()
    toggle.invoke.assert_called_once()
    start.assert_called_once_with("spotify:collection:tracks")


@pytest.mark.parametrize("case",["approve","replace","decline","executable"])
def test_latest_download(tmp_path,monkeypatch,case):
    from win32com.shell import shell
    path=tmp_path/("test.exe" if case=="executable" else "test.txt")
    path.write_text("test")
    (tmp_path/"unfinished.part").touch()
    monkeypatch.setattr(tools,"latest",lambda:tools.newest(tmp_path))
    start,reveal=Mock(),Mock()
    monkeypatch.setattr(tools.os,"startfile",start)
    monkeypatch.setattr(shell,"SHOpenFolderAndSelectItems",reveal)
    monkeypatch.setattr("win32com.client.Dispatch",Mock(side_effect=OSError))
    def approve(*args):
        assert path.name in args[-1]
        if case=="replace":
            path.write_text("changed contents")
        return case!="decline"
    out=runner.run(plan("open my latest download"),Context("d","voice"),tools.HANDLERS,approve,Mock())
    assert out[0].status=={"decline":"denied","replace":"failed"}.get(case,"unverified")
    assert start.call_count==(case=="approve")
    assert reveal.call_count==(case=="executable")


def test_second_monitor_with_negative_coordinates(monkeypatch):
    t = window("firefox")
    ctx = Context("a","voice")
    rect = [50,50,1650,950]
    monkeypatch.setattr(layout,"areas",lambda:[(0,0,1920,1040),(-1280,40,0,760)])
    monkeypatch.setattr(apps,"_identify",lambda _:t)
    monkeypatch.setattr(apps,"targets_for",lambda _:{"firefox":[t]})
    monkeypatch.setattr(layout.gui,"IsIconic",lambda _:False)
    monkeypatch.setattr(layout.gui,"GetWindowRect",lambda _:tuple(rect))
    monkeypatch.setattr(layout.gui,"GetWindowPlacement",lambda _:(0,1,(),(),tuple(rect)))
    def set_position(hwnd,order,x,y,w,h,flags):
        rect[:] = [x,y,x+w,y+h]
    monkeypatch.setattr(layout.gui,"SetWindowPos",set_position)
    step = dict(action="move_monitor",apps=["firefox"],monitor=2)
    assert layout.arrange(step,ctx).status=="verified"
    assert rect==[-1280,40,0,760]
    assert ctx.changes[t][0][4]==(50,50,1650,950)
    assert layout.arrange(dict(step,monitor=3),ctx).status=="failed"


@pytest.mark.parametrize("action,fields",[
    ("tile_windows",{"apps":["a","a"]}),("tile_windows",{"apps":["a"]}),
    ("move_monitor",{"apps":["a"],"monitor":False}),("move_monitor",{"apps":["a"],"monitor":0}),
    ("undo_layout",{"apps":["a"]}),("discord_mic",{"enabled":1}),("liked_songs",{"shuffle":"yes"}),
    ("latest_download",{"open":True,"path":"arbitrary.exe"}),("find_tab",{"query":""})
])
def test_schema_guard(action,fields):
    with pytest.raises(ValueError):
        runner.validate({"steps":[dict(action=action,**fields)]},{action:Mock()},registered=lambda _:True)


def test_already_muted_toggle_is_not_clicked(monkeypatch):
    root=ui_app(monkeypatch,"discord")
    button=Mock()
    button.window_text.return_value="Mute"
    button.get_toggle_state.return_value=1
    root.descendants.return_value=[button]
    assert tools.discord_mic({"enabled":False},Context("a","voice")).status=="verified"
    button.invoke.assert_not_called()


def test_cancelled_layout(monkeypatch):
    ctx=Context("a","voice")
    ctx.stop.set()
    setter=Mock()
    monkeypatch.setattr(layout.gui,"SetWindowPos",setter)
    results=runner.run(plan("put firefox and steam side by side"),ctx,layout.HANDLERS,Mock(),Mock(),
                       registered=lambda _:True)
    assert results[0].status=="cancelled"
    setter.assert_not_called()

def test_layout_launch_without_focus(monkeypatch):
    from assistant.actions import group
    visible={n:[window(n)] for n in ("steam","discord")}
    monkeypatch.setattr(apps,"targets_for",lambda names:visible)
    monkeypatch.setattr(apps,"registered",lambda _:True)
    focus=Mock(side_effect=AssertionError("Layout must not request input focus"))
    monkeypatch.setattr(group,"_show_windows",focus)
    ctx=Context("x","voice")
    from assistant.contracts import Result
    arrange=Mock(return_value=Result("verified","ok"))
    result=runner.run(plan("open steam and discord then put them side by side"),ctx,
                      dict(launch_group=group.launch_group,tile_windows=arrange),Mock(),Mock())
    assert [r.status for r in result]==["verified","verified"]
    assert ctx.pinned=={name:window(name) for name in visible}
    focus.assert_not_called()


def test_liked_songs_already_shuffling(monkeypatch):
    root=ui_app(monkeypatch,"spotify")
    panel,pause,shuffle=Mock(),Mock(),Mock()
    pause.window_text.return_value="Pause"
    shuffle.window_text.return_value="Enable Smart Shuffle for Liked Songs"
    panel.descendants.return_value=[pause,shuffle]
    root.descendants.return_value=[panel]
    start=Mock()
    monkeypatch.setattr(tools.os,"startfile",start)
    result=tools.liked_songs({"shuffle":True},Context("test","voice"))
    assert result.status=="verified"
    start.assert_not_called()
    shuffle.invoke.assert_not_called()
    pause.invoke.assert_not_called()


def test_explorer_selection_readback(monkeypatch,tmp_path):
    from win32com.shell import shell
    path=tmp_path/"test.txt"
    path.write_text("test")
    monkeypatch.setattr(tools,"latest",lambda:tools.newest(tmp_path))
    monkeypatch.setattr(shell,"SHOpenFolderAndSelectItems",Mock())
    explorer,item=Mock(),Mock()
    item.Path=str(path)
    explorer.Document.SelectedItems.return_value=[item]
    dispatch=Mock()
    dispatch.return_value.Windows.return_value=[explorer]
    monkeypatch.setattr("win32com.client.Dispatch",dispatch)
    assert tools.latest_download({"open":False},Context("test","voice")).status=="verified"
