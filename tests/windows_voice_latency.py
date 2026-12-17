"""Synthetic WAV -> Tk queue -> real ASR -> real router -> simulated action."""
import sys
sys.coinit_flags = 0
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from statistics import median
from functools import partial
from contextlib import contextmanager
import wave
from assistant import runner
from assistant.app import Application, handlers
from tests.support import handler, window


def main():
    with TemporaryDirectory() as directory:
        app = Application(Path(directory))
        ui = app.ui
        log = []
        app.engine.actions = dict.fromkeys(handlers(), handler(log,window()))
        app.engine.execute = partial(runner.run,registered=lambda _: True,foreground=window,targets=lambda _: [window()])
        app.worker.start()

        def wait(ready):
            start = perf_counter()
            while not ready():
                ui.root.update()
                if ui.prompt:
                    ui.resolve(ui.prompt,False)
                assert perf_counter()-start < 40, ui.info.get()
                sleep(.005)
            return round((perf_counter()-start)*1000)
        try:
            ui.show()
            ui.root.update()
            app.prepare_speech()
            print("Warmup ms",wait(lambda: "ready" in ui.voice_status.get()),ui.voice_status.get(),flush=True)
            samples, dispatch = [], []
            for j, expected in [(0,"spotify"),(1,"epic_games_launcher"),(10,"God's Plan"),(11,"One Dance"),(12,"The Adults Are Talking"),(8,None)]:
                with wave.open(f".bench/commands/0-{j}.wav","rb") as clip:
                    pcm = clip.readframes(clip.getnframes()) + bytes(8000)
                log.clear()
                @contextmanager
                def fake_stream(callback):
                    callback(pcm,len(pcm)//2,None,False)
                    app.capture._release("f8")
                    yield
                app.capture.stream = fake_stream
                before = len(app.history)
                app.capture._begin()
                delay = wait(lambda: len(app.history)>before and app.pending is None)
                assert "Mic startup" in app.history[0].times
                samples.append(delay)
                entry = app.history[0]
                assert entry.text == ui.transcript.get() and entry.engine.startswith("Whisper")
                assert {"Recognition","Planning","Queue","Total"} <= entry.times.keys()
                if expected is not None:
                    assert entry.state == "done" and entry.plan and entry.results
                    assert entry.times["To dispatch"] <= entry.times["Total"]
                    assert entry.times["Execution"] >= 0
                    dispatch.append(entry.times["To dispatch"])
                print(delay,ui.voice_status.get(),ui.transcript.get(),log,flush=True)
                if expected is None:
                    assert not log
                else:
                    assert len(log)==1 and log[0].get("app",log[0].get("query","")).lower()==expected.lower()
            print("Warm dispatch ms",dispatch,"median",median(dispatch))
            print("Median synthetic capture to simulated result ms",median(samples))
        finally:
            ui.close()


if __name__=="__main__":
    main()
