"""Assemble the desktop application. The Tk thread owns request admission."""
import os
from pathlib import Path
from queue import Queue
from threading import Thread
from time import monotonic
from collections import deque
from . import history, corrections
from .session import Session
from uuid import uuid4

from . import commands, hybrid, jev, local_model, qwen, runner, speech
from .contracts import Context
from .actions import apps, browser, group, system, media, layout, integrations
from .actions import input as controls
from .capture import Capture, DEFAULT, _stream, microphones
from .overlay import Overlay


def handlers():
    return {key: fn for module in (apps, browser, controls, system, group, media, layout, integrations)
            for key, fn in module.HANDLERS.items()}


class Engine:
    def __init__(self, ui, lookup, *, recognize=speech.transcribe, choose=jev.choose,
                 actions=None, aliases=apps.aliases, execute=runner.run, model=None):
        self.ui, self.lookup = ui, lookup
        self.recognize, self.choose = recognize, choose
        self.actions = handlers() if actions is None else actions
        self.aliases, self.execute = aliases, execute
        self.model = qwen.Qwen() if model is None else model
        self.session = Session()
        self.personal = None
        self.speech_name = "Whisper"
        self.nicknames = {}
        self.corrections = {}

    @property
    def last_music(self):
        return self.session.music or None

    def process(self, ctx, value):
        provider = ""
        review = False

        record = ctx.record
        plan = saved = heard = None
        planning = monotonic()
        if record:
            record.mark("Queue", record.started)

        def approve(*args):
            if record and plan and not record.plan:
                record.plan = [history.describe(step) for step in plan["steps"]]
            start = monotonic()
            try:
                return self.ui.approve(*args)
            finally:
                if record:
                    record.reviewing += monotonic()-start
                    record.times["Review"] = round(record.reviewing*1000)

        def report(state, message):
            if record and state not in ("interpreting", "transcript"):
                if "Planning" not in record.times and planning is not None:
                    record.mark("Planning", planning + record.reviewing)
                record.finish(state, message)
            if not ctx.stop.is_set():
                self.ui.emit(ctx.request_id, state, message)

        if ctx.stop.is_set():
            return
        if ctx.source == "voice":
            report("interpreting", "Transcribing locally…")
            started = monotonic()
            planning = None
            if record:
                record.engine = self.speech_name
            try:
                value = self.recognize(value, ctx.stop).strip()
            finally:
                if record:
                    record.mark("Recognition", started)
            planning = monotonic()
            if record:
                record.text = value
                record.engine += " " + getattr(self.recognize, "device", "").upper()
            if ctx.stop.is_set():
                return
            if isinstance(self.recognize, speech.Recognizer):
                elapsed = round((monotonic()-started)*1000)
                self.ui.post(self.ui.speech_stats, ctx.request_id, self.recognize.device, elapsed)
            report("transcript", value)
            if not value:
                report("clarify", "No speech detected. Hold F8 while speaking.")
                return
            aliases = self.aliases() if callable(self.aliases) else self.aliases
            saved = corrections.lookup(self.corrections, value, aliases)
            if saved and saved.plan:
                corrected = corrections.describe(saved.plan["steps"][0])
                if record:
                    record.corrected = corrected
                report("transcript", corrected)
            heard = value
            suggestion = None if saved else commands.voice_suggestion(value, aliases)
            if suggestion:
                summary = f"{self.speech_name} heard: {value}\n\nDid you mean “{suggestion}”?"
                if not approve(ctx.request_id, 1, summary) or ctx.stop.is_set():
                    report("denied", "No action taken. Use Edit to correct the transcript.")
                    return
                value = suggestion
                if record:
                    record.corrected = suggestion
        if ctx.source in ("event", "schedule", "routine"):
            plan = self.lookup(value)
            if not plan:
                report("error", "The saved routine is unavailable.")
                return
        elif isinstance(self.model, qwen.Qwen) and self.choose is jev.choose:
            if ctx.source == "text":
                report("interpreting", value)
            aliases = self.aliases() if callable(self.aliases) else self.aliases
            def with_nicknames(catalog):
                merged = dict(catalog)
                for nickname,target in self.nicknames.items():
                    if target in catalog.get(target, ()):
                        merged.setdefault(nickname,[target])
                return merged
            aliases = with_nicknames(aliases)
            decision = saved
            def ask(message):
                return (not ctx.stop.is_set() and approve(ctx.request_id, 0, message) is True
                        and not ctx.stop.is_set())

            def confirm(message):
                if not ask(message):
                    raise InterruptedError("No changes saved.")

            if self.personal and not saved:
                try:
                    status = self.personal.manage(value, aliases, confirm)
                    if status:
                        report("done", status)
                        return
                    decision = self.personal.preferred(value, aliases)
                except InterruptedError as exc:
                    report("denied", str(exc))
                    return
                except (ValueError, OSError) as exc:
                    report("clarify", str(exc))
                    return
            decision = decision or self.session.followup(value, ctx, aliases)
            if decision is None and self.aliases is apps.aliases:
                missing = commands.unknown_target(value, aliases)
                if missing and not ctx.stop.is_set():
                    report("interpreting", "Looking for installed apps…")
                    apps.refresh_for(missing)
                    aliases = with_nicknames(apps.aliases())
            in_game = bool(self.aliases is apps.aliases and self.model.mode == "Balanced"
                           and ctx.active and apps.game(ctx.active.app))
            if in_game != self.model.game_active:
                self.model.close()
                self.model.game_active = in_game
            try:
                if decision is None:
                    decision, provider = hybrid.plan(value, ctx, aliases, self.lookup, self.model,
                                                     report, self.last_music,
                                                     steam=apps.steam_game if self.aliases is apps.aliases else None,
                                                     game=apps.game if self.aliases is apps.aliases else None,
                                                     windows=apps.targets if self.aliases is apps.aliases else None)
            except (qwen.OfflineError, OSError) as exc:
                report("error", str(exc))
                return
            if decision.kind != "ready":
                report("clarify", "  ".join((decision.message, *decision.options)))
                return
            plan = decision.plan
            if provider and not ctx.stop.is_set():
                summary = provider + " suggests\n\n" + "\n".join(history.describe(s) for s in plan["steps"])
                if approve(ctx.request_id, 1, summary) is not True:
                    report("denied","No action taken.")
                    return
        else:
            if ctx.source != "voice":
                report("interpreting", value)
            def consult(text, choices, stop):
                nonlocal provider, review
                if self.choose is jev.choose and not jev.api_key():
                    provider = "GLiNER 2.5"
                    report("interpreting", "GLiNER 2.5 · Checking locally…")
                    selected, score = self.model.predict(text, choices, stop)
                    if selected not in choices or not .25 <= score <= 1:
                        return "clarify"
                    review |= score < .8
                    return selected
                provider = "JEV"
                report("interpreting", "Checking the request with JEV…")
                return self.choose(text, choices, stop)

            try:
                decision = commands.route(value, ctx, self.aliases, self.lookup, consult)
            except local_model.Unavailable as exc:
                report("error", str(exc))
                return
            if decision.kind != "ready":
                message = "  ".join((decision.message, *decision.options))
                if provider:
                    message = f"{provider} could not confirm the request. " + message
                report("clarify", message)
                return
            plan = decision.plan
            if review and not ctx.stop.is_set():
                if len(plan["steps"]) != 1:
                    report("clarify", "GLiNER 2.5 is unsure. Try one command at a time.")
                    return
                step = plan["steps"][0]
                action = step["action"].replace("_app", "")
                summary = f"GLiNER 2.5 suggests “{action} {step['app']}”. Allow once?"
                if approve(ctx.request_id, 1, summary) is not True:
                    report("denied", "No action taken. Try a more specific command.")
                    return
        if ctx.stop.is_set():
            return
        if (self.aliases is apps.aliases and isinstance(self.model,qwen.Qwen)
                and self.model.mode == "Balanced" and self.model.proc
                and any((s["action"] == "open_app" and apps.game(s["app"])) or
                        (s["action"] == "launch_group" and any(map(apps.game, s["apps"])))
                        for s in plan["steps"])):
            self.model.close()
        if record:
            record.plan = [history.describe(step) for step in plan["steps"]]
            record.mark("Planning", planning + record.reviewing)
            record.mark("To dispatch", record.started)
            prior_review = record.reviewing
        executing = monotonic()
        before = ctx.active
        results = self.execute(plan, ctx, self.actions, approve, self.ui.emit)
        if record:
            record.mark("Execution", executing + record.reviewing - prior_review)
            record.results = [f"{r.status}  {r.message}" for r in results]
        if results:
            if ctx.source in ("voice","text") and not ctx.stop.is_set() and not any(
                    s["action"] == "if" for s in plan["steps"]):
                self.session.remember(plan["steps"], results, before)
                self.session.undo = ctx.changes.copy() if all(
                    s["action"] in ("tile_windows","move_monitor","minimize","maximize","launch_group")
                    for s in plan["steps"]) else {}
                if (self.personal and isinstance(self.model, qwen.Qwen) and self.choose is jev.choose
                        and len(results) == len(plan["steps"]) and all(r.status == "verified" for r in results)):
                    try:
                        corrected = heard if heard and not saved and (provider or value != heard) else None
                        self.personal.observe(plan["steps"], corrected, aliases, ask)
                    except (OSError, ValueError) as exc:
                        report("done", f"Command verified. Learning failed: {exc}")
                        return
            last = next((r for r in reversed(results) if r.status != "verified"), results[-1])
            count = sum(r.status == "verified" for r in results)
            prefix = f"{provider} · " if provider else ""
            report("done" if last.status == "verified" else last.status,
                   f"{prefix}{count} verified · {last.message}")


