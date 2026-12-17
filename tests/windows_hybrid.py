"""Opt-in Tk and real offline model check. No microphone or desktop actions."""
import sys
sys.coinit_flags = 0
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

from assistant import runner
from assistant.app import Application, handlers
from tests.support import handler, window


def main():
    with TemporaryDirectory() as directory, patch("assistant.jev.api_key", side_effect=AssertionError), \
            patch("assistant.actions.apps.targets", side_effect=lambda app: [window(app)]):
        app = Application(Path(directory))
        ui = app.ui
        log = []
        target = window("spotify")
        app.engine.recognize = lambda data, _: data.decode()
        app.engine.actions = dict.fromkeys(handlers(), handler(log, target))
        app.engine.execute = partial(runner.run, registered=lambda _: True,
                                     foreground=lambda: target, targets=lambda _: [target])
        app.worker.start()
        try:
            ui.show()
            ui.root.update()
            ui.on_settings()
            ui.root.update()
            dialog = ui.root.grab_current()
            assert dialog.title() == "Local assistant settings"
            dialog.event_generate("<Escape>")
            ui.root.update()
            assert not ui.configuring
            for phrase, expected, status in [
                ("Open Spotify", "open_app", "Done"),
                ("Bring up Spotify", "open_app", "Done"),
                ("Hide Spotify", "minimize", "Done"),
                ("Make Spotify bigger", "maximize", "Done"),
                ("Play some Drake", "music", "Done"),
                ("Search YouTube for cats", "youtube_search", "Done"),
                ("Put Discord away", None, "Denied"),
                ("Keep Discord out of sight with Firefox in front", None, "Denied"),
                ("I'm in the mood for some Drake", None, "Denied"),
                ("How do I open Paint?", None, "Clarify"),
                ("Opens 45", None, "Denied"),
                ("Don't open Spotify", None, "Clarify"),
            ]:
                log.clear()
                start = monotonic()
                assert app.submit(phrase.encode(), "voice")
                while app.pending:
                    ui.root.update()
                    if ui.prompt:
                        print(ui.prompt.summary)
                        if phrase.startswith("Keep Discord"):
                            assert "minimize discord" in ui.prompt.summary and "focus firefox" in ui.prompt.summary
                        ui.resolve(ui.prompt, False)
                    assert monotonic() - start < 90
                    sleep(.01)
                print(phrase, round(monotonic()-start, 2), ui.state.get(), ui.info.get(), flush=True)
                assert ui.state.get() == status
                assert [s["action"] for s in log] == ([expected] if expected else [])
                if expected:
                    assert "Qwen" not in ui.info.get()
        finally:
            ui.close()


if __name__ == "__main__":
    main()
