import pytest

from assistant.contracts import Context, Target, Result
from assistant.routines import Routines
from assistant.runner import run, validate


def store(path):
    return Routines(path, lambda p: validate(p, {"open_app": print, "type_text": print,
        "close_app": print}, registered=lambda app: app == "vscode"))


def test_save_restart_and_replay(tmp_path, monkeypatch):
    db = store(tmp_path)
    plan = {"steps": [{"action": "open_app", "app": "vscode"}]}
    db.save("Coding mode", plan)
    plan["steps"].clear()
    db.lookup("coding mode")["steps"].clear()
    original = store(tmp_path).lookup("CODING MODE")
    assert original["steps"][0]["app"] == "vscode"
    assert db.names() == ["coding mode"]
    assert db.lookup("Coding Mode.") == original
    got = run(original, Context("1","routine"), {"open_app": lambda *a: Result("verified", "ok")},
              None, lambda *a: None, registered=lambda app: True, foreground=lambda: None,
              targets=lambda app: [])
    assert got[0].status == "verified"
    with pytest.raises(ValueError):
        db.save("coding mode", original)
    with monkeypatch.context() as m:
        m.setattr("assistant.routines.os.replace", lambda *a: (_ for _ in ()).throw(OSError()))
        with pytest.raises(OSError):
            db.delete("coding mode")
    assert db.lookup("coding mode") == original
    assert db.delete("coding mode")
    assert not db.lookup("coding mode")
    db.path.write_text("{")
    with pytest.raises(ValueError):
        db.save("new mode", original)
    assert db.path.read_text() == "{"


def test_rejection_and_approval(tmp_path):
    db = store(tmp_path)
    close = {"action": "close_app", "app": "vscode"}
    for step in ({"action":"open_app","app":"it"}, {"action":"type_text","text":"oops"},
                 {"action":"run_routine"}, dict(close, hwnd=5)):
        with pytest.raises(ValueError):
            db.save("test", {"steps":[close,step]})
    with pytest.raises(ValueError):
        db.save("open Chrome", {"steps":[close]})
    db.save("test", {"steps":[close]})
    target = Target(1,1,"vscode")
    result = run(db.lookup("test"), Context("a","routine"), {"close_app":pytest.fail},
                 lambda *a: False, lambda *a: None, registered=lambda app: True,
                 foreground=lambda: target, targets=lambda app:[target])
    assert result[0].status == "denied"


def test_explicit_app_from_preceding_open(tmp_path):
    db = store(tmp_path)
    plan = {"steps": [{"action":"open_app","app":"vscode"},
                      {"action":"type_text","text":"notes"}]}
    db.save("coding mode", plan)
    assert db.lookup("coding mode")["steps"][1]["app"] == "vscode"
    assert "app" not in plan["steps"][1]