class Application:
    def __init__(self, directory):
        from .automation import Automation
        self.queue = Queue()
        self.history = deque(maxlen=10)
        self.calibration = None
        self.pending = self.last = self.voice_target = None
        self.listening = self.closing = False
        self.ui = Overlay(lambda text, target: self.submit(text, "text", target),
                          self.stop, apps.foreground, apps.restore)
        self.ui.on_close = self.close
        from . import preferences
        self.ui.on_settings = lambda: preferences.show(self)
        self.ui.on_history = lambda: history.show(self)
        from .calibration import show
        self.ui.on_calibrate = lambda: show(self)
        self.auto = Automation(self, directory)
        self.engine = Engine(self.ui, self.auto.routines.lookup)
        self.prefs = directory / "preferences.json"
        self.correction_file = directory / "voice-corrections.json"
        self.engine.corrections = corrections.load(self.correction_file)
        from .personal import Personal
        self.engine.personal = Personal(directory, self.auto, self.engine)
        preferences.configure(self, *preferences.load(self.prefs, with_vocabulary=True))
        self.mic_file = directory / "microphone.txt"
        self.mic = self.mic_file.read_text(encoding="utf-8").strip() if self.mic_file.exists() else DEFAULT
        try:
            inputs = list(microphones())
        except Exception:
            inputs = []
        self.ui.inputs(self.mic, inputs, self.select_mic)
        self.capture = Capture(lambda data: self.ui.post(self.audio, data, self.capture.timing.copy()),
                               lambda: self.ui.post(self.ui.show), self.stop,
                               lambda flag: self.ui.post(self.listen, flag),
                               on_error=lambda msg: self.ui.post(self.capture_error, msg),
                               stream=lambda callback: _stream(callback, self.mic),
                               on_level=lambda peak: self.ui.post(self.ui.level, peak))
        self.worker = Thread(target=self.work, daemon=True, name="desktop-worker")

    def select_mic(self, name):
        self.mic = name
        self.mic_file.parent.mkdir(parents=True, exist_ok=True)
        self.mic_file.write_text(name, encoding="utf-8")
        self.ui.info.set("Hold F8 and wait for the input meter before speaking.")

    def prepare_speech(self):
        recognizer = self.engine.recognize
        if not isinstance(recognizer, speech.Recognizer):
            return
        def ready(message):
            if not self.closing and self.engine.recognize is recognizer:
                self.ui.voice_status.set(message)
        def prepare():
            try:
                recognizer.prepare()
                if not self.closing and self.engine.recognize is recognizer:
                    self.engine.model.preload()
                message = f"{self.engine.speech_name} · {recognizer.device.upper()} ready"
            except Exception:
                message = "Speech unavailable · Check settings"
            self.ui.post(ready, message)
        ready("Loading speech…")
        Thread(target=prepare, name="speech-warmup", daemon=True).start()

    def listen(self, active):
        if active:
            if self.pending or self.auto.busy() or self.ui.configuring:
                self.capture.cancel()
                return
            if self.ui.root.state() != "withdrawn":
                if self.ui.root.focus_displayof() is not None:
                    self.ui.hide()
                else:
                    self.ui.root.withdraw()
            self.voice_target = apps.foreground()
            self.listening = True
            self.ui.display(None, "listening", "Release F8 to run the command.")
        elif self.listening:
            self.listening = False

    def capture_error(self, message):
        entry = history.Record("voice")
        entry.finish("error", message)
        self.history.appendleft(entry)
        self.ui.display(None, "error", message)

    def audio(self, data, timing=None):
        if self.voice_target is not False:
            self.submit(data, "voice", self.voice_target, timing)
        self.voice_target = False

    def submit(self, value, source, active=None, timing=None):
        if source == "text" and value.casefold() in ("stop", "cancel"):
            self.stop()
            return False
        if self.closing or self.pending or self.listening or self.auto.busy() or self.ui.configuring:
            self.ui.info.set("Busy. Finish or stop the current task first.")
            return False
        ctx = Context(uuid4().hex, source, active,
                      self.last if source in ("text", "voice") else None)
        if source in ("text", "voice"):
            record = ctx.record = history.Record(source, value if source == "text" else "")
            if timing:
                record.started = timing.pop("released", record.started)
                record.times.update(timing)
            if source == "voice":
                record.times["Audio length"] = round(len(value)/32)
        self.pending = ctx
        self.ui.current = ctx.request_id
        # Tk completes hide/restore before the worker checks focus.
        if source == "voice":
            self.queue.put((ctx, value))
        else:
            self.ui.root.after_idle(self.queue.put, (ctx, value))
        return True

    def stop(self):
        if self.pending:
            self.pending.stop.set()
        self.capture.cancel()
        self.ui.post(self.interrupt)

    def interrupt(self):
        if self.calibration:
            self.calibration.cancel()
            return
        self.voice_target = False
        self.listening = False
        self.ui.interrupt()
        self.auto.discard()

    def finish(self, ctx):
        if self.pending is ctx:
            if ctx.record:
                if ctx.stop.is_set():
                    ctx.record.finish("stopped", "Cancelled remaining steps.")
                self.history.appendleft(ctx.record)
            if ctx.source in ("text", "voice", "routine") and not ctx.stop.is_set():
                self.last = ctx.last
            self.pending = None
            if getattr(self.auto, "after_command", None):
                queued, self.auto.after_command = self.auto.after_command, []
                if not ctx.stop.is_set() and not self.closing:
                    for args in queued:
                        self.auto.trigger(*args)

    def work(self):
        import pythoncom
        pythoncom.CoInitializeEx(0)
        try:
            while (job := self.queue.get()) is not None:
                ctx, value = job
                try:
                    if not apps.is_unlocked():
                        raise RuntimeError("Desktop unavailable. Request skipped.")
                    else:
                        self.engine.process(ctx, value)
                except Exception as exc:
                    message = str(exc) or type(exc).__name__
                    if ctx.record:
                        ctx.record.finish("error", message)
                    self.ui.emit(ctx.request_id, "error", message)
                finally:
                    self.ui.post(self.finish, ctx)
                    # Avoid retaining the most recent audio while waiting for work.
                    del job, value, ctx
        finally:
            pythoncom.CoUninitialize()

    def close(self):
        self.closing = True
        if self.calibration:
            self.calibration.close()
        self.capture.close()
        self.auto.close()
        self.queue.put(None)
        self.worker.join(timeout=1)
        self.engine.model.close()

    def start(self):
        import pythoncom  # Initialize COM on the main thread before loading adapters.
        self.worker.start()
        try:
            self.capture.start()
        except Exception as exc:
            self.ui.info.set(f"Shortcuts unavailable. Use typed commands. {exc}")
            self.ui.show()
        self.auto.start()
        self.ui.root.after(400, self.prepare_speech)
        self.ui.mainloop()


def main():
    import win32api
    import win32event
    import winerror
    from tkinter import messagebox
    mutex = win32event.CreateMutex(None, False, r"Local\DesktopAssistant.Session")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        messagebox.showinfo("Desktop Assistant", "Already running. Press Ctrl + Space to show it.")
        return
    directory = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DesktopAssistant"
    try:
        Application(directory).start()
    except Exception as exc:
        messagebox.showerror("Desktop Assistant", f"Could not start: {exc}")
        raise
    finally:
        mutex.Close()
