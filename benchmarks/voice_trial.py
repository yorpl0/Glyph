"""Two Windows TTS voices, same synthetic command set. No microphone or speakers."""
from pathlib import Path
from threading import Event
import statistics
import time
import wave
import re
import sys
import win32com.client
from assistant import speech

PHRASES = ("open spotify", "open epic games", "launch deadlock", "play some drake",
           "bring up notepad", "hide discord", "search youtube for valorant gameplay",
           "open steam and minimize chrome", "don't open calculator", "play music by the weeknd")


def synthesize(root):
    voice = win32com.client.Dispatch("SAPI.SpVoice")
    for i, token in enumerate(voice.GetVoices()):
        voice.Voice = token
        for j, phrase in enumerate(PHRASES):
            path = root / f"{i}-{j}.wav"
            stream = win32com.client.Dispatch("SAPI.SpFileStream")
            stream.Format.Type = 18
            stream.Open(str(path), 3, False)
            voice.AudioOutputStream = stream
            voice.Speak(phrase)
            stream.Close()


def run(root, model):
    elapsed, hits = [], 0
    for path in sorted(root.glob("*-*.wav")):
        with wave.open(str(path)) as wav:
            assert (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) == (1,16000,2)
            audio = wav.readframes(wav.getnframes()) + bytes(8000)
        t = time.monotonic()
        words = speech.transcribe(audio, Event(), model=model)
        elapsed.append(round(1000*(time.monotonic()-t)))
        expected = PHRASES[int(path.stem.split("-")[1])]
        if re.sub(r"[^\w]", "", words.casefold()) == re.sub(r"[^\w]", "", expected):
            hits += 1
        else:
            print(path.stem, words)
    print(model, hits, "/",len(elapsed), "first ms", elapsed[0], "median warm ms", statistics.median(elapsed[1:]))


if __name__ == "__main__":
    root = Path(".bench/tts").resolve()
    root.mkdir(exist_ok=True)
    if sys.argv[1] == "generate":
        synthesize(root)
    else:
        run(root, sys.argv[1])
