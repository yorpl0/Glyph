"""Opt-in offline speech comparison. This module has no action dispatcher."""
from dataclasses import dataclass
import json
import re
from statistics import median
import subprocess
from threading import Event, Thread
from time import monotonic
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
from rapidfuzz.distance import Levenshtein

from . import hybrid, preferences, speech
from .contracts import Context
from .overlay import BG, PANEL, FG, MUTED, MONO, button

PROMPTS = (
    "Open Spotify", "Open browser", "Open Notepad", "Open Epic Games",
    "Play some Drake", "Play God's Plan", "Open Discord, Firefox and Spotify",
    "Minimize Discord and Spotify", "Set volume to thirty percent", "Don't open Calculator",
    "Close Discord, Firefox and Spotify", "Open Firefox and Notepad, then set volume to 30 percent",
    "Launch Steam", "Open VS Code", "Open file explorer", "Switch to Firefox",
    "Maximize Notepad", "Hide Discord", "Play One Dance", "Play The Adults Are Talking",
    "Play Shut Up and Dance", "Search YouTube for jazz piano", "Mute volume",
    "Set brightness to fifty percent", "Open Calculator", "Play music by The Weeknd",
    "Open Spotify and play some Drake", "Play Drake, then close Discord and Firefox",
    "Bring up Spotify and Notepad", "Open Notepad and type hello",
)
MODELS = tuple((label, preferences.SPEECH[label]) for label in
               ("Whisper", "Whisper English", "Whisper Turbo", "Parakeet") if label in preferences.SPEECH)


def words(text):
    return re.findall(r"\w+", text.casefold().replace("’", "'").replace("'", ""))


def intent(text, aliases):
    # Compare deterministic, local plans only. Never query a model or run a routine.
    decision, review = hybrid.plan(text, Context("calibration", "voice"), aliases,
                                   lambda _: None, SimpleNamespace(mode="Lightweight"), lambda *_: None)
    if decision.plan and not review:
        return json.dumps(decision.plan, sort_keys=True).casefold()
    if decision.kind == "unsupported" and "negative" in decision.message:
        return "negative"
    return None


