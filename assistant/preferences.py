"""Local settings. Only manually supplied nicknames are saved."""
import json
import os
import re
import tkinter as tk
from tkinter import ttk

from . import qwen, speech
from .actions import apps
from .overlay import BG, MINT, FG, MUTED, button

SPEECH = {"Whisper":os.getenv("ASSISTANT_MODEL","small"), "Parakeet":"parakeet", "Moonshine":"moonshine"}
if (speech.ENGLISH/"model.bin").is_file():
    SPEECH["Whisper English"] = "english"
if (speech.TURBO/"model.bin").is_file():
    SPEECH["Whisper Turbo"] = "turbo"


def load(path, *, with_vocabulary=False):
    defaults = ("Whisper", "Balanced", {})
    try:
        obj = json.loads(path.read_text(encoding="utf8"))
        engine, mode, aliases = obj["speech"], obj["mode"], obj["aliases"]
        if (engine in SPEECH and mode in qwen.MODES and isinstance(aliases,dict)
                and all(isinstance(v,str) for v in aliases.values())):
            defaults = engine, mode, aliases
            words = obj.get("vocabulary","")
            if with_vocabulary and isinstance(words,str):
                return *defaults, words[:240]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return (*defaults,"") if with_vocabulary else defaults


def configure(app, engine, mode, aliases, vocabulary=""):
    e = app.engine
    if e.model.mode != mode:
        e.model.close()
    e.model.mode = mode
    e.speech_name = engine
    app.vocabulary = vocabulary
    e.recognize = speech.Recognizer(SPEECH[engine], gaming=mode=="Gaming",
                                    vocabulary=vocabulary)
    e.nicknames = aliases
    app.ui.speech_label.configure(text=engine+" heard")
    app.ui.speech_name = engine
    app.ui.settings_button.configure(text=mode)
    if getattr(app,"worker",None) and app.worker.is_alive():
        app.prepare_speech()


def save_settings(app, engine, mode, aliases, vocabulary):
    prefs = dict(speech=engine, mode=mode, aliases=aliases, vocabulary=vocabulary)
    path = app.prefs
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(prefs, indent=2), encoding="utf8")
    tmp.replace(path)
    configure(app, engine, mode, aliases, vocabulary)
    app.ui.info.set(f"{engine} · {mode} · {len(aliases)} saved nicknames")


def show(app):
    ui, engine = app.ui, app.engine
    if ui.configuring or app.pending or app.listening or app.auto.busy():
        ui.info.set("Finish the current command first.")
        return
    d = tk.Toplevel(ui.root)
    d.title("Local assistant settings")
    d.configure(bg=BG, padx=20, pady=18)
    d.transient(ui.root)
    d.resizable(False,False)
    d.grab_set()
    ui.configuring = True
    aliases = dict(engine.nicknames)
    def label(text, color=FG):
        tk.Label(d,text=text,fg=color,bg=BG,wraplength=435,justify="left").pack(anchor="w",pady=(8,4))
    def choice(title, options, current):
        label(title,MINT)
        box = ttk.Combobox(d,values=list(options),state="readonly",width=54)
        box.set(current)
        box.pack(fill="x")
        return box
    mode = choice("Local reasoning", qwen.MODES, engine.model.mode)
    label("Balanced unloads Qwen after five idle minutes. Gaming uses CPU. Performance preloads Qwen and keeps it in memory. Lightweight uses rules only.",MUTED)
    recognizer = choice("Offline speech", SPEECH, engine.speech_name)
    label("Whisper vocabulary · optional names, artists and titles",MINT)
    words = ttk.Entry(d)
    words.insert(0, app.vocabulary)
    words.pack(fill="x")
    label("Separate names with commas. Up to 240 characters. Gaming keeps speech on CPU.",MUTED)
    if engine.corrections:
        def forget():
            from tkinter import messagebox
            if messagebox.askyesno("Voice corrections","Delete all saved voice corrections now?",parent=d):
                try:
                    app.correction_file.unlink(missing_ok=True)
                except OSError:
                    status.set("Could not delete corrections.")
                    return
                engine.corrections.clear()
                reset.destroy()
        reset = button(d, f"Forget all {len(engine.corrections)} voice corrections", forget)
        reset.pack(anchor="w",pady=(6,0))
    label("App nicknames", MINT)
    label("Type a phrase you say, then choose its installed target. Clear the target to remove a saved phrase.",MUTED)
    row = tk.Frame(d,bg=BG)
    row.pack(fill="x")
    nickname = ttk.Combobox(row, values=sorted(aliases),width=22)
    nickname.pack(side="left")
    targets = ttk.Combobox(row,state="readonly",width=29)
    targets.pack(side="right")
    def populate():
        targets.configure(values=[""]+sorted(apps._registry()))
    populate()
    nickname.bind("<<ComboboxSelected>>",lambda _:targets.set(aliases.get(nickname.get(),"")))
    status = tk.StringVar(value=f"{len(apps._registry())} catalog entries · {len(aliases)} saved nicknames")
    tk.Label(d,textvariable=status,bg=BG,fg=MINT,wraplength=420).pack(anchor="w",pady=10)
    def refresh():
        count = apps.refresh()
        populate()
        status.set(f"Refreshed {count} catalog entries.")
    def close():
        ui.configuring = False
        d.destroy()
    def save():
        name = " ".join(nickname.get().lower().split())
        target = targets.get()
        if name:
            if not target:
                aliases.pop(name,None)
            elif not re.fullmatch(r"[\w' -]{2,50}",name) or name in apps.aliases():
                status.set("Choose a distinct nickname of 2–50 letters, digits or spaces.")
                return
            else:
                aliases[name] = target
        elif target:
            status.set("Enter a nickname first.")
            return
        vocab = words.get().strip()
        if len(vocab)>240:
            status.set("Shorten the vocabulary to 240 characters.")
            return
        try:
            save_settings(app,recognizer.get(),mode.get(),aliases,vocab)
        except OSError:
            status.set("Could not save settings.")
            return
        close()
    buttons = tk.Frame(d,bg=BG)
    buttons.pack(fill="x")
    button(buttons,"Refresh apps",refresh).pack(side="left")
    button(buttons,"Save",save,True).pack(side="right")
    button(buttons,"Cancel",close).pack(side="right",padx=6)
    d.bind("<Escape>", lambda _:close())
    d.protocol("WM_DELETE_WINDOW",close)
    d.focus_force()
