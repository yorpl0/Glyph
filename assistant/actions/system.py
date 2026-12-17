"""OS adapters for system actions. Sensitive operations require runner approval."""
import ctypes
import os
from pathlib import Path
import subprocess

from ..contracts import Result


def _endpoint():
    from pycaw.pycaw import AudioUtilities
    device = AudioUtilities.GetSpeakers()
    return device.EndpointVolume if device else None


def _brightness(value, stop):
    import screen_brightness_control as sbc

    reports = []
    monitors = sbc.list_monitors()
    for index, name in enumerate(monitors):
        if stop.is_set():
            return Result("cancelled", "Brightness change interrupted")
        try:
            sbc.set_brightness(value, display=index)
            if sbc.get_brightness(display=index) != [value]:
                reports.append(f"{name} did not confirm {value}%")
        except Exception as exc:
            reports.append(f"{name}: {type(exc).__name__}")
    if reports:
        return Result("unverified", ", ".join(reports))
    if not monitors:
        return Result("failed", "No compatible display")
    return Result("verified", f"Brightness {value}%")


def _power(mode):
    if mode == "sleep":
        if not ctypes.windll.powrprof.SetSuspendState(False, False, False):
            raise OSError("Sleep unavailable")
    else:
        exe = Path(os.environ["WINDIR"]) / "System32/shutdown.exe"
        subprocess.Popen([str(exe), {"shutdown": "/s", "restart": "/r"}[mode], "/t", "0"])


def _media(key):
    import win32api
    import win32con
    code = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1}[key]
    try:
        win32api.keybd_event(code, 0, 0, 0)
    finally:
        win32api.keybd_event(code, 0, win32con.KEYEVENTF_KEYUP, 0)


def system(step, ctx):
    if ctx.stop.is_set():
        return Result("cancelled", "Stopped")
    action = step["action"]
    if action == "power":
        _power(step["mode"])
        return Result("unverified", f"Requested {step['mode']}")
    if action == "media":
        _media(step["key"])
        return Result("unverified", "Media key sent")
    value = step.get("value")
    if action not in ("mute","adjust_volume") and (type(value) is not int or not 0 <= value <= 100):
        return Result("failed", "Expected an integer from 0 to 100")
    if action == "set_brightness":
        return _brightness(value, ctx.stop)
    endpoint = _endpoint()
    if endpoint is None:
        return Result("failed", "No audio output available")
    if ctx.stop.is_set():
        return Result("cancelled", "Stopped")
    if action == "mute":
        if type(step["enabled"]) is not bool:
            return Result("failed", "Invalid mute state")
        endpoint.SetMute(int(step["enabled"]), None)
        matched = bool(endpoint.GetMute()) == step["enabled"]
    else:
        if action == "adjust_volume":
            delta = step.get("delta")
            if type(delta) is not int or not 1 <= abs(delta) <= 50:
                return Result("failed", "Invalid volume adjustment")
            value = max(0, min(100, round(endpoint.GetMasterVolumeLevelScalar()*100) + delta))
            if ctx.stop.is_set():
                return Result("cancelled", "Stopped")
        endpoint.SetMasterVolumeLevelScalar(value / 100, None)
        matched = round(endpoint.GetMasterVolumeLevelScalar() * 100) == value
    return Result("verified" if matched else "unverified",
                  f"{action}: {step.get('enabled', value)}" if matched else "Audio did not match request")


HANDLERS = dict.fromkeys(("set_volume", "adjust_volume", "mute", "set_brightness", "media", "power"), system)
