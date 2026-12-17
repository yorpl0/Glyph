from unittest.mock import Mock
from assistant.overlay import Overlay, Prompt


def test_expired_and_wrong_request_cannot_approve():
    for request in ("old", "now"):
        p = Prompt(request, 1, "close")
        if request == "now":
            p.finish(None, False)
        p.finish("now", True)
        assert p.done.is_set() and not p.accepted


def test_once():
    ui = Overlay.__new__(Overlay)
    ui.submit = Mock(return_value=True)
    ui.entry = Mock()
    ui.entry.get.side_effect = ["open Notepad", ""]
    ui.active = ui.prompt = None
    ui.hide = Mock()
    ui.send()
    ui.send()
    ui.submit.assert_called_once_with("open Notepad", None)
    ui.hide.assert_called_once()


def test_stale_feedback():
    ui = Overlay.__new__(Overlay)
    ui.current = "new"
    ui.info = Mock()
    ui.display("old", "done", "ignored")
    ui.info.set.assert_not_called()
