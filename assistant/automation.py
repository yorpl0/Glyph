"""Reviewed routine and trigger editor. Everything runs through Application.submit."""
import json
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from . import hybrid, qwen, runner, schedules
from .actions import apps
from .contracts import Context
from .events import Events
from .overlay import BG, FG, MINT, MUTED, PANEL, button
from .recorder import Recorder
from .routines import Routines


class Automation:
    def __init__(self, app, directory):
        self.app, self.ui = app, app.ui
        self.editor = None
        self.teaching = False
        self.timer = None
        self.after_command = []
        self.recorder = Recorder()
        self.routines = Routines(directory, lambda plan: runner.validate(plan, app.engine.actions))
        self.jobs = schedules.Schedules(directory, self.trigger)
        self.events = Events(directory, self.enqueue,
                             on_error=lambda msg: self.ui.emit(None, "error", msg))
        self.ui.on_manage = self.manage
        self.ui.on_show = self.review_recording

    def start(self):
        self.events.start()
        self.tick()

    def close(self):
        if self.timer:
            self.ui.root.after_cancel(self.timer)
        self.events.close()
        self.jobs.close()
        self.discard()

    def busy(self):
        return self.teaching or self.editor is not None

    def discard(self):
        if self.teaching:
            self.recorder.discard()
            self.teaching = False

    def enqueue(self, name, source, key):
        # Never touch Tk from an observer thread.
        self.ui.post(self.trigger, name, source, key)

    def trigger(self, name, source, key):
        if source == "event":
            rule = next((r for r in self.events.list() if r["id"] == key and r["enabled"]), None)
            if not rule:
                return False
            pending = getattr(self.app, "pending", None)
            if rule["kind"] == "app" and pending and pending.source in ("text", "voice"):
                # The matching window may appear before its launch command finishes.
                self.after_command.append((name, source, key))
                return True
        if apps.is_unlocked() and self.app.submit(name, source):
            return True
        self.ui.info.set(f"Skipped {name}: desktop busy or locked.")
        return False

    def tick(self):
        try:
            for job in self.jobs.tick():
                if job["status"] != "submitted":
                    self.ui.info.set(f"{job['name']}: {job['status']}")
            if self.teaching and not self.recorder.recording:
                self.ui.show()
        finally:
            if not self.app.closing:
                self.timer = self.ui.root.after(1000, self.tick)

    def review_recording(self):
        if self.teaching:
            plan = self.recorder.stop()
            self.teaching = False
            self.manage()
            self.fill(plan)
            self.hint.set(self.recorder.notice + " · Review before saving.")

    def record(self):
        target = self.ui.active
        if not target or not apps.registered(target.app):
            raise ValueError("Focus a registered application and press Ctrl + Space first.")
        if not self.confirm("Record supported controls in " + target.app +
                            "? Press Ctrl + Space to finish. No text is recorded."):
            return
        self.dismiss()
        self.ui.hide()
        try:
            self.recorder.start(target)
            self.teaching = True
        except Exception as exc:
            self.ui.display(None, "error", str(exc))

    def confirm(self, message):
        return messagebox.askyesno("Review changes", message, default="no", parent=self.editor)

    def dismiss(self):
        self.editor.destroy()
        self.editor = None

    def manage(self):
        if self.editor:
            self.editor.lift()
            return
        if self.app.pending or self.app.listening:
            self.ui.info.set("Finish the current command first.")
            return
        self.editor = d = tk.Toplevel(self.ui.root)
        d.title("Routines")
        d.configure(bg=BG, padx=16, pady=14)
        d.protocol("WM_DELETE_WINDOW", self.dismiss)
        d.transient(self.ui.root)
        d.grab_set()
        self.hint = tk.StringVar(value="Enter a name and command, then preview the steps.")
        self.name, self.phrase, self.when = (tk.StringVar() for _ in range(3))
        self.kind = tk.StringVar(value="Timer")
        self.entries = []

        def row():
            f = tk.Frame(d, bg=BG)
            f.pack(fill="x", pady=4)
            return f

        def label(f, title):
            tk.Label(f, text=title, fg=MINT, bg=BG, font=("Segoe UI", 10, "bold")).pack(side="left")

        def action(f, title, fn, primary=False):
            button(f, title, lambda: self.guarded(fn), primary).pack(side="left", padx=3)

        f = row()
        label(f, "Routine")
        self.names = ttk.Combobox(f, textvariable=self.name, width=26)
        self.names.pack(side="left", padx=10)
        self.names.bind("<<ComboboxSelected>>", lambda _: self.guarded(self.load))
        action(f, "Run saved", self.run)
        action(f, "Delete", self.delete)
        action(f, "Record", self.record)
        f = row()
        label(f, "Command")
        tk.Entry(f, textvariable=self.phrase, font=("Segoe UI", 11)).pack(
            side="left", expand=True, fill="x", padx=8)
        action(f, "Preview", self.preview, True)
        self.body = tk.Text(d, height=12, width=70, bg=PANEL, fg=FG, relief="flat",
                            insertbackground=MINT, padx=10, pady=8, font=("Consolas", 10))
        self.body.pack(fill="both", expand=True, pady=6)
        f = row()
        action(f, "Save steps", self.save, True)
        action(f, "Condition example", lambda: self.fill({"steps": [
            {"action": "if", "condition": {"kind": "app_running", "app": "notepad"},
             "then": [{"action": "focus", "app": "notepad"}],
             "else": [{"action": "open_app", "app": "notepad"}]}]}))
        action(f, "Parallel example", lambda: self.fill({"steps": [
            {"action": "launch_group", "apps": ["notepad", "calculator"]}]}))
        f = row()
        label(f, "Triggers")
        ttk.Combobox(f, textvariable=self.kind, state="readonly", width=12,
                     values=["Timer", "Process", "Download", "Daily", "Headphones", "App"]).pack(side="left", padx=10)
        tk.Entry(f, textvariable=self.when, font=("Segoe UI", 11)).pack(
            side="left", fill="x", expand=True)
        action(f, "Add", self.add)
        tk.Label(d, text="5m or date/time · process.exe · folder · daily HH:MM · headphones (blank) · app ID or * for games",
                 bg=BG, fg=MUTED).pack(anchor="w")
        self.rules = tk.Listbox(d, height=4, bg=PANEL, fg=FG, exportselection=False)
        self.rules.pack(fill="x", pady=6)
        f = row()
        action(f, "Enable / disable event", self.toggle)
        action(f, "Remove trigger", self.remove)
        action(f, "Refresh", self.refresh)
        action(f, "Back", self.dismiss)
        tk.Label(d, textvariable=self.hint, bg=BG, fg=MUTED, wraplength=565).pack(anchor="w")
        self.guarded(self.refresh)

    def guarded(self, fn):
        try:
            fn()
        except Exception as exc:
            if self.editor:
                self.hint.set(str(exc))
            else:
                self.ui.display(None, "error", str(exc))

    def key(self):
        return " ".join(self.name.get().casefold().split()).rstrip(".!?")

    def refresh(self):
        self.names["values"] = self.routines.names()
        self.entries = self.jobs.list() + self.events.list()
        self.rules.delete(0, "end")
        for item in self.entries:
            if "due" in item:
                time = datetime.fromisoformat(item["due"]).astimezone()
                info = f"{time:%Y-%m-%d %H:%M:%S} · {item['status']}"
            else:
                info = f"{item['kind']} · {item['value']} · " + (
                    "enabled" if item["enabled"] else "disabled")
            self.rules.insert("end", f"  {item['name']}   /   {info}")

    def fill(self, plan):
        self.body.delete("1.0", "end")
        self.body.insert("1.0", json.dumps(plan, ensure_ascii=False, indent=2))

    def load(self):
        self.fill(self.routines.lookup(self.key()))
        self.hint.set("Editing saved steps. Run saved ignores unsaved changes.")

    def preview(self):
        decision, review = hybrid.plan(self.phrase.get(), Context("preview", "text"),
                                       apps.aliases(), lambda _: None, qwen.Qwen("Lightweight"),
                                       lambda *_: None)
        if review:
            decision.plan = None
            decision.message = "Use the exact app name when saving routines."
        if not decision.plan:
            raise ValueError(decision.message)
        self.fill(decision.plan)
        self.hint.set("Review these steps. Add app IDs for any input steps.")

    def save(self):
        name = self.key()
        plan = json.loads(self.body.get("1.0", "end"))
        exists = name in self.routines.names()
        if exists and not self.confirm(f"Replace {name}, including for its existing triggers?"):
            return
        self.routines.save(name, plan, overwrite=exists)
        self.refresh()
        self.hint.set(f"Saved {name}. Say its name or type it into the command bar.")

    def saved(self):
        name = self.key()
        if not self.routines.lookup(name):
            raise ValueError("Choose a saved routine first.")
        return name

    def delete(self):
        name = self.saved()
        if self.confirm(f"Delete {name} and all its triggers?"):
            for item in self.jobs.list() + self.events.list():
                if item["name"] == name:
                    (self.jobs if "due" in item else self.events).remove(item["id"])
            self.routines.delete(name)
            self.refresh()
            self.name.set("")
            self.body.delete("1.0", "end")

    def run(self):
        name = self.saved()
        self.dismiss()
        self.ui.hide()
        self.app.submit(name, "routine", self.ui.active)

    def add(self):
        name, value = self.saved(), self.when.get().strip()
        if self.kind.get() == "Timer":
            when = schedules.resolve(value)
            if self.confirm(f"Run {name} at {when.astimezone():%Y-%m-%d %H:%M:%S}?"):
                self.jobs.add(name, when)
        elif self.confirm(f"Run {name} for {self.kind.get()} · {value}?"):
            self.events.add(name, self.kind.get().lower(), value)
        self.refresh()
        self.hint.set("Close the routine editor for triggers to run.")

    def selected(self):
        selected = self.rules.curselection()
        if not selected:
            raise ValueError("Select a trigger first.")
        return self.entries[selected[0]]

    def toggle(self):
        item = self.selected()
        if "due" in item:
            raise ValueError("Remove a one-shot timer to cancel it.")
        self.events.set_enabled(item["id"], not item["enabled"])
        self.refresh()

    def remove(self):
        item = self.selected()
        (self.jobs if "due" in item else self.events).remove(item["id"])
        self.refresh()
