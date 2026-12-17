"""Register a temporary shortcut in a private Start menu and plan without dispatch."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from assistant.actions import apps
from assistant.contracts import Context
from tests.integration_v1.test_pipeline import pipeline


def main():
    import win32com.client
    with TemporaryDirectory() as private, patch.dict(os.environ, APPDATA=private):
        try:
            apps.refresh()
            assert "glyph trial editor" not in apps.aliases()
            folder = Path(private)/"Microsoft/Windows/Start Menu/Programs"
            folder.mkdir(parents=True)
            shortcut = win32com.client.Dispatch("WScript.Shell").CreateShortcut(
                str(folder/"Glyph Trial Editor.lnk"))
            shortcut.TargetPath = str(Path(os.environ["WINDIR"])/"System32/notepad.exe")
            shortcut.Save()
            ui, actions = Mock(), []
            engine = pipeline(ui, actions, recognize=lambda *_: "Play some Drake and then open Glyph Trial Editor")
            engine.aliases = apps.aliases
            engine.process(Context("first","voice"), b"test")
            assert apps.aliases()["glyph trial editor"] == ["notepad"]
            assert actions == [{"action":"music","query":"Drake"},{"action":"open_app","app":"notepad"}], actions
            ui.approve.assert_not_called()
            print("PASS: first request found the newly registered shortcut, all actions simulated")
        finally:
            apps._registry.cache_clear()
            apps._shortcuts.cache_clear()


if __name__ == "__main__":
    main()
