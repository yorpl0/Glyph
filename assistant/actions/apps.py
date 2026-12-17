"""Registry-backed launches and observable Windows window operations."""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import subprocess
import time

from ..contracts import Result, Target


@dataclass(frozen=True)
class App:
    names: tuple[str, ...]
    processes: tuple[str, ...]
    exe: str = ""
    aumid: str = ""
    uri: str = ""
    directory: Path | None = None


_DEFAULTS = {
    "notepad": App(("windows notepad",), ("notepad.exe",), r"%WINDIR%\System32\notepad.exe"),
    "calculator": App(("calc",), ("calculatorapp.exe", "calculator.exe"), r"%WINDIR%\System32\calc.exe"),
    "paint": App(("mspaint",), ("mspaint.exe",), r"%WINDIR%\System32\mspaint.exe"),
    "explorer": App(("file explorer",), ("explorer.exe",), r"%WINDIR%\explorer.exe"),
    "chrome": App(("google chrome",), ("chrome.exe",)),
    "edge": App(("microsoft edge", "msedge"), ("msedge.exe",)),
    "firefox": App(("mozilla firefox", "browser", "the browser", "my browser",
                    "default browser", "the default browser", "web browser"), ("firefox.exe",)),
    "brave": App(("brave browser",), ("brave.exe",)),
    "vscode": App(("visual studio code", "vs code", "code"), ("code.exe",)),
    "spotify": App(("spotify music",), ("spotify.exe",), aumid="SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"),
    "discord": App((), ("discord.exe",)),
    "steam": App((), ("steam.exe",)),
}


@lru_cache(maxsize=1)
def _registry():
    entries = dict(_DEFAULTS)
    config = Path(os.environ["LOCALAPPDATA"]) / "DesktopAssistant" / "apps.json"
    if config.is_file():
        for app, spec in json.loads(config.read_text(encoding="utf-8-sig")).items():
            if not re.fullmatch(r"[a-z0-9_-]+", app):
                raise ValueError("Invalid app ID in apps.json")
            old = entries.get(app, App((), ()))
            names = spec.get("aliases", [])
            proc = spec.get("process")
            if not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names):
                raise ValueError("Expected a list of aliases in apps.json")
            if not old.processes and not proc:
                raise ValueError(f"Specify process for {app}")
            entries[app] = App(
                old.names + tuple(n.casefold() for n in names),
                (proc.casefold(),) if proc else old.processes,
                spec.get("exe", old.exe), spec.get("aumid", old.aumid),
            )
    if os.name == "nt":
        from ..discovery import extend
        extend(entries, App)
    return entries


def refresh():
    _registry.cache_clear()
    _shortcuts.cache_clear()
    return len(_registry())


_last_miss = ("", 0.0)


def refresh_for(name):
    """Do one local rescan per unresolved request. Debounce immediate retries."""
    global _last_miss
    if _last_miss[0] == name and time.monotonic()-_last_miss[1] < 5:
        return
    refresh()
    _last_miss = (name, time.monotonic())


def registered(app):
    return app in _registry()


def game_names():
    return {name for name in _registry() if game(name)}


def game(app):
    entry = _registry().get(app)
    return bool(entry and entry.uri)


def steam_game(app):
    entry = _registry().get(app)
    return bool(entry and entry.uri.startswith("steam://rungameid/"))


def aliases():
    output = {}
    for app, entry in _registry().items():
        names = dict.fromkeys((app, *entry.names))
        for original in tuple(names):
            spoken = re.sub(r"[^\w]+|_", " ", original.casefold().replace("+", " plus ")
                            .replace("&", " and ")).strip()
            if spoken:
                names[spoken] = None
                if len(spoken) >= 5 and " " in spoken:
                    names[spoken.replace(" ", "")] = None
                if re.fullmatch(r"(word|excel|powerpoint|outlook|onenote|publisher|access) 20\d\d", spoken):
                    names[spoken.split()[0]] = None
                    names["microsoft " + spoken.split()[0]] = None
        for name in names:
            output.setdefault(name, []).append(app)
    return output


@lru_cache(maxsize=1)
def _shortcuts():
    # Discover shortcuts only for explicitly registered applications.
    allowed = {name: app for app, entry in _registry().items() if not entry.exe and not entry.uri
               and (not entry.aumid or app in _DEFAULTS)
               for name in (app, *entry.names) if "browser" not in name or name == "brave browser"}
    matches = {}
    for folder in ("APPDATA", "PROGRAMDATA"):
        root = Path(os.environ[folder]) / "Microsoft/Windows/Start Menu/Programs"
        for path in sorted(root.rglob("*.lnk")):
            key = allowed.get(path.stem.casefold())
            if key:
                matches.setdefault(key, path)
    return matches


