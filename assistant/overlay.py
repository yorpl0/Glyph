"""Tk owns all widgets. Only queue operations and waiting for a decision cross threads."""
import tkinter as tk
from queue import Empty, Queue
from threading import Event
from dataclasses import dataclass, field

from tkinter import ttk

BG = "#080808"
PANEL = "#171717"
FG = "#ededed"
MUTED = "#a0a0a0"
MINT = FG
RULE = "#292929"
MONO = "Consolas"


def theme(root):
    # Keep the native frame and controls while matching the monochrome stage.
    def titlebar(event):
        if not isinstance(event.widget, (tk.Tk, tk.Toplevel)):
            return
        import ctypes
        try:
            hwnd = ctypes.c_void_p(int(event.widget.wm_frame(), 0))
            for attr, value in ((20, 1), (35, 0x080808)):
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(ctypes.c_int(value)), 4)
        except (AttributeError, OSError, ValueError):
            pass

    root.bind_all("<Map>", titlebar, add=True)
    style = ttk.Style(root)
    style.theme_use("clam")
    for kind in ("TCombobox", "TEntry"):
        style.configure(kind, foreground=FG, background=PANEL, fieldbackground=PANEL,
                        arrowcolor=MUTED, bordercolor=RULE, lightcolor=PANEL, darkcolor=PANEL,
                        insertcolor=FG, padding=4)
        style.map(kind, fieldbackground=[("readonly", PANEL)], foreground=[("readonly", FG)],
                  selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", FG)],
                  background=[("active", RULE)])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", RULE)
    root.option_add("*TCombobox*Listbox.selectForeground", FG)


@dataclass
class Prompt:
    request: str
    step: int
    summary: str
    done: Event = field(default_factory=Event)
    accepted: bool = False

    def finish(self, current, allow):
        if not self.done.is_set():
            self.accepted = allow and self.request == current
            self.done.set()


def button(parent, text, action, primary=False):
    return tk.Button(parent, text=text, command=action, bg=MINT if primary else PANEL,
                     fg=BG if primary else FG, activebackground="#cccccc" if primary else RULE,
                     activeforeground=BG if primary else FG, relief="flat", bd=0,
                     font=("Segoe UI", 10, "bold"), padx=14, pady=6, cursor="hand2")


