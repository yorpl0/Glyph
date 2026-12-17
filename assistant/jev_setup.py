"""Connect TypeSafe without putting credentials in project files."""
import os
from threading import Thread
import tkinter as tk
from tkinter import messagebox

from . import jev
from .overlay import BG, PANEL, MINT, FG, MUTED, button


def show(ui):
    if ui.configuring:
        return
    d = tk.Toplevel(ui.root)
    d.title("Connect JEV")
    d.configure(bg=BG, padx=20, pady=18)
    d.transient(ui.root)
    d.resizable(False, False)
    d.grab_set()
    ui.configuring = True
    env = bool(os.getenv("TYPESAFE_API_KEY", "").strip())
    connected = bool(jev.api_key())
    tk.Label(d, text="TypeSafe  /  JEV", fg=MINT, bg=BG,
             font=("Segoe UI", 14, "bold")).pack(anchor="w")
    tk.Label(d, text="GLiNER 2.5 handles unfamiliar app commands locally by default. "
             "Connecting JEV switches these requests to the cloud. Only filtered intent words "
             "and a placeholder for the app go to TypeSafe. Usage may cost money. "
             "Speech recognition stays local.", fg=FG, bg=BG, wraplength=410,
             justify="left").pack(anchor="w", pady=10)
    key = tk.Entry(d, width=43, show="•", font=("Segoe UI", 12), exportselection=False,
                   bg=PANEL, fg=FG, insertbackground=MINT, relief="flat")
    if not env:
        key.pack(fill="x", ipady=6)
        key.focus_set()
    message = tk.StringVar(value="Using TYPESAFE_API_KEY from the environment." if env else
        "Key saved. Leave blank to check again or enter a replacement." if connected else
        "Paste your TypeSafe API key. Verified keys are saved in Windows Credential Manager.")
    tk.Label(d, textvariable=message, wraplength=410, justify="left", bg=BG,
             fg=MUTED).pack(anchor="w", pady=12)
    row = tk.Frame(d, bg=BG)
    row.pack(fill="x")

    def close(*_):
        key.delete(0, "end")
        ui.configuring = False
        d.destroy()

    def finish(value, problem):
        if not d.winfo_exists():
            return
        check.configure(state="normal")
        if problem:
            message.set(problem)
            return
        try:
            if not env:
                jev.store_key(value)
        except Exception:
            message.set("Windows could not save the key. Try TYPESAFE_API_KEY instead.")
            return
        ui.jev_button.configure(text="JEV on")
        ui.info.set("JEV connected. Try “Bring up Spotify.”")
        close()

    def verify():
        value = key.get().strip() or jev.api_key()
        if not value:
            message.set("Enter a TypeSafe API key first.")
            return
        key.delete(0, "end")
        check.configure(state="disabled")
        message.set("Checking access to the TypeSafe model catalog…")
        def test():
            try:
                result = jev.check_key(value)
            except Exception:
                result = "Connection check failed. Please try again."
            ui.post(finish, value, result)
        Thread(target=test, daemon=True).start()

    def forget():
        if not messagebox.askyesno("Disconnect JEV", "Remove the saved key from this PC?",
                                   parent=d, default="no"):
            return
        try:
            jev.store_key("")
        except Exception:
            message.set("Windows could not remove the saved key.")
            return
        ui.jev_button.configure(text="GLiNER 2.5")
        ui.info.set("JEV disconnected. Local commands still work.")
        close()

    check = button(row, "Test" if env else "Test and save", verify, True)
    check.pack(side="right")
    button(row, "Cancel", close).pack(side="left")
    if connected and not env:
        button(row, "Disconnect", forget).pack(side="left", padx=6)
    d.protocol("WM_DELETE_WINDOW", close)
    d.bind("<Escape>", close)
