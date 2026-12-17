from assistant.actions import group
from assistant.contracts import Context


def test_parallel(monkeypatch):
    ctx = Context("id", "text")
    launches = []
    monkeypatch.setattr(group.apps, "registered", lambda _: True)
    monkeypatch.setattr(group.apps, "launch", launches.append)
    from tests.support import window
    monkeypatch.setattr(group.apps, "targets", lambda name: [window(name)] if name == "third" else [])
    monkeypatch.setattr(group.apps, "restore", lambda target, stop: target.app == "third")

    def ready(name):
        if name in launches:
            assert launches == ["first", "second"]
            return True
        return name == "third"

    monkeypatch.setattr(group.apps, "targets_for", lambda names: {n:[window(n)] if ready(n) else [] for n in names})
    step = dict(apps=["first", "second", "third"])
    result = group.launch_group(step, ctx)
    assert result.status == "verified" and result.target == window("third")
    assert group.launch_group(dict(apps=["first", "first"]), ctx).status == "failed"
    launches.clear()
    result = group.launch_group(step, ctx, 0)
    assert result.status == "unverified" and "third" in result.message
    ctx.stop.set()
    assert group.launch_group(step, ctx).status == "cancelled"


def test_partial_failure(monkeypatch):
    def launch(app):
        raise OSError()

    monkeypatch.setattr(group.apps, "registered", lambda _: True)
    monkeypatch.setattr(group.apps, "targets_for", lambda names: {"one":[True],"two":[]})
    monkeypatch.setattr(group.apps, "targets", lambda _: [])
    monkeypatch.setattr(group.apps, "launch", launch)
    ctx = Context("id", "text")
    assert group.launch_group(dict(apps=["one", "two"]), ctx).status == "failed"
