from unittest.mock import Mock
import pytest

from assistant import capture, corrections, history, qwen
from assistant.contracts import Context
from tests.integration_v1.test_pipeline import pipeline

ALIASES = {"vscode":["vscode"],"vs code":["vscode"],"spotify":["spotify"]}


@pytest.mark.parametrize("heard,replacement,step",[
    ("open VF code","open VS Code",{"action":"open_app","app":"vscode"}),
    ("opens 45","open Spotify",{"action":"open_app","app":"spotify"}),
    ("play blinding lives","play Blinding Lights",{"action":"music","query":"Blinding Lights"}),
])
def test_voice_only_correction(tmp_path,heard,replacement,step):
    path = tmp_path / "corrections.json"
    corrections.save(path,{},heard,replacement,ALIASES)
    ui,log=Mock(),[]
    engine=pipeline(ui,log,recognize=lambda *_:heard.upper()+".")
    engine.aliases=ALIASES
    engine.corrections=corrections.load(path)
    record=history.Record("voice")
    engine.process(Context("a","voice",record=record),b"audio")
    assert log==[step] and record.corrected and record.text==heard.upper()+"."
    assert not ui.approve.called
    assert not corrections.lookup(engine.corrections,heard+" and open spotify",ALIASES)
    assert not corrections.save(path,engine.corrections,heard,"",ALIASES)
    assert not corrections.load(path)
    if step["action"]=="music":
        engine.process(Context("b","text"),heard)
        assert log[-1]["query"]=="blinding lives"


@pytest.mark.parametrize("heard,value",[
    ("open spotify","close spotify"),("open steam","open VS Code and Spotify"),
    ("play something","play Drake then close Discord"),("open calculator","play Drake"),
    ("don't open spotify","open spotify"),("open steam or notepad","open spotify"),
    ("type hello","open spotify"),("open spotify then close firefox","open spotify")
])
def test_teach_rejects_unsafe_or_incomplete_targets(heard,value):
    assert corrections.parse(heard,value,ALIASES) is None


def test_invalid_storage_and_removed_app(tmp_path):
    path=tmp_path/"corrections.json"
    path.write_text("not JSON")
    assert corrections.load(path)=={}
    assert corrections.lookup({"open x":{"action":"close_app","app":"spotify"}},"open x",ALIASES) is None
    entries=corrections.save(path,{},"open x","open Spotify",ALIASES)
    assert corrections.lookup(entries,"open x",{}).kind=="clarify"


def test_on_demand_mic_fallback(monkeypatch):
    import sounddevice as sd
    monkeypatch.setattr(capture,"_preferred",{})
    monkeypatch.setattr(capture,"microphones",lambda:{"buds":[4,5]})
    monkeypatch.setattr(sd,"query_devices",lambda i:dict(name="buds",max_input_channels=1,
                                                       hostapi=i,default_samplerate=48000))
    monkeypatch.setattr(sd,"query_hostapis",lambda i:dict(name="Windows WASAPI" if i==4 else "Windows DirectSound"))
    attempts=[]
    stream=Mock()
    def open_input(**kw):
        attempts.append(kw["device"])
        if kw["device"]==4:
            assert "extra_settings" in kw
            raise sd.PortAudioError("format")
        return stream
    monkeypatch.setattr(sd,"RawInputStream",open_input)
    for _ in range(2):
        with capture._stream(None,"buds"):
            pass
    assert attempts==[4,5,5] and stream.close.call_count==2
    monkeypatch.setattr(sd,"query_devices",lambda i:dict(name="another mic"))
    with pytest.raises(OSError):
        with capture._stream(None,"buds"):
            pytest.fail()
    assert attempts==[4,5,5]


def test_preload_opt_in(monkeypatch):
    model=qwen.Qwen()
    start=Mock()
    monkeypatch.setattr(model,"_start",start)
    for mode in ("Gaming","Lightweight","Balanced"):
        model.mode=mode
        model.preload()
    start.assert_not_called()
    model.mode="Performance"
    model.preload()
    model.proc=Mock()
    model.proc.poll.return_value=None
    model.preload()
    start.assert_called_once()


def test_release_timestamp_is_first_signal(monkeypatch):
    mic=capture.Capture(None,None,None,None)
    monkeypatch.setattr(capture,"monotonic",Mock(side_effect=[2,3]))
    mic._release("f8")
    mic._end()
    assert mic.released_at==2
