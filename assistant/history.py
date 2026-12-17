"""Session-only command diagnostics. Never store PCM in a history entry."""
from dataclasses import dataclass, field
from time import monotonic, strftime
import tkinter as tk

from . import corrections
from .overlay import BG, PANEL, FG, MUTED, MONO, button


def describe(step):
    action = step["action"].replace("_", " ")
    if action == "minimize for game":
        return "Minimize registered non-game windows while a game is visible"
    if action == "discord mic":
        return "unmute Discord microphone" if step["enabled"] else "mute Discord microphone"
    if action == "liked songs":
        return "shuffle Liked Songs" if step["shuffle"] else "play Liked Songs"
    if action == "latest download":
        return "open latest download" if step["open"] else "show latest download in Explorer"
    if action == "tile windows":
        return "side by side · " + " and ".join(step["apps"])
    if action == "move monitor":
        return f"move {step['apps'][0]} to monitor {step['monitor']}"
    if action == "launch group":
        return "open " + ", ".join(step["apps"])
    return action + " " + ", ".join(str(v) for k, v in step.items() if k != "action")


@dataclass
class Record:
    source: str
    text: str = ""
    started: float = field(default_factory=monotonic)
    clock: str = field(default_factory=lambda: strftime("%H:%M:%S"))
    times: dict = field(default_factory=dict)
    engine: str = ""
    corrected: str = ""
    plan: list = field(default_factory=list)
    results: list = field(default_factory=list)
    state: str = "pending"
    message: str = ""
    reviewing: float = 0

    def mark(self, name, start):
        self.times[name] = round((monotonic()-start)*1000)

    def finish(self, state, message):
        self.state, self.message = state, message
        self.mark("Total", self.started)

    def detail(self):
        lines = [f"{self.clock}   {self.source}   {self.engine}", "",
                 "HEARD" if self.source == "voice" else "TYPED",
                 self.text or "(no transcript)"]
        if self.corrected:
            lines += ["", "Corrected to " + self.corrected]
        if self.plan:
            lines += ["", "INTERPRETED"]
            for i, action in enumerate(self.plan):
                lines.append(f"{i+1}. {action}")
        if self.results:
            lines += ["", "RESULTS", *self.results]
        lines += ["", self.state.upper() + "   " + self.message, "", "TIMING"]
        lines += [f"{label:<22} {ms:>6} ms" for label, ms in self.times.items()]
        return "\n".join(lines)


def show(app):
    ui = app.ui
    if ui.configuring or app.pending or app.listening or app.auto.busy():
        ui.info.set("Finish the current task first.")
        return
    ui.configuring = True
    dialog = tk.Toplevel(ui.root, bg=BG, padx=18, pady=16)
    dialog.title("Glyph · History")
    dialog.transient(ui.root)
    dialog.grab_set()
    tk.Label(dialog, text="H I S T O R Y     /     Last 10 commands · this session",
             font=(MONO, 11), bg=BG, fg=FG).pack(anchor="w", pady=(0, 12))
    rows = tk.Listbox(dialog, width=70, height=7, exportselection=False, bg=PANEL,
                      fg=FG, selectbackground=FG, selectforeground=BG, relief="flat", font=(MONO, 10))
    rows.pack(fill="x")
    for item in app.history:
        rows.insert("end", f"{item.clock}  {item.state:<11} {' '.join(item.text.split())[:46]}")
    detail = tk.Text(dialog, height=14, width=70, wrap="word", bg=BG, fg=FG, font=(MONO, 10),
                     relief="flat", padx=5, pady=6)
    scroll = tk.Scrollbar(dialog, command=detail.yview)
    detail.configure(yscrollcommand=scroll.set)
    controls = tk.Frame(dialog, bg=BG)
    controls.pack(side="bottom", fill="x", pady=(10, 0))
    scroll.pack(side="right", fill="y")
    detail.pack(fill="both", expand=True)

    def selected():
        return app.history[rows.curselection()[0]] if rows.curselection() else None

    def render(event=None):
        item = selected()
        detail.configure(state="normal")
        detail.delete("1.0", "end")
        detail.insert("1.0", item.detail() if item else "No commands yet. Hold F8 after closing this panel.")
        detail.configure(state="disabled")
        enabled = bool(item and item.text and not ui.entry.get().strip())
        edit.configure(state="normal" if enabled else "disabled")
        retry.configure(state="normal" if enabled else "disabled")
        can_teach = item and item.source == "voice" and corrections.eligible(item.text)
        teach.configure(state="normal" if can_teach else "disabled")

    def clear():
        from .session import Session
        app.engine.session = Session()
        if getattr(app.engine, "personal", None):
            app.engine.personal.clear_context()
        app.last = None
        app.history.clear()
        rows.delete(0, "end")
        ui.transcript.set("")
        ui.transcript_request = None
        ui.heard.pack_forget()
        ui.info.set("History cleared.")
        render()

    def close(event=None):
        ui.configuring = False
        dialog.destroy()
        ui.entry.focus_set()

    def reuse(run):
        item = selected()
        if not item or not item.text or ui.entry.get().strip():
            return
        close()
        ui.entry.insert(0, item.text)
        ui.entry.icursor("end")
        if run:
            ui.send()

    def remember():
        from tkinter import simpledialog, messagebox
        from .actions import apps
        item = selected()
        if not item:
            return
        entries = app.engine.corrections
        existing = entries.get(corrections.key(item.text))
        initial = corrections.describe(existing) if isinstance(existing,dict) else ""
        value = simpledialog.askstring("Remember voice correction",
            f"Heard “{item.text}”\n\nEnter Open <app> or Play <title>. Next time this exact phrase\n"
            "runs automatically. Saved locally until removed. Leave blank to forget.",
            initialvalue=initial, parent=dialog)
        if value is None:
            return
        try:
            app.engine.corrections = corrections.save(app.correction_file, entries, item.text, value, apps.aliases())
        except (ValueError,OSError) as exc:
            messagebox.showerror("Correction unavailable",str(exc),parent=dialog)
            return
        ui.info.set("Voice correction saved." if value.strip() else "Voice correction removed.")

    teach = button(controls, "Teach", remember)
    teach.pack(side="left")
    button(controls, "Clear history", clear).pack(side="left")
    button(controls, "Back", close).pack(side="right")
    retry = button(controls, "Retry", lambda: reuse(True))
    retry.pack(side="right", padx=6)
    edit = button(controls, "Edit", lambda: reuse(False), True)
    edit.pack(side="right")
    rows.bind("<<ListboxSelect>>", render)
    rows.selection_set(0)
    render()
    dialog.protocol("WM_DELETE_WINDOW", close)
    dialog.bind("<Escape>", close)
    rows.focus_force()
