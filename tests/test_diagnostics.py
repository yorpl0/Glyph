from contextlib import contextmanager
from threading import Event
from unittest.mock import Mock

from assistant import calibration
from assistant.capture import Capture
from assistant.contracts import Context
from assistant.history import Record
from tests.integration_v1.test_pipeline import pipeline


def test_delayed_command_keeps_transcript_and_correction():
    ui, log = Mock(), []
    ui.approve.return_value = True
    engine = pipeline(ui, log, recognize=lambda *_: "Open Spot If I.")
    engine.aliases = {"spotify": ["spotify"]}
    record = Record("voice")
    engine.process(Context("test","voice",record=record), b"sample")
    assert record.text == "Open Spot If I."
    assert record.corrected == "open spotify"
    assert record.plan == ["open app spotify"] and record.state == "done"
    assert "Review" in record.times and "sample" not in record.detail()
    assert record.times["To dispatch"] <= record.times["Total"]


def test_declined_command_shows_outcome():
    ui, log = Mock(), []
    ui.approve.return_value = False
    entry = Record("text", "close Notepad")
    pipeline(ui, log).process(Context("test","text",record=entry), entry.text)
    assert entry.state == "denied" and entry.plan == ["close app notepad"]
    assert not log and "denied" in entry.detail()


def test_capture_destination_pinned_even_if_session_closes():
    normal, testing = [], []
    entered, proceed = Event(), Event()
    @contextmanager
    def stream(callback):
        entered.set()
        assert proceed.wait(2)
        callback(b"xx",1,None,False)
        cap.released.set()
        yield
    cap = Capture(normal.append, None, None, normal.append, stream=stream)
    cap.calibration = (testing.append, lambda _:None, testing.append, testing.append)
    cap._begin()
    assert entered.wait(2)
    cap.calibration = None
    proceed.set()
    cap.worker.join(2)
    assert not normal and testing == [True, False, b"xx"]


def test_scores_rank_actions_and_do_not_dispatch(monkeypatch):
    clips = [("Open Spotify", b"one"), ("Don't open Calculator", b"two")]
    seen = []
    class Fake:
        device = "cpu"
        def __init__(self, name, **kwargs):
            self.name = name
        def prepare(self):
            if self.name == "turbo":
                raise RuntimeError("missing")
        def __call__(self, data, stop):
            seen.append(data)
            if data == b"two":
                return "open calculator" if self.name == "small" else "don't open calculator"
            return "Launch Spotify."
    monkeypatch.setattr(calibration,"MODELS",(("Whisper","small"),("Whisper English","english"),
                                             ("Whisper Turbo","turbo"),("Parakeet","parakeet")))
    monkeypatch.setattr(calibration.speech,"Recognizer",Fake)
    aliases = {"spotify":["spotify"],"calculator":["calculator"]}
    scores, errors = calibration.compare(clips, aliases, Event(), lambda _: None)
    assert seen == [b"one",b"two"]*3
    assert [s.matched for s in scores] == [2,2,1]
    assert "25%" not in scores[0].summary() and "20%" in scores[0].summary()
    assert len(errors)==1 and "missing" in errors[0]
    stop = Event()
    stop.set()
    assert calibration.compare(clips, aliases, stop, lambda _:None) == ([],[])
