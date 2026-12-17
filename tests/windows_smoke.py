"""Opt-in smoke check using an isolated data directory and disposable UI."""
import sys
sys.coinit_flags = 0
import tempfile
from pathlib import Path
import time
from unittest.mock import patch
from assistant import app as desktop
from assistant.app import Application
from assistant.actions import apps


def main():
    with tempfile.TemporaryDirectory() as directory:
        a = Application(Path(directory))
        ui = a.ui
        import win32gui as gui
        import win32con as c
        ui.root.update()
        assert ui.root.state() == "withdrawn"
        ui.display(None, "error", "Microphone unavailable")
        assert ui.indicator.caption == "Microphone unavailable"
        ui.display(None, "listening", "Retry")
        ui.root.after(250, ui.root.quit)
        ui.root.mainloop()
        assert ui.indicator.mode == 0 and ui.indicator.fade is None
        assert ui.root.state() == "withdrawn"
        ui.display(None, "stopped", "Stopped")
        assert ui.indicator is None
        before = gui.GetForegroundWindow()
        ui.display(None, "listening", "Test")
        ui.level(4096)
        ui.root.update()
        hwnd = ui.indicator.hwnd
        assert gui.IsWindowVisible(hwnd) and gui.GetForegroundWindow() == before
        style = gui.GetWindowLong(hwnd, c.GWL_EXSTYLE)
        assert style & c.WS_EX_NOACTIVATE and style & c.WS_EX_TRANSPARENT
        assert ui.indicator.level > 0 and ui.indicator.mode == 0
        ui.display(None, "interpreting", "Test")
        assert ui.indicator.mode == 1
        ui.display(None, "running", "Step 1")
        assert ui.indicator.mode == 2
        ui.display(None, "done", "Complete")
        ui.root.after(350, ui.root.quit)
        ui.root.mainloop()
        assert ui.indicator is None and not gui.IsWindow(hwnd)
        assert ui.root.state() == "withdrawn"
        print("PASS: Floating Glyph, focus, input levels, fade and teardown")
        ui.show()
        ui.root.update()
        ui.on_settings()
        ui.root.update()
        dialog = ui.root.grab_current()
        assert ui.configuring and dialog.title() == "Local assistant settings"
        assert ui.settings_button.cget("text") == "Balanced"
        dialog.event_generate("<Escape>")
        ui.root.update()
        assert not ui.configuring
        print("PASS: Local settings and dismissal")
        ui.current = "sample"
        ui.display("sample", "transcript", "Open Spot If I.")
        ui.display("sample", "clarify", "Name one registered app.")
        ui.root.update()
        assert ui.heard.winfo_ismapped()
        ui.edit_transcript()
        assert ui.entry.get() == "Open Spot If I."
        ui.entry.delete(0, "end")
        ui.root.withdraw()
        ui.display("sample", "done", "Test complete")
        assert "Open Spot If I." in ui.indicator.caption
        ui.display("sample", "transcript", "")
        assert not ui.transcript.get()
        ui.show()
        ui.root.update()
        print("PASS: Whisper transcript, correction, completion and silence")
        ui.on_manage()
        panel = a.auto
        panel.name.set("writing mode")
        panel.phrase.set("open Notepad")
        panel.preview()
        panel.save()
        assert panel.routines.names() == ["writing mode"]
        panel.dismiss()
        ui.root.update()
        assert apps.is_unlocked()
        a.worker.start()
        try:
            ui.entry.insert(0, "do not open Notepad")
            ui.send()
            deadline = time.monotonic() + 5
            while a.pending and time.monotonic() < deadline:
                ui.root.update()
                time.sleep(.01)
            assert not a.pending and "negative" in ui.info.get(), ui.info.get()
            assert a.history[0].text == "do not open Notepad"
            ui.show()
            ui.root.update()
            def history_action(label):
                ui.on_history()
                ui.root.update()
                dialog = ui.root.grab_current()
                assert dialog.title() == "Glyph · History"
                controls = [child for frame in dialog.winfo_children() for child in frame.winfo_children()
                            if child.winfo_class() == "Button"]
                next(b for b in controls if b.cget("text") == label).invoke()
                ui.root.update()
            history_action("Edit")
            assert ui.entry.get() == "do not open Notepad" and not a.pending
            ui.entry.delete(0, "end")
            history_action("Retry")
            deadline = time.monotonic() + 5
            while a.pending and time.monotonic() < deadline:
                ui.root.update()
                time.sleep(.01)
            assert len(a.history) == 2
            ui.show()
            ui.root.update()
            history_action("Clear history")
            assert not a.history and not ui.transcript.get()
            ui.root.grab_current().event_generate("<Escape>")
            ui.root.update()
            from assistant.history import Record
            a.history.appendleft(Record("voice","opens 45"))
            with patch("tkinter.simpledialog.askstring",return_value="Open Spotify"):
                history_action("Teach")
            assert a.engine.corrections["opens 45"] == {"action":"open_app","app":"spotify"}
            assert a.correction_file.exists() and not a.pending
            ui.root.grab_current().event_generate("<Escape>")
            ui.root.update()
            print("PASS: Command history, teaching, editing, safe retry and clearing")
            print("PASS: Windows desktop, Tk editor, routine preview/save, worker and negation")
            for phrase in ("enable learning", "every morning at 9 run writing mode",
                           "whenever my headphones connect open Spotify"):
                assert a.submit(phrase, "text")
                deadline = time.monotonic() + 5
                while a.pending and time.monotonic() < deadline:
                    ui.root.update()
                    if ui.prompt:
                        assert ui.prompt.step == 0 and ui.dialog.title() == "Review saved change"
                        ui.resolve(ui.prompt, True)
                    time.sleep(.01)
                assert not a.pending, phrase
            assert a.engine.personal.data["enabled"]
            assert [r["kind"] for r in a.auto.events.list()] == ["daily", "headphones"]
            watcher = a.auto.events
            daily, headphones = watcher.list()
            watcher.set_enabled(daily["id"], False)
            errors = []
            watcher.on_error = errors.append
            watcher.start()
            deadline = time.monotonic() + 6
            while headphones["id"] not in watcher.baseline and not errors and time.monotonic() < deadline:
                ui.root.update()
                time.sleep(.02)
            watcher.close()
            assert not errors, errors
            assert not a.pending
            print("PASS: Reviewed learning and triggers, active headphone endpoints",
                  len(watcher.baseline[headphones["id"]]))
        finally:
            ui.close()
        start = Application.start
        def brief_run(instance):
            instance.ui.root.after(350, instance.ui.close)
            start(instance)
            assert not instance.worker.is_alive()
        import win32event
        mutex = win32event.CreateMutex
        with patch.dict("os.environ", LOCALAPPDATA=directory), \
                patch.object(win32event, "CreateMutex", lambda attrs, owner, name: mutex(attrs, owner, None)), \
                patch.object(desktop.Capture, "start", return_value=None), \
                patch.object(Application, "start", brief_run), \
                patch("tkinter.messagebox.showerror"):
            desktop.main()
        print("PASS: main startup, timer, event loop, shutdown")


if __name__ == "__main__":
    main()
