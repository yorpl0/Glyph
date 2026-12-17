import pytest
from assistant.commands import route
from assistant.contracts import Context, Target

ALIASES = {"chrome":["chrome"], "notepad":["notepad"], "vs code":["vscode"],
           "editor":["notepad","vscode"]}


def parse(text, ctx=None, lookup=lambda _: None, choose=lambda *_: pytest.fail("Unexpected HTTP")):
    return route(text, ctx or Context("1", "text"), ALIASES, lookup, choose)


@pytest.mark.parametrize("text, step", [
    ("Launch VS Code", {"action":"open_app","app":"vscode"}),
    ("switch to chrome", {"action":"focus","app":"chrome"}),
    ("close chrome", {"action":"close_app","app":"chrome"}),
    ("minimize chrome", {"action":"minimize","app":"chrome"}),
    ("maximize chrome", {"action":"maximize","app":"chrome"}),
    ("set volume to 15%", {"action":"set_volume","value":15}),
    ("set volume to fifty percent", {"action":"set_volume","value":50}),
    ("brightness twenty-five", {"action":"set_brightness","value":25}),
    ("mute", {"action":"mute","enabled":True}),
    ("next track", {"action":"media","key":"next"}),
    ("shut down my computer", {"action":"power","mode":"shutdown"}),
    ("open https://example.org/?q=1,2", {"action":"open_url","url":"https://example.org/?q=1,2"}),
    ("search for bread and butter", {"action":"search_web","query":"bread and butter"}),
    ("next tab", {"action":"tab","operation":"next"}),
    ("close tab", {"action":"tab","operation":"close"}),
    ("move mouse to -30 40", {"action":"move","x":-30,"y":40}),
    ("move mouse to 22, 40", {"action":"move","x":22,"y":40}),
    ("right click", {"action":"click","button":"right"}),
    ("scroll down 4", {"action":"scroll","amount":-4}),
    ("press control + s", {"action":"shortcut","keys":["ctrl","s"]}),
    ("type don't send and then click", {"action":"type_text","text":"don't send and then click"}),
])
def test_commands(text, step):
    assert parse(text).plan == {"steps":[step]}


@pytest.mark.parametrize("verb", ["open", "open up", "launch", "start", "bring up", "pull up", "fire up"])
def test_app_list_launches_once(verb):
    assert parse(f"{verb} Chrome, Notepad and VS Code").plan["steps"] == [
        {"action":"launch_group", "apps":["chrome","notepad","vscode"]}]


@pytest.mark.parametrize("verb,action", [
    ("hide", "minimize"), ("minimize", "minimize"), ("minimise", "minimize"),
    ("maximize", "maximize"), ("maximise", "maximize"), ("switch to", "focus"),
    ("focus on", "focus"), ("bring to front", "focus"), ("close", "close_app")])
def test_window_lists(verb, action):
    assert parse(f"{verb} Chrome, Notepad and VS Code.").plan["steps"] == [
        {"action":action, "app":name} for name in ("chrome","notepad","vscode")]


def test_list_boundaries():
    assert parse("Open Chrome and Notepad then maximize it").plan["steps"] == [
        {"action":"launch_group","apps":["chrome","notepad"]},
        {"action":"maximize","app":"notepad"}]
    assert parse("Open Chrome then open Notepad").plan["steps"] == [
        {"action":"open_app","app":"chrome"}, {"action":"open_app","app":"notepad"}]
    assert parse("Open Chrome, Chrome and VS Code").plan["steps"][0]["apps"] == ["chrome","vscode"]
    assert parse("Hide Chrome and Editor").plan is None
    assert parse("Type open Chrome and Notepad").plan["steps"][0]["text"] == "open Chrome and Notepad"


def test_chain():
    steps = parse('open Notepad and type “bread and butter” then minimize it').plan["steps"]
    assert [s["action"] for s in steps] == ["open_app", "type_text", "minimize"]
    assert steps[1]["text"] == "bread and butter"
    assert steps[1]["app"] == "notepad"
    assert steps[-1]["app"] == "notepad"


def test_voice_punctuation():
    voice = Context("speech", "voice")
    assert parse("Open Notepad.", voice).plan == {"steps":[{"action":"open_app","app":"notepad"}]}
    assert parse("Set the volume to fifteen percent!", voice).plan["steps"][0]["value"] == 15


@pytest.mark.parametrize("text", ["do not open Chrome", "Don’t open Chrome", "Open Editor",
                                   "open chrome and explode", "mute and do not restart",
                                   "open notepad then set volume to", "set brightness to 105",
                                   "type “unfinished", "shutdown in 10 minutes", ""])
def test_refuse(text):
    assert parse(text).plan is None


def test_context_and_routines():
    a, b = Target(11,1,"chrome"), Target(22,2,"notepad")
    assert parse("minimize it", Context("a","text",a,b)).kind == "clarify"
    assert parse("minimize it", Context("a","text",a,a)).plan["steps"][0]["app"] == "chrome"
    assert parse("run study", lookup=lambda name: {"steps":[name]}).plan == {"steps":["study"]}


def test_paraphrase_and_late_result():
    ctx = Context("a","voice")

    def choose(text, choices, stop):
        assert text == "bring up <app>"
        assert "close_app" not in choices
        return "open_app"

    assert parse("bring up VS code", ctx, choose=choose).plan["steps"][0]["app"] == "vscode"
    assert parse("bring up VS code alice@example.org").plan is None
    assert parse("bring up VS code", ctx, choose=lambda *_: "power").plan is None
    assert parse("bring up VS code", ctx, choose=lambda *_: ctx.stop.set() or "open_app").kind == "cancelled"