def launch(app):
    entry = _registry()[app]
    if entry.uri:
        os.startfile(entry.uri)
        return
    if entry.exe:
        path = Path(os.path.expandvars(entry.exe))
        if path.is_absolute() and path.suffix.lower() == ".exe" and path.is_file():
            subprocess.Popen([str(path)], shell=False)
            return
    shortcut = _shortcuts().get(app) if not entry.aumid or app in _DEFAULTS else None
    if shortcut:
        os.startfile(shortcut)
    elif re.fullmatch(r"[\w.-]+![\w.-]+", entry.aumid):
        explorer = str(Path(os.environ["WINDIR"]) / "explorer.exe")
        subprocess.Popen([explorer, "shell:AppsFolder\\" + entry.aumid], shell=False)
    else:
        raise FileNotFoundError(f"Configure {app} in apps.json or install its Start Menu shortcut.")


def is_unlocked():
    # Opening the input desktop fails if a secure desktop is active.
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.OpenInputDesktop.restype = ctypes.c_void_p
    handle = user.OpenInputDesktop(0, False, 0x100)
    if not handle:
        return False
    user.CloseDesktop(ctypes.c_void_p(handle))
    return True


@lru_cache(maxsize=1)
def _kernel():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    return kernel


def _packaged_id(pid):
    """Resolve a packaged process by its registered application identity."""
    kernel = _kernel()
    handle = ctypes.c_void_p(kernel.OpenProcess(0x1000, False, pid))
    if not handle.value:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(256)
        size = ctypes.c_uint(len(buf))
        if kernel.GetApplicationUserModelId(handle, ctypes.byref(size), buf) == 0:
            return buf.value
        return ""
    finally:
        kernel.CloseHandle(handle)


def _identify(hwnd):
    import psutil
    import win32gui
    import win32process
    import pywintypes

    if not hwnd:
        return None
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        owner = psutil.Process(pid)
        process = owner.name().casefold()
        if process == "explorer.exe" and win32gui.GetClassName(hwnd) not in ("CabinetWClass", "ExploreWClass"):
            return None
        # Steam's Chromium helper also owns Friends and chat windows.
        if (process=="steamwebhelper.exe" and win32gui.GetClassName(hwnd)=="SDL_app"
                and win32gui.GetWindowText(hwnd)=="Steam" and registered("steam")):
            return Target(hwnd,pid,"steam")
        matches = [app for app, spec in _registry().items() if process in spec.processes]
        if not matches:
            aid = _packaged_id(pid)
            if aid:
                matches = [app for app, spec in _registry().items() if spec.aumid == aid]
        if not matches and any(a.directory for a in _registry().values()):
            path = Path(owner.exe())
            matches = [app for app, spec in _registry().items() if spec.directory and path.is_relative_to(spec.directory)]
        if len(matches) > 1:
            return None
        return Target(hwnd, pid, matches[0] if matches else process.removesuffix(".exe"))
    except (psutil.Error, pywintypes.error):
        return None


def foreground():
    import win32gui
    return _identify(win32gui.GetForegroundWindow())


def targets(app):
    return targets_for([app])[app]


