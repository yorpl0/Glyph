"""Opt-in, single-window draft recorder. Never records text, saves or runs a plan."""
from queue import Empty, Full, Queue
from threading import Event, Thread

from .actions import apps, input


def _chord():
    # Poll only approved modifiers and virtual keys. No text listener.
    import win32api

    def held(code):
        return win32api.GetAsyncKeyState(code) < 0

    if not held(0x11) or any(held(code) for code in (0x12, 0x5B, 0x5C)):
        return None
    shift = held(0x10)
    for keys in input.ALLOWED_SHORTCUTS:
        if shift == ("shift" in keys) and held(9 if keys[-1] == "tab" else ord(keys[-1].upper())):
            return keys
    return None


def _selector(target, point):
    element = input._at(point)
    if element.element.CurrentIsPassword or not input._under(target, point):
        raise ValueError("Outside selected window or password field")
    selector = {"control_type": element.control_type}
    if element.automation_id:
        selector["auto_id"] = element.automation_id
    elif element.control_type in ("Button", "CheckBox", "RadioButton", "TabItem", "MenuItem") and element.name:
        selector["name"] = element.name
    else:
        raise ValueError("No stable identifier")
    input.resolve(target, selector)
    return selector


class Recorder:
    def __init__(self):
        self.notice = ""
        self._steps = []
        self._thread = None
        self._halt = Event()
        self._halt.set()

    @property
    def recording(self):
        return not self._halt.is_set()

    def start(self, target):
        if self._thread is not None:
            raise ValueError("Stop or discard the previous recording first")
        if not target or apps.foreground() != target or not apps.registered(target.app):
            raise ValueError("Focus one registered application before recording")
        self._target = target
        self._queue = Queue(maxsize=32)
        self._steps = []
        self.notice = "Recording supported controls only"
        self._halt.clear()
        self._thread = Thread(target=self._observe, daemon=True)
        self._thread.start()

    def _pause(self, reason):
        self.notice = reason
        self._halt.set()

    def _enqueue(self, point, action, value):
        if not self.recording:
            return
        try:
            self._queue.put_nowait((point, action, value))
        except Full:
            self._pause("Recording paused. Too many interactions.")

    def _observe(self):
        import pythoncom
        initialized = False
        try:
            pythoncom.CoInitializeEx(0)
            initialized = True
            from pynput.mouse import Listener

            def click(x, y, button, pressed):
                if pressed:
                    self._enqueue((x, y), "click", button.name)

            def scroll(x, y, dx, dy):
                if dy:
                    self._enqueue((x, y), "scroll", dy)

            with Listener(on_click=click, on_scroll=scroll):
                last = None
                while not self._halt.is_set():
                    if apps.foreground() != self._target:
                        self._pause("Window changed. Review captured steps.")
                        break
                    chord = _chord()
                    if chord and chord != last:
                        self._append(None, "shortcut", chord)
                    last = chord
                    try:
                        item = self._queue.get(timeout=.03)
                    except Empty:
                        continue
                    self._append(*item)
        except Exception:
            self._pause("Recording paused at an inaccessible or unsupported control.")
        finally:
            if initialized:
                pythoncom.CoUninitialize()

    def _append(self, point, action, value):
        if self._halt.is_set() or apps.foreground() != self._target:
            self._pause("Window changed. Review captured steps.")
            return
        step = {"action": action, "app": self._target.app}
        if action == "shortcut":
            if tuple(value) not in input.ALLOWED_SHORTCUTS:
                return
            if input._focus_id(self._target) is None:
                raise ValueError("Inaccessible or password control")
            step["keys"] = list(value)
        elif action == "scroll":
            if not input._under(self._target, point) or input._at(point).element.CurrentIsPassword:
                raise ValueError("Cannot record scroll here")
            if self._steps and self._steps[-1]["action"] == "scroll":
                value += self._steps.pop()["amount"]
            if not value:
                return
            if abs(value) > 100:
                raise ValueError("Scroll too large")
            step["amount"] = value
        elif action == "click" and value in ("left", "middle", "right"):
            step.update(button=value, selector=_selector(self._target, point))
        else:
            raise ValueError("Unsupported input")
        self._steps.append(step)
        if len(self._steps) == 20:
            self._pause("Recording reached 20 steps.")

    def stop(self):
        if self.recording:
            self.notice = f"Stopped after {len(self._steps)} steps"
        self._halt.set()
        if self._thread is not None:
            self._thread.join(timeout=1)
            if self._thread.is_alive():
                raise RuntimeError("Waiting for control lookup. Try stopping again.")
            self._thread = None
        steps, self._steps = self._steps, []
        return {"steps": steps}

    def discard(self):
        self.stop()
        self.notice = ""
