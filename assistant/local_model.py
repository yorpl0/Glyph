"""Offline GLiNER2.5 inference isolated from the desktop and speech packages."""
import json
import os
from pathlib import Path
from queue import Queue, Empty
import subprocess
import sys
from threading import Thread, Timer, Lock, current_thread
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".bench" / "eval" / "Scripts" / "python.exe"
MODEL = ROOT / ".bench" / "models" / "decide"


def serve():
    # Keep the protocol separate from library messages on stdout.
    replies, sys.stdout = sys.stdout, sys.stderr
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      TOKENIZERS_PARALLELISM="false")
    import torch
    from gliner2 import AutoExtractor
    torch.set_num_threads(4)
    model = AutoExtractor.from_pretrained(str(MODEL)).to("cpu").eval()
    for line in sys.stdin:
        text, options = json.loads(line)
        labels = list(options.values())
        with torch.inference_mode():
            answer = model.classify_text(text, {"intent": labels}, include_confidence=True)["intent"]
        choice = dict(zip(labels, options)).get(answer["label"], "clarify")
        print(json.dumps([choice, answer["confidence"]]), file=replies, flush=True)


class Unavailable(RuntimeError):
    pass


def read_replies(pipe, replies):
    try:
        for line in pipe:
            replies.put(line)
    finally:
        replies.put(None)
        pipe.close()


class LocalModel:
    """Single caller, with bounded waits, cancellation and idle memory release."""
    def __init__(self):
        self.process = self.timer = None
        self.lock = Lock()

    def _start(self):
        if not RUNTIME.exists() or not (MODEL / "model.safetensors").exists():
            raise Unavailable("GLiNER files missing. See README for local setup.")
        env = {k: v for k, v in os.environ.items() if k.upper() != "TYPESAFE_API_KEY"}
        self.process = subprocess.Popen(
            [str(RUNTIME), "-I", "-u", str(Path(__file__).resolve())], env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW, text=True, encoding="utf-8")
        self.replies = Queue()
        Thread(target=read_replies, args=(self.process.stdout, self.replies), daemon=True).start()

    def _release(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        proc, self.process = self.process, None
        if proc:
            if proc.poll() is None:
                proc.terminate()
            proc.stdin.close()
            proc.wait(timeout=3)

    def close(self):
        with self.lock:
            self._release()

    def _expire(self, proc):
        with self.lock:
            if self.process is proc and self.timer is current_thread():
                self._release()

    def predict(self, text, choices, stop):
        with self.lock:
            if stop.is_set():
                return "clarify", 0
            if self.timer:
                self.timer.cancel()
            try:
                if not self.process or self.process.poll() is not None:
                    self._release()
                    self._start()
                options = dict(choices, clarify="other or unclear")
                self.process.stdin.write(json.dumps([text, options]) + "\n")
                self.process.stdin.flush()
                end = monotonic() + 75
                while not stop.is_set():
                    if monotonic() > end:
                        self._release()
                        raise Unavailable("GLiNER timed out. Try a direct command like “open Spotify”.")
                    try:
                        line = self.replies.get(timeout=.1)
                    except Empty:
                        continue
                    if not line:
                        raise OSError()
                    key, confidence = json.loads(line)
                    if (key not in options or type(confidence) not in (float, int)
                            or not 0 <= confidence <= 1):
                        raise ValueError()
                    self.timer = Timer(300, self._expire, args=(self.process,))
                    self.timer.daemon = True
                    self.timer.start()
                    return key, confidence
                self._release()
                return "clarify", 0
            except (OSError, TypeError, ValueError, subprocess.SubprocessError) as exc:
                self._release()
                raise Unavailable("Local model unavailable. Try a direct command like “open Spotify”.") from exc


if __name__ == "__main__":
    serve()
