"""Offline synthetic speech to plan. No system audio, mic capture or execution."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import wave

from benchmarks import voice_trial
from assistant import commands, hybrid, preferences, qwen, speech
from assistant.actions import apps
from tests.stress_glyph import Context, Session, flatten

PHRASES = ("open spotify", "open discord firefox and spotify", "hide firefox and discord",
           "open notepad then minimize it", "play some drake then open firefox",
           "play drake close discord and close firefox","play shut up and dance",
           "turn the volume down by twenty five", "minimize the first two",
           "close the last one", "maximize the second one", "close everything I just opened",
           "keep discord in the background with firefox in the foreground",
           "open epic games", "open steam as well as discord",
           "put firefox and notepad side by side","open firefox and discord side by side",
           "move firefox to my second monitor","mute my microphone in discord",
           "show my latest download","find the tab where i was watching youtube",
           "play my liked songs and shuffle them","open firefox but keep discord in the background",
           "don't open calculator", "play drake but don't close firefox", "open discord or firefox")


def main():
    settings=Path(os.environ["LOCALAPPDATA"])/"DesktopAssistant"/"preferences.json"
    name,mode,_,vocab=preferences.load(settings,with_vocabulary=True)
    recognizer=speech.Recognizer(preferences.SPEECH[name],gaming=mode=="Gaming",vocabulary=vocab)
    aliases=apps.aliases()
    from tests.support import window
    names=("discord","firefox","spotify")
    session=Session(group=names,opened={n:window(n) for n in names})
    model=qwen.Qwen(mode)
    def plan(text):
        ctx=Context("a","voice")
        text=commands.voice_suggestion(text,aliases) or text
        result=session.followup(text,ctx,aliases)
        if result is None:
            result,_=hybrid.plan(text,ctx,aliases,lambda _:None,model,lambda *_:None,windows=lambda a:[window(a)])
        steps=flatten(result)
        return [(a,str(b).casefold()) for a,b in steps] if steps else None

    try:
        with TemporaryDirectory() as temp:
            root=Path(temp)
            voice_trial.PHRASES=PHRASES
            voice_trial.synthesize(root)
            expected=[plan(t) for t in PHRASES]
            assert all(expected[:-3]) and not any(expected[-3:]),expected
            files=list(root.glob("*.wav"))
            assert files
            failures=0
            for path in sorted(files):
                with wave.open(str(path)) as wav:
                    assert (wav.getnchannels(),wav.getframerate(),wav.getsampwidth())==(1,16000,2)
                    text=recognizer(wav.readframes(wav.getnframes())+bytes(8000),Event())
                index=int(path.stem.split("-")[1])
                output=plan(text)
                if output!=expected[index]:
                    print(path.stem,PHRASES[index],"heard",repr(text),"=>",output,flush=True)
                    failures+=1
            print(name,recognizer.device,len(files)-failures,"/",len(files),"matched typed plans")
            if failures:
                raise SystemExit(1)
    finally:
        model.close()


if __name__=="__main__":
    main()
