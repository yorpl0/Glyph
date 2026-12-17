"""Standalone in-memory recognizer. No microphone or command dispatch."""
from functools import lru_cache
import os
from pathlib import Path
import sys
from threading import Lock

TURBO = Path(__file__).resolve().parents[1] / ".bench" / "whisper-turbo"
ENGLISH = TURBO.parent / "whisper-en"
COMMAND_HINT = ("Windows commands. Open Spotify, Notepad, Discord, Steam, Deadlock, Epic Games, "
                "Chrome, VS Code, Valorant, YouTube. Music by Drake, The Weeknd, The Strokes, Kendrick Lamar. "
                "Open Firefox and Notepad, then set volume to 30 percent. "
                "Minimize Discord and Firefox. Maximize Spotify and Notepad.")


@lru_cache(maxsize=1)
def _cuda_paths():
    if sys.platform != "win32":
        return []
    # Keep DLL registration handles alive. Do not change the system PATH.
    root = Path(sys.prefix) / "Lib/site-packages/nvidia"
    folders = [root / name / "bin" for name in ("cublas","cuda_nvrtc")]
    folders = [folder for folder in folders if folder.is_dir()]
    if folders:
        os.environ["PATH"] = os.pathsep.join([*map(str,folders),os.environ.get("PATH","")])
    return [os.add_dll_directory(str(folder)) for folder in folders]

APP_HINT = ("Spotify, Notepad, Google Chrome, Calculator, File Explorer, VS Code, "
            "Discord, Microsoft Edge, Firefox, Steam, Epic Games, Deadlock, Drake, Paint, Brave.")


@lru_cache(maxsize=1)
def _engine(name, device):
    if name in ("parakeet", "moonshine"):
        import sherpa_onnx
        root = Path(__file__).resolve().parents[1] / ".bench" / name
        parts = (["encoder", "decoder", "joiner"] if name == "parakeet" else
                 ["encode", "uncached_decode", "cached_decode"])
        paths = [root / (p + ".int8.onnx") for p in parts] + [root / "tokens.txt"]
        if name == "moonshine":
            paths.insert(0, root / "preprocess.onnx")
        if not all(p.is_file() for p in paths):
            raise FileNotFoundError(f"Missing {name} files. Run benchmarks/download_speech.py")
        if name == "moonshine":
            return sherpa_onnx.OfflineRecognizer.from_moonshine(*map(str, paths), num_threads=4)
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            *map(str, paths), num_threads=4, feature_dim=128, model_type="nemo_transducer")
    if device == "cuda":
        _cuda_paths()
    from faster_whisper import WhisperModel
    if name == "small":
        from faster_whisper.utils import download_model
        try:
            name = download_model(name, local_files_only=True)
        except FileNotFoundError:
            pass  # First use on a fresh install can still obtain the model.
    if name in ("turbo", "english"):
        folder = TURBO if name == "turbo" else ENGLISH
        if not (folder/"model.bin").is_file():
            raise FileNotFoundError(f"Whisper {name} is not installed")
        name = str(folder)
    return WhisperModel(name, device=device,
                        compute_type="float16" if device == "cuda" else "int8")


def transcribe(pcm, stop, *, model=None, device=None, language=None, hint=None, engine=None, beam=None):
    if not pcm or stop.is_set():
        return ""
    if len(pcm) % 2:
        raise ValueError("Expected 16-bit PCM")
    import numpy as np
    samples = np.frombuffer(pcm, dtype="<i2")
    if np.max(np.abs(samples.astype(np.int32))) < 100:
        return ""
    audio = samples.astype(np.float32) / 32768
    try:
        name = model or os.getenv("ASSISTANT_MODEL", "small")
        device = device or os.getenv("ASSISTANT_DEVICE", "cpu")
        backend = engine if engine is not None else _engine(name, device)
        if stop.is_set():
            return ""
        if name in ("parakeet", "moonshine"):
            stream = backend.create_stream()
            stream.accept_waveform(16000, audio)
            backend.decode_stream(stream)
            return "" if stop.is_set() else " ".join(stream.result.text.split())
        segments, _ = backend.transcribe(
            audio, language=language or os.getenv("ASSISTANT_LANGUAGE", "en") or None,
            initial_prompt=(hint if hint is not None else os.getenv("ASSISTANT_HINT", APP_HINT)) or None,
            vad_filter=True, condition_on_previous_text=False,
            beam_size=beam or (3 if device == "cuda" else 1), temperature=0.0)
        words = []
        for segment in segments:
            if stop.is_set():
                return ""
            words.append(segment.text)
        return "" if stop.is_set() else " ".join(" ".join(words).split())
    except Exception as exc:
        raise RuntimeError(f"Speech recognition unavailable ({exc}). Typed input still works.") from exc


