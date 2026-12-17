"""Run manually in an interactive session. Only the test process's own Edit is targeted."""
import sys
sys.coinit_flags = 0
import os
import time
import tempfile
from pathlib import Path
import pythoncom
import win32gui as gui
import win32con as c
from assistant.app import Application
from assistant.actions import apps


def main():
    with tempfile.TemporaryDirectory() as directory:
        app = Application(Path(directory))
        ui = app.ui
        ui.show()
        ui.root.update()
        ui.root.focus_force()
        ui.root.update()
        box = gui.CreateWindowEx(0, "Edit", "Assistant disposable input test", c.WS_VISIBLE | c.WS_OVERLAPPEDWINDOW |
                                 c.ES_MULTILINE, 50, 50, 400, 200, 0, 0, 0, None)
        try:
            gui.ShowWindow(box, c.SW_SHOW)
            ui.root.update()
            try:
                gui.SetForegroundWindow(box)
            except gui.error:
                pass
            for _ in range(1800):
                ui.root.update()
                if gui.GetForegroundWindow() == box:
                    break
                time.sleep(.02)
            gui.SetWindowText(box, "")
            gui.SetActiveWindow(box)
            gui.SetFocus(box)
            target = apps.foreground()
            assert target and target.hwnd == box and target.pid == os.getpid()
            app.worker.start()
            ui.show()
            ui.root.update()
            assert ui.active == target, (ui.active, target)
            ui.entry.insert(0, 'type "bread and butter"')
            ui.send()
            until = time.monotonic() + 12
            while app.pending and time.monotonic() < until:
                ui.root.update()
                if ui.prompt:
                    assert ui.before == target, (ui.before, target)
                    assert ui.prompt.summary.startswith("type_text")
                    ui.resolve(ui.prompt, True)
                time.sleep(.01)
            assert gui.GetWindowText(box) == "bread and butter", (ui.info.get(), gui.GetWindowText(box))
            print("Native Edit exact text:", ui.info.get())
        finally:
            gui.DestroyWindow(box)
            if app.worker.is_alive():
                ui.close()
            else:
                ui.root.destroy()


if __name__ == "__main__":
    main()
