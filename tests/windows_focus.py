"""Manual cross-process focus test. Press F8 in the disposable source window."""
import sys
import tkinter as tk
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import Popen
from unittest.mock import patch

from assistant.actions import apps
from assistant.app import Application


def main():
    import win32gui as gui
    import win32con as c
    import win32process
    with TemporaryDirectory() as folder:
        a = Application(Path(folder))
        root = a.ui.root
        root.update()
        import psutil
        a.worker.start()
        title = f"Assistant focus target {time.monotonic_ns()}"
        child = Popen([sys.executable, "-m", "tests.windows_focus", title])
        hwnd = None
        pid = None
        try:
            end = time.monotonic() + 6
            while time.monotonic() < end:
                root.update()
                hwnd = gui.FindWindow(None, title)
                if hwnd:
                    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
                    if pid == child.pid or psutil.Process(pid).ppid() == child.pid:
                        break
                time.sleep(.04)
            else:
                raise RuntimeError("Disposable target missing")
            target = apps._identify(hwnd)
            start = apps._identify(gui.FindWindow(None, "Assistant focus test - F8"))
            assert start and target and target.pid == start.pid == pid
            a.capture._begin = lambda: a.ui.post(begin)
            a.capture.start()
            results = []
            def begin():
                if results or a.pending:
                    return
                print("Native F8:", a.capture.native, "External source:", apps.foreground() == start, flush=True)
                assert apps.foreground() == start
                trial()

            def trial():
                if len(results) % 2:
                    gui.ShowWindow(hwnd, c.SW_MINIMIZE)
                a.submit("open notepad", "voice", start)
                root.after(50, check)

            def check():
                if a.pending:
                    root.after(30, check)
                else:
                    root.after(180, verify)

            def verify():
                ok = apps.foreground() == target and a.ui.state.get() == "Done"
                results.append(ok)
                print(len(results), ok, a.ui.info.get(), flush=True)
                if not ok or len(results) == 10:
                    root.quit()
                else:
                    root.after(280, trial)

            def recognize(value, stop):
                stop.wait(.3 if results else 2.5)
                return value
            a.engine.recognize = recognize
            with patch.object(apps, "targets", return_value=[target]):
                root.after(55000, root.quit)
                root.mainloop()
            assert results == [True] * 10, results
        finally:
            if child.poll() is None and hwnd and gui.IsWindow(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
                gui.PostMessage(hwnd, c.WM_CLOSE, 0, 0)
            a.ui.close()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        root = tk.Tk()
        source = tk.Toplevel(root)
        source.title("Assistant focus test - F8")
        tk.Label(source, text="Press F8 for ten switches. No audio.", padx=40, pady=40).pack()
        root.title(sys.argv[1])
        root.geometry("300x120+450+250")
        def alternate(event):
            if event.widget == root:
                source.after(360, source.focus_force)
        root.bind("<FocusIn>", alternate)
        root.after(70000, root.destroy)
        root.mainloop()
    else:
        main()