def gpu_memory():
    """Whole-device snapshot, not per-process memory."""
    try:
        return int(subprocess.check_output(
            ["nvidia-smi", "--id=0", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=3, stderr=subprocess.DEVNULL))
    except (OSError, ValueError, subprocess.TimeoutExpired, subprocess.CalledProcessError, AttributeError):
        return None


@dataclass
class Score:
    name: str
    device: str
    rows: list
    memory: int | None

    @property
    def matched(self):
        return sum(row[2] is True for row in self.rows)

    @property
    def latency(self):
        return round(median(row[3] for row in self.rows))

    def summary(self):
        scored = sum(row[2] is not None for row in self.rows)
        exact = sum(words(row[0]) == words(row[1]) for row in self.rows)
        total = sum(len(words(row[0])) for row in self.rows)
        errors = sum(Levenshtein.distance(words(row[0]), words(row[1])) for row in self.rows)
        gpu = f"{self.memory} MiB" if self.memory is not None else "—"
        return (f"{self.name:<14} {self.device:<5}  {self.matched:>2}/{scored:<2}    "
                f"{exact:>2}/{len(self.rows):<2}  {errors/max(1,total):>5.0%}   {self.latency:>4} ms   {gpu}")


def compare(clips, aliases, stop, progress, *, gaming=False, vocabulary=""):
    references = [(prompt, pcm, intent(prompt, aliases)) for prompt, pcm in clips]
    scores, errors = [], []
    for label, model in MODELS:
        if stop.is_set():
            break
        try:
            progress(f"Preparing {label}…")
            recognizer = speech.Recognizer(model, gaming=gaming, vocabulary=vocabulary)
            recognizer.prepare()
            if stop.is_set():
                break
            memory = gpu_memory() if recognizer.device == "cuda" else None
            rows = []
            for index, (prompt, pcm, expected) in enumerate(references, 1):
                if stop.is_set():
                    break
                progress(f"{label}   /   {index} of {len(clips)}")
                start = monotonic()
                heard = recognizer(pcm, stop)
                ms = round((monotonic()-start)*1000)
                match = intent(heard, aliases) == expected if expected is not None else None
                rows.append((prompt, heard, match, ms))
            if rows and not stop.is_set():
                scores.append(Score(label, recognizer.device, rows, memory))
        except Exception as exc:
            errors.append(f"{label} unavailable · {exc}")
    scores.sort(key=lambda s: (-s.matched, s.latency))
    return scores, errors


def show(app):
    if app.pending or app.listening or app.auto.busy() or app.ui.configuring:
        app.ui.info.set("Finish the current task first.")
        return
    with app.capture.lock:
        if app.capture.worker and app.capture.worker.is_alive():
            app.ui.info.set("Release F8 and wait for the microphone to finish.")
            return
        app.calibration = Session(app)
        app.ui.configuring = True


class Session:
    def __init__(self, app):
        self.app = app
        self.clips = {}
        self.scores = []
        self.busy = self.recording = self.closed = False
        self.stop = Event()
        ui = app.ui
        self.dialog = d = tk.Toplevel(ui.root, bg=BG, padx=20, pady=16)
        d.title("Glyph · Voice calibration")
        d.transient(ui.root)
        d.grab_set()
        d.protocol("WM_DELETE_WINDOW", self.close)
        d.bind("<Escape>", lambda _: self.close())
        tk.Label(d, text="V O I C E    /    Calibration", font=(MONO, 13), fg=FG, bg=BG).pack(anchor="w")
        tk.Label(d, text="Hold F8, read the selected line, then release. Commands never run here.\n"
                 "Clips stay in memory until you close this panel. Compare anytime or finish all 30.",
                 justify="left", fg=MUTED, bg=BG).pack(anchor="w", pady=9)
        self.prompt = ttk.Combobox(d, state="readonly", width=66, font=(MONO, 11))
        self.prompt.pack(fill="x")
        self.select(0)
        self.status = tk.StringVar(value=f"Ready   /   {app.mic}")
        tk.Label(d, textvariable=self.status, fg=FG, bg=BG, font=(MONO, 10),
                 anchor="w", wraplength=620).pack(fill="x", pady=9)
        row = tk.Frame(d, bg=BG)
        row.pack(fill="x")
        self.run = button(row, "Compare", self.start, True)
        self.run.pack(side="left")
        self.run.configure(state="disabled")
        self.cancel_button = button(row, "Cancel comparison", self.cancel)
        self.cancel_button.pack(side="left", padx=6)
        self.cancel_button.configure(state="disabled")
        button(row, "Close", self.close).pack(side="right")
        box = tk.Frame(d, bg=PANEL)
        box.pack(fill="both", expand=True, pady=12)
        self.output = tk.Text(box, width=76, height=14, bg=PANEL, fg=FG, font=(MONO, 10),
                              relief="flat", wrap="word", padx=10, pady=8)
        bar = tk.Scrollbar(box, command=self.output.yview)
        bar.pack(side="right", fill="y")
        self.output.configure(yscrollcommand=bar.set)
        self.output.pack(fill="both", expand=True)
        self.write("Select a line again to replace a recording.\n\n"
                   "The comparison checks words, planned actions and median recognition time.\n"
                   "No model changes until you choose one and click Apply.")
        controls = tk.Frame(d, bg=BG)
        controls.pack(fill="x")
        self.choice = ttk.Combobox(controls, state="readonly", width=18)
        self.choice.pack(side="left")
        self.apply = button(controls, "Apply", self.save)
        self.apply.pack(side="left", padx=6)
        self.apply.configure(state="disabled")
        tk.Label(controls, text=f"Current   /   {app.engine.speech_name}", bg=BG, fg=MUTED).pack(side="right")
        app.capture.calibration = tuple(
            (lambda value, fn=fn: ui.post(self.receive, fn, value))
            for fn in (self.listen, self.level, self.audio, self.error))
        d.focus_force()

    def receive(self, fn, value):
        if not self.closed:
            fn(value)

    def select(self, index):
        self.prompt.configure(values=[f"{i+1:02} {'✓' if i in self.clips else '·'}  {line}"
                                      for i, line in enumerate(PROMPTS)])
        self.prompt.current(index)

    def write(self, text):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def listen(self, active):
        if self.busy:
            self.app.capture.cancel()
        elif active:
            self.recording = True
            self.index = self.prompt.current()
            self.prompt.configure(state="disabled")
            self.run.configure(state="disabled")
            self.apply.configure(state="disabled")
            self.status.set("Connecting microphone…")

    def level(self, peak):
        if self.recording:
            self.status.set("Speak now   " + "▮" * max(0, peak.bit_length()-5))

    def error(self, message):
        if self.busy:
            return
        self.recording = False
        self.prompt.configure(state="readonly")
        self.status.set(message)
        self.run.configure(state="normal" if self.clips else "disabled")
        self.apply.configure(state="normal" if self.scores else "disabled")

    def audio(self, pcm):
        if not self.recording or self.busy:
            return
        from array import array
        peak = max(map(abs, array("h", pcm)), default=0)
        if len(pcm) < 6400 or peak < 100:
            self.error("Too short or quiet. Hold F8 and try this line again.")
            return
        self.clips[self.index] = pcm
        self.scores.clear()
        self.choice.set("")
        self.choice.configure(values=[])
        self.write("Recorded in memory\n\n" + "\n".join(PROMPTS[i] for i in sorted(self.clips)))
        self.select(next((i for i in range(len(PROMPTS)) if i not in self.clips), self.index))
        self.error(f"{len(self.clips)}/{len(PROMPTS)} recorded   ·   {len(pcm)/32000:.1f}s   ·   "
                   + ("Input clipped. Consider recording again." if peak >= 32767 else "Ready for F8"))

    def start(self):
        if self.busy or self.recording or not self.clips:
            return
        self.busy = True
        self.stop.clear()
        self.scores.clear()
        self.prompt.configure(state="disabled")
        self.run.configure(state="disabled")
        self.apply.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.write("Testing the same clips with one local recognizer at a time…")
        clips = [(PROMPTS[i], pcm) for i, pcm in sorted(self.clips.items())]
        app = self.app
        def progress(text):
            app.ui.post(self.receive, self.status.set, text)
        def work():
            try:
                aliases = dict(app.engine.aliases())
                for key, name in app.engine.nicknames.items():
                    aliases.setdefault(key, [name])
                result = compare(clips, aliases, self.stop, progress,
                                 gaming=app.engine.model.mode == "Gaming", vocabulary=app.vocabulary)
            except Exception as exc:
                result = [], [str(exc)]
            finally:
                # The cached recognizer may now be different from the live one.
                app.engine.recognize.warmed = False
                app.ui.post(app.prepare_speech)
            app.ui.post(self.receive, self.finished, result)
        Thread(target=work, daemon=True, name="speech-comparison").start()

    def finished(self, result):
        self.busy = False
        self.cancel_button.configure(state="disabled")
        self.scores, errors = result
        if self.stop.is_set():
            self.scores.clear()
            self.write("Recordings are still available for another comparison.")
            self.error("Comparison cancelled.")
            return
        lines = ["Model          Mode   Plans    Exact    WER    Median    GPU used"]
        lines.extend(score.summary() for score in self.scores)
        lines += ["", "Plans and exact text show matches / scored clips. WER is word error rate.",
                  "GPU used is device-wide after warmup. Unscored plans show —.", *errors]
        for score in self.scores:
            lines += ["", score.name.upper()]
            for prompt, heard, match, ms in score.rows:
                icon = "—" if match is None else "OK" if match else "MISS"
                lines += [f"{icon}   {ms} ms   {prompt}", f"    Heard   {heard or '(silence)'}"]
        self.write("\n".join(lines))
        names = [score.name for score in self.scores if score.name in preferences.SPEECH]
        self.choice.configure(values=names)
        self.choice.set(names[0] if names else "")
        self.error("Ranked by matching plans, then speed. More clips improve confidence."
                   if names else "No comparison available. See details below.")

    def save(self):
        name = self.choice.get()
        if not self.busy and not self.recording and name in [s.name for s in self.scores]:
            app = self.app
            try:
                preferences.save_settings(app, name, app.engine.model.mode, app.engine.nicknames, app.vocabulary)
            except OSError:
                self.status.set("Could not save settings.")
                return
            self.close()

    def cancel(self):
        if self.busy:
            self.stop.set()
            self.status.set("Stopping after the current recognition…")
        elif self.recording:
            self.error("Recording cancelled.")

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.stop.set()
        self.clips.clear()
        self.scores.clear()
        app = self.app
        with app.capture.lock:
            app.capture.cancel()
            app.capture.calibration = None
        app.calibration = None
        app.ui.configuring = False
        self.dialog.destroy()
        app.ui.entry.focus_set()
