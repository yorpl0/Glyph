"""Local Windows calibration check. No microphone, real actions or live preferences."""
import sys
sys.coinit_flags = 0
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import wave

from assistant.app import Application
from assistant.calibration import PROMPTS


def main():
    with TemporaryDirectory() as path:
        app = Application(Path(path))
        ui = app.ui
        def wait(condition):
            deadline = monotonic()+100
            while not condition():
                ui.root.update()
                sleep(.01)
                assert monotonic() < deadline
        app.worker.start()
        try:
            ui.show()
            ui.root.update()
            ui.on_calibrate()
            session = app.calibration
            for clip, prompt in [(0, "Open Spotify"), (1, "Open Epic Games"),
                                 (3, "Play some Drake"), (8, "Don't open Calculator"),
                                 (10, "Play God's Plan")]:
                with wave.open(f".bench/commands/0-{clip}.wav", "rb") as wav:
                    data = wav.readframes(wav.getnframes()) + bytes(8000)
                @contextmanager
                def stream(callback):
                    callback(data, 0, None, False)
                    app.capture.released.set()
                    yield
                app.capture.stream = stream
                index = PROMPTS.index(prompt)
                session.select(index)
                app.capture._begin()
                wait(lambda: index in session.clips and not app.capture.worker.is_alive())
                assert session.clips[index] == data and not app.pending
            session.start()
            wait(lambda: not session.busy)
            print(session.output.get("1.0","end"), flush=True)
            from assistant.calibration import MODELS
            assert {s.name for s in session.scores} == {label for label, _ in MODELS} and all(len(s.rows)==5 for s in session.scores)
            assert not app.history and not app.pending
            if "--preview" in sys.argv:
                ui.root.after(60000, ui.root.quit)
                ui.root.mainloop()
                return
            session.choice.set("Parakeet")
            session.save()
            assert app.engine.speech_name == "Parakeet" and not session.clips
            assert app.capture.calibration is None and not ui.configuring
            wait(lambda: "ready" in ui.voice_status.get())
            ui.on_history()
            ui.root.update()
            ui.root.grab_current().event_generate("<Escape>")
            ui.root.update()
            assert not ui.configuring
            print("PASS: calibration isolation, comparison, preferences and history", flush=True)
        finally:
            ui.close()


if __name__ == "__main__":
    main()
