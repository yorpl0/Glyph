"""Exercise real Win32 operations only on this process's disposable Tk windows."""
import os
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch
import win32gui
from assistant.actions import apps
from assistant.app import Engine
from assistant.contracts import Context, Target


def main():
    root = tk.Tk()
    root.withdraw()
    handles = {}
    for i, name in enumerate(("alpha", "beta", "gamma")):
        w = tk.Toplevel(root)
        w.title("Glyph window test " + name)
        w.geometry(f"220x95+{40+240*i}+70")
        w.update()
        handles[name] = win32gui.GetParent(w.winfo_id())
    # Give the disposable desktop the initial foreground, as a user would.
    w.focus_force()
    original = apps._identify

    def identify(hwnd):
        if hwnd in handles.values():
            real = original(hwnd)
            if real and real.pid == os.getpid():
                return Target(hwnd,real.pid,next(n for n,h in handles.items() if h==hwnd))

    def exercise():
        ui = Mock()
        ui.approve.return_value = True
        engine = Engine(ui,lambda _:None,aliases={n:[n] for n in handles})
        def say(phrase):
            ctx = Context("stress","text",apps.foreground())
            engine.process(ctx,phrase)
            _,status,detail = ui.emit.call_args.args
            assert status == "done", (phrase,status,detail,apps.foreground())
        with patch.object(apps,"_identify",identify), patch.object(apps,"registered",handles.__contains__), \
             patch.object(apps,"launch",side_effect=AssertionError("No external launches")):
            active = apps.foreground()
            print("Initial test foreground",active,"current HWND",win32gui.GetForegroundWindow(),flush=True)
            if not active:
                engine.process(Context("focus","text"),"switch to gamma")
                active = apps.foreground()
                print("Background switch",ui.emit.call_args.args[1:],active,flush=True)
            if not active:
                say("minimize alpha beta and gamma")
                assert all(win32gui.IsIconic(h) for h in handles.values())
                say("maximize alpha beta and gamma")
                assert all(win32gui.GetWindowPlacement(h)[1]==3 for h in handles.values())
                print("PASS all minimized and maximized")
                active = apps.foreground()
            assert active, "No foreground window for live cycles"
            for i in range(5):
                say("open alpha beta and gamma")
                assert win32gui.GetForegroundWindow()==handles["gamma"]
                say("minimize the first two")
                assert all(win32gui.IsIconic(handles[n]) for n in ("alpha","beta"))
                say("switch to the second one")
                assert win32gui.GetForegroundWindow()==handles["beta"]
                say("maximize the first one")
                assert win32gui.GetWindowPlacement(handles["alpha"])[1]==3
                say("go back")
                print("PASS cycle",i+1,flush=True)
            before = {n:win32gui.GetWindowPlacement(handles[n])[1::3] for n in ("alpha","beta")}
            say("put alpha and beta side by side")
            a,b = [win32gui.GetWindowRect(handles[n]) for n in ("alpha","beta")]
            assert abs(a[2]-b[0])<=12 and a[0]<b[0]
            say("undo what you just did")
            assert all(win32gui.GetWindowPlacement(handles[n])[1::3]==v for n,v in before.items())
            win32gui.ShowWindow(handles["gamma"],9)
            win32gui.MoveWindow(handles["gamma"],160,120,300,200,True)
            say("move gamma to monitor 1")
            say("undo layout")
            say("minimize gamma")
            assert win32gui.IsIconic(handles["gamma"])
            say("undo")
            assert not win32gui.IsIconic(handles["gamma"])
            print("PASS side by side, monitor positioning and undo",flush=True)
            say("close alpha beta and gamma")
            assert ui.approve.call_count == 1
            deadline = time.monotonic()+1
            while any(win32gui.IsWindow(h) for h in handles.values()) and time.monotonic()<deadline:
                time.sleep(.01)
            assert not any(win32gui.IsWindow(h) for h in handles.values())
            print("PASS grouped close of three test windows")
    with ThreadPoolExecutor(1) as pool:
        def start():
            work = pool.submit(exercise)
            def poll():
                if work.done():
                    root.quit()
                else:
                    root.after(10,poll)
            poll()
            jobs.append(work)
        jobs=[]
        root.after(250,start)
        root.mainloop()
        root.destroy()
        jobs[0].result()


if __name__=="__main__":
    main()
