import pytest
from assistant.contracts import Context, Target, Result
from assistant.runner import run, validate

VOLUME = {"action":"set_volume","value":50}
POWER = {"action":"power","mode":"sleep"}
TYPE = {"action":"type_text","app":"notepad","text":"test"}
TARGET = Target(1,2,"notepad")
OTHER = Target(2,3,"notepad")
IF = {"action":"if","condition":{"kind":"app_running","app":"notepad"},"then":[VOLUME],"else":[POWER]}


def execute(*steps, ctx=None, handler=None, approve=lambda *_:True, **opts):
    calls = []

    def record(step, context):
        calls.append(step)
        return handler(step,context) if handler else Result("verified","OK")

    handlers = dict.fromkeys(("open_app","close_app","type_text","power","set_volume","shortcut",
                              "launch_group","click","tab","open_url"), record)
    ctx = ctx or Context("1","text",TARGET)
    opts.setdefault("foreground", lambda:TARGET)
    opts.setdefault("targets", lambda app:[TARGET])
    results = run({"steps":list(steps)}, ctx, handlers, approve, lambda *_:None,
                  registered=lambda a:a in ("notepad","chrome"), **opts)
    return results[-1].status, calls


@pytest.mark.parametrize("bad", [
    None, {}, {"action":"unknown"}, dict(VOLUME,value=True),dict(VOLUME,value=101),
    dict(VOLUME,extra="x"),dict(TYPE,app="unknown"),dict(TYPE,text=""),
    {"action":"launch_group","apps":["chrome","chrome"]},
    {"action":"shortcut","keys":["win","r"]},
    {"action":"click","button":"left","selector":{"control_type":"Button"}},
    dict(IF, then=[IF]), dict(IF, then=[POWER]*20), dict(IF, then=[dict(POWER,mode="bad")]),
    {"action":"open_url","url":"file:///test"},
])
def test_preflight(bad):
    assert execute(VOLUME,bad) == ("failed", [])


def test_dispatched_and_denied():
    assert execute(VOLUME,POWER,approve=lambda *_:False) == ("denied",[VOLUME])
    assert execute(TYPE,foreground=lambda:OTHER) == ("failed",[])
    assert execute({"action":"close_app","app":"notepad"}, targets=lambda _:[TARGET, OTHER]) == ("failed",[])
    states = iter([TARGET,OTHER])
    assert execute(TYPE,foreground=lambda:next(states)) == ("failed",[])


def test_dispatch_failure():
    def timeout(*_):
        raise TimeoutError()
    assert execute(VOLUME,POWER,handler=timeout) == ("unverified",[VOLUME])


def test_close_group_rechecks_every_window_before_dispatch():
    steps = [{"action":"close_app", "app":name} for name in ("notepad","chrome")]
    windows = {"notepad":[TARGET], "chrome":[Target(3,4,"chrome")]}
    def replace_window(*_):
        windows["chrome"] = [Target(4,5,"chrome")]
        return True
    assert execute(*steps, targets=windows.get, approve=replace_window) == ("failed", [])
    windows["chrome"].append(Target(5,6,"chrome"))
    assert execute(*steps, targets=windows.get, approve=pytest.fail) == ("failed", [])


def test_close_group_skips_hidden_apps():
    steps = [{"action":"close_app", "app":name} for name in ("notepad","chrome")]
    windows = {"notepad":[], "chrome":[Target(3,4,"chrome")]}
    prompts = []
    assert execute(*steps, targets=windows.get, approve=lambda *args: prompts.append(args[-1]) or True) == (
        "verified", [steps[1]])
    assert prompts == ["Close these windows?\n\nchrome\n\nNo visible window, skipping notepad"]
    assert execute(*steps, targets=lambda _:[], approve=pytest.fail) == ("verified", [])


def test_cancelled():
    ctx = Context("1","text")
    assert execute(VOLUME,VOLUME,ctx=ctx,handler=lambda *_:ctx.stop.set() or Result("verified","ok")) == ("cancelled",[VOLUME])
    ctx.stop.clear()
    assert execute(POWER,ctx=ctx,approve=lambda *_:ctx.stop.set() or True) == ("cancelled",[])


def test_conditions():
    assert execute(IF,evaluate=lambda _:True) == ("verified",[VOLUME])
    assert execute(IF,evaluate=lambda _:False) == ("verified",[POWER])
    assert execute(IF,evaluate=lambda _:None) == ("failed",[])


def test_switch_and_input():
    ctx = Context("test","text",OTHER)
    launch = {"action":"open_app","app":"notepad"}
    assert execute(launch,TYPE,ctx=ctx,handler=lambda *_:Result("verified","done",TARGET)) == ("verified",[launch,TYPE])
    assert ctx.active == TARGET and ctx.last == TARGET