def targets_for(names):
    """One live desktop scan per launch batch. Never cache between operations."""
    import win32gui
    import win32con

    found = {name: [] for name in names}

    def inspect(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or win32gui.GetWindow(hwnd, win32con.GW_OWNER):
            return
        if not win32gui.GetWindowTextLength(hwnd):
            return
        target = _identify(hwnd)
        if target and target.app in found:
            found[target.app].append(target)

    win32gui.EnumWindows(inspect, None)
    return found


def ready(app):
    return bool(targets(app))


def restore(target, stop=None, timeout=.55):
    import win32gui
    import win32con
    import pywintypes

    if not target or (stop and stop.is_set()) or _identify(target.hwnd) != target:
        return False
    hwnd = target.hwnd
    deadline = time.monotonic() + timeout
    try:
        if win32gui.IsIconic(hwnd):
            # A different application's UI thread may need time to restore.
            ctypes.windll.user32.ShowWindowAsync(ctypes.c_void_p(hwnd), win32con.SW_RESTORE)
        elif foreground() == target:
            return True
        win32gui.SetForegroundWindow(hwnd)
    except pywintypes.error:
        # Windows can report a failed request while a restore is still pending.
        pass
    while not (stop and stop.is_set()):
        if _identify(hwnd) != target:
            return False
        if (win32gui.GetForegroundWindow() == hwnd and not win32gui.IsIconic(hwnd)
                and win32gui.IsWindowVisible(hwnd)):
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        delay = min(.025, remaining)
        if stop is None:
            time.sleep(delay)
        else:
            stop.wait(delay)
    return False


def focus_window(target, stop):
    if restore(target, stop):
        return True
    if stop.wait(.035) or _identify(target.hwnd) != target or target not in targets(target.app):
        return False
    # Give the app's accessibility provider a chance to activate its own
    # window. The foreground must still match before any input can run.
    import win32gui
    if win32gui.IsWindow(target.hwnd) and not stop.is_set():
        try:
            from pywinauto.uia_defines import IUIA
            element = IUIA().iuia.ElementFromHandle(target.hwnd)
            if element.CurrentProcessId == target.pid and not stop.is_set():
                element.SetFocus()
        except Exception:
            pass  # Some games and applications don't expose a UIA provider.
    return restore(target, stop)


def _change(target, action):
    import win32con
    import win32gui
    if action == "close_app":
        win32gui.PostMessage(target.hwnd, win32con.WM_CLOSE, 0, 0)
    else:
        mode = win32con.SW_MINIMIZE if action == "minimize" else win32con.SW_MAXIMIZE
        win32gui.ShowWindow(target.hwnd, mode)


def _changed(target, action):
    import win32con
    import win32gui
    if action == "close_app":
        # WM_CLOSE may destroy the handle during process lookup. Check visibility
        # directly, including apps that hide in the notification area.
        return not win32gui.IsWindowVisible(target.hwnd)
    if _identify(target.hwnd) != target:
        return False
    if action == "minimize":
        return bool(win32gui.IsIconic(target.hwnd))
    if action == "maximize":
        return win32gui.GetWindowPlacement(target.hwnd)[1] == win32con.SW_SHOWMAXIMIZED
    return False


def window(step, ctx, timeout=7):
    app, action = step["app"], step["action"]
    if not registered(app):
        return Result("failed", f"Unknown app: {app}")
    if ctx.stop.is_set():
        return Result("cancelled", "Stopped")
    windows = targets(app)
    launched = not windows and action == "open_app"
    if launched:
        launch(app)
        if timeout == 7 and (app=="steam" or game(app)):
            timeout = 30
        deadline = time.monotonic() + timeout
        delay = .025
        while not windows and time.monotonic() < deadline:
            if ctx.stop.wait(delay):
                return Result("cancelled", "Stopped during launch")
            windows = targets(app)
            delay = min(.1, delay * 2)
        if not windows:
            return Result("unverified", f"Launch sent but no {app} window appeared")
    if action != "open_app" and ctx.active and ctx.active.app == app:
        if ctx.active not in windows:
            return Result("failed", "Original window is no longer available")
        windows = [ctx.active]
    if len(windows) != 1:
        return Result("failed", f"Expected one {app} window, found {len(windows)}")
    target = windows[0]
    if ctx.stop.is_set():
        return Result("cancelled", "Stopped")
    if _identify(target.hwnd) != target:
        return Result("failed", "Window changed")
    if action in ("open_app", "focus"):
        if focus_window(target, ctx.stop):
            return Result("verified", f"Focused {app}", target, (target,) if launched else ())
        if ctx.stop.is_set():
            return Result("cancelled", "Stopped while switching windows")
        return Result("unverified", f"{app} is open. Windows did not switch to it. "
                      "Select its taskbar icon. No further steps ran.")
    before = None
    if action in ("minimize","maximize") and ctx.source in ("voice","text"):
        from . import layout
        before = layout.placement(target)
    _change(target, action)
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if _changed(target, action):
            if before is not None:
                layout.remember(ctx,target,before)
            return Result("verified", f"{action}: {app}", None if action == "close_app" else target)
        if ctx.stop.wait(.05):
            return Result("cancelled", "Stopped waiting for window")
    return Result("unverified", f"Check {app} for an open prompt")


HANDLERS = dict.fromkeys(("open_app", "focus", "minimize", "maximize", "close_app"), window)