_inference = Lock()


class Recognizer:
    """One resident engine. Serialize background warmup, switches and F8 audio."""
    def __init__(self, name, *, gaming=False, vocabulary=""):
        self.name = name
        self.hint = os.getenv("ASSISTANT_HINT", COMMAND_HINT)
        if vocabulary.strip():
            self.hint += " " + vocabulary.strip()[:240]
        self.device = "cpu" if gaming or name in ("parakeet","moonshine") else os.getenv("ASSISTANT_DEVICE","cuda")
        self.warmed = False

    def _run(self, action):
        with _inference:
            try:
                return action()
            except (RuntimeError, OSError, ValueError):
                if self.device != "cuda":
                    raise
                self.device = "cpu"
                _engine.cache_clear()
            return action()

    def prepare(self):
        def warm():
            if self.warmed:
                return
            import numpy as np
            backend = _engine(self.name, self.device)
            if self.name not in ("parakeet","moonshine"):
                from faster_whisper.vad import get_speech_timestamps
                silence = np.zeros(16000,dtype=np.float32)
                get_speech_timestamps(silence)
                if self.device == "cuda":
                    # Warm encoder and decoder without opening the microphone.
                    segments, _ = backend.transcribe(silence, language="en", temperature=0.0,
                                                     beam_size=1, max_new_tokens=4)
                    list(segments)
            self.warmed = True
        self._run(warm)

    def __call__(self, pcm, stop):
        if stop.is_set():
            return ""
        return self._run(lambda: transcribe(pcm,stop,model=self.name,device=self.device,hint=self.hint))


def evaluate(samples, model, device):
    from statistics import median, quantiles
    from time import perf_counter
    from threading import Event
    import re
    import wave

    cold, warm = None, []
    checks = {k: [] for k in ("app", "number", "expected")}
    for item in samples:
        with wave.open(str(item["file"])) as f:
            if (f.getnchannels(), f.getframerate(), f.getsampwidth()) != (1, 16000, 2):
                raise ValueError("Use mono 16 kHz signed 16-bit WAV")
            data = f.readframes(f.getnframes())
        start = perf_counter()
        actual = transcribe(data, Event(), model=model, device=device).casefold().strip()
        elapsed = round((perf_counter() - start) * 1000, 1)
        if cold is None:
            cold = elapsed
        else:
            warm.append(elapsed)
        for key, matches in checks.items():
            if key in item:
                value = str(item[key]).casefold().strip()
                if key == "expected":
                    matches.append(actual == value)
                else:
                    matches.append(bool(re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", actual)))

    return dict(model=model, device=device, cold_ms=cold, samples=len(samples),
                median_ms=median(warm) if warm else None,
                p95_ms=quantiles(warm, n=100, method="inclusive")[94] if len(warm) >= 2 else None,
                matches={key: [sum(v), len(v)] for key, v in checks.items()})


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--models", nargs="+", default=["small", "large-v3-turbo"])
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    args = parser.parse_args()
    examples = json.loads(args.manifest.read_text(encoding="utf8"))
    for item in examples:
        item["file"] = args.manifest.parent / item["file"]
    for name in args.models:
        _engine.cache_clear()
        print(json.dumps(evaluate(examples, name, args.device)))