class Overlay:
    def __init__(self, on_text, on_cancel, foreground, restore=lambda target: True):
        self.submit, self.cancel = on_text, on_cancel
        self.foreground, self.restore = foreground, restore
        self.inbox = Queue()
        self.current = self.prompt = self.active = None
        self.indicator = None
        self.on_show = self.on_close = self.on_manage = lambda: None
        self.on_settings = lambda: None
        self.on_history = self.on_calibrate = lambda: None
        self.configuring = False
        self.root = r = tk.Tk()
        r.withdraw()
        r.configure(bg=BG, padx=20, pady=17)
        r.title("Desktop Assistant")
        r.resizable(False, False)
        r.protocol("WM_DELETE_WINDOW", self.close)
        theme(r)
        self.state = tk.StringVar(value="Ready")
        self.voice_status = tk.StringVar()
        header = tk.Frame(r, bg=BG)
        header.pack(fill="x", pady=(0, 12))
        tk.Label(header, text="G L Y P H", bg=BG, fg=FG,
                 font=(MONO, 11)).pack(side="left")
        button(header, "Routines", lambda: self.on_manage()).pack(side="right")
        self.settings_button = button(header, "Balanced", lambda: self.on_settings())
        self.settings_button.pack(side="right", padx=6)
        tk.Label(header, textvariable=self.voice_status, bg=BG, fg=MUTED,
                 font=(MONO, 9)).pack(side="right", padx=10)
        tk.Frame(r, bg=RULE, height=1).pack(fill="x")
        self.info = tk.StringVar(value="Hold F8 to speak or type a command below.")
        tk.Label(r, textvariable=self.info, justify="left", anchor="w", wraplength=510,
                 font=(MONO, 10), fg=MUTED, bg=BG).pack(fill="x", pady=12)
        row = self.row = tk.Frame(r, bg=PANEL, highlightthickness=1, highlightbackground=RULE)
        row.pack(fill="x", pady=(0, 9))
        tk.Label(row, text="›", font=(MONO, 18), fg=MUTED, bg=PANEL).pack(side="left", padx=(12, 0))
        self.entry = tk.Entry(row, font=(MONO, 13), width=35, relief="flat",
                              bg=PANEL, fg=FG, insertbackground=FG)
        self.entry.pack(side="left", padx=10, pady=10, fill="x", expand=True)
        button(row, "Run  ↵", self.send, True).pack(side="right", padx=5)
        self.mic_row = tk.Frame(r, bg=BG)
        self.mic_row.pack(fill="x", pady=(0, 6))
        self.transcript_request = None
        self.transcript = tk.StringVar()
        self.heard = tk.Frame(r, bg=PANEL, padx=10, pady=7)
        button(self.heard, "Edit", self.edit_transcript).pack(side="right", padx=(8, 0))
        self.speech_name = "Whisper"
        self.speech_label = tk.Label(self.heard, text="Whisper heard", fg=MINT, bg=PANEL,
                                     font=("Segoe UI", 9, "bold"))
        self.speech_label.pack(anchor="w")
        tk.Label(self.heard, textvariable=self.transcript, fg=FG, bg=PANEL,
                 font=("Segoe UI", 11), wraplength=425, justify="left").pack(anchor="w")
        bottom = tk.Frame(r, bg=BG)
        bottom.pack(fill="x")
        tk.Label(bottom, text="Ctrl + Space  Show     F8  Hold to speak     Esc  Hide",
                 bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        button(bottom, "Stop", self.cancel).pack(side="right")
        button(bottom, "Calibrate", lambda: self.on_calibrate()).pack(side="right", padx=6)
        button(bottom, "History", lambda: self.on_history()).pack(side="right")
        r.bind("<Return>", self.send)
        r.bind("<Escape>", lambda _: self.hide())
        self.poll = r.after(25, self.drain)

    def inputs(self, selected, names, change):
        from .capture import DEFAULT
        tk.Label(self.mic_row, text="Microphone", bg=BG, fg=MUTED).pack(side="left")
        picker = ttk.Combobox(self.mic_row, state="readonly",
                              values=list(dict.fromkeys([DEFAULT, *names, selected])))
        picker.set(selected)
        picker.pack(side="left", expand=True, fill="x", padx=8)
        picker.bind("<<ComboboxSelected>>", lambda _: change(picker.get()))

    def speech_stats(self, request, device, elapsed):
        if request == self.current:
            self.voice_status.set(f"{self.speech_name} · {device.upper()} · {elapsed} ms transcription")

    def level(self, peak):
        if self.indicator and self.state.get() == "Listening":
            self.indicator.level = min(1, max(0, peak.bit_length() - 6) / 9)
            self.indicator.caption = "Low input" if peak < 100 else ""

    def post(self, fn, *args):
        self.inbox.put((fn, args))

    def drain(self):
        for _ in range(60):
            try:
                fn, args = self.inbox.get_nowait()
            except Empty:
                break
            try:
                fn(*args)
            except Exception as exc:
                self.info.set(f"Interface error: {exc}")
        self.poll = self.root.after(8 if self.indicator else 25, self.drain)

    def show(self):
        if self.configuring:
            return
        if self.prompt:
            self.dialog.lift()
            return
        self.on_show()
        target = self.foreground()
        if not target or target.hwnd != int(self.root.wm_frame() or "0", 0):
            self.active = target
        self.root.deiconify()
        self.root.lift()
        self.entry.focus_force()

    def hide(self):
        self.root.withdraw()
        if self.active:
            self.restore(self.active)

    def edit_transcript(self):
        if self.entry.get().strip():
            self.info.set("Clear the command box first to edit the transcript.")
            return
        self.entry.delete(0, "end")
        self.entry.insert(0, self.transcript.get())
        self.entry.focus_set()
        self.entry.icursor("end")
        self.entry.xview_moveto(1)

    def send(self, event=None):
        text = self.entry.get().strip()
        if text and not self.prompt and self.submit(text, self.active):
            self.entry.delete(0, "end")
            self.hide()

    def emit(self, request, state, message):
        self.post(self.display, request, state, message)

    def display(self, request, state, message):
        if request is not None and request != self.current:
            return
        if state in ("listening", "transcript"):
            self.transcript_request = None
            self.transcript.set("")
            self.heard.pack_forget()
        if state == "transcript":
            if message:
                self.transcript_request = request
                self.transcript.set(message)
                self.heard.pack(before=self.row, fill="x", pady=(3, 7))
                self.progress("interpreting")
            return
        self.state.set(state.capitalize())
        self.info.set(message[:500])
        if state in ("listening", "interpreting", "running"):
            self.progress(state)
        elif self.indicator or self.root.state() == "withdrawn":
            # Command results never raise the control panel over the target app.
            self.progress(state, message)

    def progress(self, state, message=""):
        from .floating import FloatingGlyph
        if state in ("cancelled", "stopped"):
            self.clear_progress()
            return
        heard = self.transcript.get() if self.transcript_request == self.current else ""
        if not self.indicator:
            self.indicator = FloatingGlyph(self)
        if state == "listening":
            self.indicator.update(state, "Connecting…")
        elif state in ("interpreting", "running"):
            self.indicator.update(state, heard)
        elif state == "done":
            self.indicator.update(state, heard, .55 if heard else 0)
        else:
            self.indicator.update(state, message, 2.4)

    def clear_progress(self):
        if self.indicator:
            self.indicator.close()
            self.indicator = None

    def approve(self, request, step, summary):
        prompt = Prompt(request, step, summary)
        self.post(self.ask, prompt)
        if not prompt.done.wait(60):
            prompt.finish(None, False)
            self.post(self.resolve, prompt, False)
        return prompt.accepted

    def ask(self, p):
        if p.done.is_set() or self.current != p.request or self.prompt:
            p.finish(None, False)
            return
        self.clear_progress()
        self.before = self.foreground()
        self.point = None
        if p.summary.startswith("click ") and "selector=" not in p.summary:
            import win32api
            self.point = win32api.GetCursorPos()
            p.summary += f" at screen position {self.point}"
        self.prompt = p
        self.dialog = d = tk.Toplevel(self.root)
        d.title(f"Review step {p.step}" if p.step else "Review saved change")
        d.configure(bg=BG, padx=20, pady=18)
        d.attributes("-topmost", True)
        tk.Label(d, text="Allow this action?" if p.step else "Save this change?", bg=BG, fg=MINT,
                 font=("Segoe UI", 14, "bold")).pack(anchor="w")
        body = tk.Text(d, height=6, width=56, wrap="word", bg=PANEL, fg=FG,
                       font=("Segoe UI", 11), relief="flat", padx=10, pady=8)
        body.insert("1.0", p.summary)
        body.configure(state="disabled")
        body.pack(pady=12)
        deny = lambda *_: self.resolve(p, False)
        d.protocol("WM_DELETE_WINDOW", deny)
        d.bind("<Escape>", deny)
        button(d, "Deny", deny).pack(side="left")
        button(d, "Allow once" if p.step else "Confirm", lambda: self.resolve(p, True), True).pack(side="right")
        d.focus_force()

    def resolve(self, p, allow):
        if p is not self.prompt:
            return
        self.dialog.destroy()
        self.prompt = None
        try:
            if allow and p.step and self.before and not p.summary.startswith(self.speech_name+" heard:") and not self.restore(self.before):
                allow = False
            if allow and self.point and self.current == p.request and not p.done.is_set():
                import win32api
                win32api.SetCursorPos(self.point)
        except Exception:
            allow = False
        finally:
            p.finish(self.current, allow)

    def interrupt(self):
        self.current = None
        if self.prompt:
            self.resolve(self.prompt, False)
        self.display(None, "stopped", "Cancelled remaining steps.")

    def close(self):
        self.cancel()
        self.clear_progress()
        self.root.after_cancel(self.poll)
        if self.prompt:
            self.resolve(self.prompt, False)
        self.on_close()
        self.root.destroy()

    def mainloop(self):
        self.root.mainloop()
