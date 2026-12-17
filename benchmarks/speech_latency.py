"""Reproducible short-command ASR trial. Local synthetic clips only, no dispatch."""
from pathlib import Path
import argparse
import os
import re
import statistics
import sys
import time
import wave
from threading import Event

import numpy as np
from benchmarks import voice_trial
from assistant import speech

PHRASES = voice_trial.PHRASES + (
    "play God's Plan", "play one dance", "play the adults are talking", "play the strokes on Spotify",
    "open discord", "switch to chrome", "open calculator", "open VS Code",
    "don't close notepad", "don't play music", "play Blinding Lights", "play someone like you",
    "play yellow by Coldplay", "launch paint", "play music by Kendrick Lamar",
    "minimize Spotify", "open notepad and type hello", "next track", "play Starboy",
    "open file explorer")
ROOT = Path(".bench/commands").resolve()
EXTRA = ("open google chrome", "play take on me", "play lose yourself", "play heat waves",
         "play night changes", "play hotline bling", "play shape of you", "minimize discord",
         "open spotify and minimize steam", "switch to notepad", "play bohemian rhapsody",
         "play toxic by britney spears", "don't open spotify", "maximize calculator",
         "search youtube for jazz piano")


def clips(noisy):
    for path in sorted(ROOT.glob("*-*.wav")):
        i,j = map(int,path.stem.split("-"))
        with wave.open(str(path)) as wav:
            assert (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) == (1,16000,2)
            audio = wav.readframes(wav.getnframes()) + bytes(8000)
        if noisy:
            # Simulated narrow bandwidth and 15 dB noise, not a real headset recording.
            y = np.frombuffer(audio,dtype="<i2").astype(float)
            y = np.repeat((y[::2][:len(y)//2] + y[1::2])*.5,2)
            rng = np.random.default_rng(i*100+j)
            y += rng.normal(0, y.std() / 10**.75, size=len(y))
            audio = np.clip(y,-32768,32767).astype("<i2").tobytes()
        yield path.stem,PHRASES[j],audio


def norm(text):
    return re.sub(r"[^\w]", "", text.casefold())


def trial(args):
    samples = list(clips(args.noisy))
    assert len(samples)==2*len(PHRASES)
    times, hits, negations = [],0,0
    for name,expected,audio in samples:
        t = time.perf_counter()
        actual = speech.transcribe(audio, Event(), model=args.model, device=args.device, beam=args.beam,
                                   hint=speech.COMMAND_HINT if args.tuned else None)
        times.append(round(1000*(time.perf_counter()-t)))
        if norm(actual)==norm(expected):
            hits += 1
        else:
            print(name,actual,flush=True)
        if expected.startswith("don't") and not re.search(r"don['’]?t|do not",actual,re.I):
            negations += 1
    print(args.model, args.device, "noisy" if args.noisy else "clean", hits, "/",len(times),
          "negations missed",negations,"first",times[0],"median", statistics.median(times[1:]),
          "p95",sorted(times[1:])[int(.95*(len(times)-1))],"ms",flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--beam", type=int)
    parser.add_argument("--noisy", action="store_true")
    parser.add_argument("--extra", action="store_true")
    parser.add_argument("--tuned", action="store_true")
    args = parser.parse_args()
    if args.extra:
        PHRASES = EXTRA
        ROOT = ROOT.parent / "commands-extra"
    if args.model == "generate":
        ROOT.mkdir(parents=True, exist_ok=True)
        voice_trial.PHRASES = PHRASES
        voice_trial.synthesize(ROOT)
    else:
        os.environ["HF_HUB_OFFLINE"]="1"
        trial(args)
