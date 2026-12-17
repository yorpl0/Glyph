"""Foreground-guarded desktop input and UI Automation selector lookups."""
from . import apps
from ..contracts import Result

ALLOWED_SHORTCUTS = frozenset(
    [("ctrl", k) for k in (*"acvxszyfnoptw", "tab")]
    + [("ctrl", "shift", "tab"), ("ctrl", "shift", "s")]
)


def _focused():
    from pywinauto.uia_defines import IUIA
    from pywinauto.uia_element_info import UIAElementInfo
    return UIAElementInfo(IUIA().get_focused_element())


def _focus_id(target, typing=False):
    if target is None or apps.foreground() != target:
        return None
    info = _focused()
    element = info.element
    if element.CurrentIsPassword or not element.CurrentIsEnabled:
        return None
    if typing and info.control_type not in ("Edit", "Document"):
        return None
    runtime = element.GetRuntimeId()
    if not runtime or apps.foreground() != target:
        return None
    return tuple(runtime)


def _keyboard():
    from pynput.keyboard import Controller, Key
    return Controller(), Key


def shortcut(keys, target, stop):
    if tuple(keys) not in ALLOWED_SHORTCUTS:
        return Result("failed", "Unsupported shortcut")
    initial = _focus_id(target)
    if initial is None:
        return Result("failed", "Select an accessible non-password control")
    keyboard, special = _keyboard()
    held = []
    try:
        for key in keys:
            if stop.is_set():
                return Result("cancelled", "Shortcut interrupted")
            if _focus_id(target) != initial:
                return Result("failed", "Shortcut focus changed")
            value = getattr(special, key) if len(key) > 1 else key
            held.append(value)
            keyboard.press(value)
    finally:
        for key in reversed(held):
            keyboard.release(key)
    return Result("unverified", "Shortcut sent. Check the application.")


def _literal(char):
    from pywinauto.keyboard import KeyAction
    data = char.encode("utf-16-le")
    for i in range(0, len(data), 2):
        KeyAction(chr(int.from_bytes(data[i:i + 2], "little"))).run()


def _text_value():
    from pywinauto.controls.uiawrapper import UIAWrapper
    try:
        info = _focused()
        if info.element.CurrentIsPassword:
            return None
        wrapper = UIAWrapper(info)
        try:
            return wrapper.iface_text.DocumentRange.GetText(-1) or ""
        except Exception:
            return wrapper.iface_value.CurrentValue or ""
    except Exception:
        return None


def _type(text, target, stop):
    if not text.isprintable():
        return Result("failed", "Use printable text only")
    initial = _focus_id(target, typing=True)
    if not initial:
        return Result("failed", "Focus a non-password editor before typing")
    before = _text_value()
    for char in text:
        if stop.is_set():
            return Result("cancelled", "Stopped before completing text")
        if _focus_id(target, typing=True) != initial:
            return Result("failed", "Typing stopped because focus changed")
        _literal(char)
    if not stop.wait(.08) and _focus_id(target, typing=True) == initial:
        after = _text_value()
        if before is not None and after is not None and after.count(text) > before.count(text):
            return Result("verified", "Text appeared in editor", target)
    return Result("unverified", "Text sent. Check the editor before repeating.")


def _under(target, point):
    import win32gui
    hwnd = win32gui.WindowFromPoint(point)
    return hwnd and win32gui.GetAncestor(hwnd, 2) == target.hwnd


def _at(point):
    from pywinauto import Desktop
    return Desktop(backend="uia").from_point(*point).element_info


def resolve(target, selector):
    from pywinauto import Desktop
    query = dict(selector)
    if "name" in query:
        query["title"] = query.pop("name")
    auto_id = query.pop("auto_id", None)
    matches = Desktop(backend="uia").window(handle=target.hwnd).descendants(**query)
    if auto_id:
        matches = [m for m in matches if m.element_info.automation_id == auto_id]
    if len(matches) != 1 or matches[0].element_info.element.CurrentIsPassword:
        raise ValueError("Missing, password or ambiguous control")
    control = matches[0]
    if not control.is_visible() or not control.is_enabled():
        raise ValueError("Control unavailable")
    rect = control.rectangle()
    point = ((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
    identity = control.element_info.runtime_id
    if not identity or not _under(target, point) or _at(point).runtime_id != identity:
        raise ValueError("Control covered or changed")
    return point


def _mouse():
    from pynput.mouse import Controller, Button
    return Controller(), Button


def _on_screen(point):
    import win32api
    return bool(win32api.MonitorFromPoint(point, 0))


def perform(step, ctx):
    action = step["action"]
    target = ctx.active
    if ctx.stop.is_set():
        return Result("cancelled", "Stopped")
    if not target or target.app != step.get("app", target.app) or apps.foreground() != target:
        return Result("failed", "Window focus changed")
    if action == "type_text":
        return _type(step["text"], target, ctx.stop)
    if action == "shortcut":
        return shortcut(step["keys"], target, ctx.stop)
    mouse, buttons = _mouse()
    if action == "move":
        point = step["x"], step["y"]
        if not _on_screen(point):
            return Result("failed", "Point outside screens")
        mouse.position = point
        return Result("verified" if mouse.position == point else "unverified", "Pointer moved", target)
    selector = step.get("selector")
    point = resolve(target, selector) if selector else mouse.position
    if not _under(target, point) or _at(point).element.CurrentIsPassword:
        return Result("failed", "Pointer is outside the target or over a password field")
    if ctx.stop.is_set() or apps.foreground() != target:
        return Result("cancelled", "Input interrupted")
    if selector:
        mouse.position = point
    if ctx.stop.is_set():
        return Result("cancelled", "Stopped")
    if apps.foreground() != target or mouse.position != point or not _under(target, point):
        return Result("failed", "Pointer target changed")
    if action == "scroll":
        mouse.scroll(0, step["amount"])
        return Result("unverified", "Scroll sent")
    button = getattr(buttons, step["button"])
    try:
        mouse.press(button)
    finally:
        mouse.release(button)
    if selector and not ctx.stop.wait(.08) and apps.foreground() == target:
        identity = _focused().runtime_id
        if identity and identity == _at(point).runtime_id:
            return Result("verified", "Control focused", target)
    return Result("unverified", "Click sent. Check the application.")


HANDLERS = dict.fromkeys(("move", "click", "scroll", "type_text", "shortcut"), perform)
