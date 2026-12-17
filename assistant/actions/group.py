"""Launch independent processes before waiting for their windows."""
import time

from . import apps
from ..contracts import Result


def _show_windows(names, ctx):
    """Restore minimized windows, requesting keyboard focus only for the last app."""
    import win32con
    import win32gui

    for name in names:
        if ctx.stop.is_set():
            break
        windows = apps.targets(name)
        if len(windows) != 1:
            continue
        target = windows[0]
        if name == names[-1]:
            if apps.focus_window(target, ctx.stop):
                return target
        elif apps._identify(target.hwnd) == target and win32gui.IsIconic(target.hwnd):
            win32gui.ShowWindow(target.hwnd, win32con.SW_SHOWNOACTIVATE)


def launch_group(step, ctx, timeout=10):
    names = step["apps"]
    if not names or len(set(names)) != len(names) or not all(map(apps.registered, names)):
        return Result("failed", "Expected distinct registered applications")
    waiting, opened, failed = [], [], []
    new = {}
    personal = ctx.source in ("voice", "text")
    if timeout==10 and "steam" in names:
        timeout = 25
    deadline = time.monotonic() + timeout
    visible = apps.targets_for(names)
    for name in names:
        if ctx.stop.is_set():
            return Result("cancelled", "Launch group interrupted")
        if visible[name]:
            opened.append(name)
            continue
        try:
            apps.launch(name)
            waiting.append(name)
        except OSError:
            failed.append(name)
    delay = .025
    while waiting and time.monotonic() < deadline:
        if ctx.stop.is_set():
            return Result("cancelled", "Launch group interrupted")
        visible = apps.targets_for(waiting)
        for name in waiting[:]:
            if visible[name]:
                opened.append(name)
                waiting.remove(name)
                if personal and len(visible[name]) == 1:
                    new[name] = visible[name][0]
        if waiting:
            ctx.stop.wait(delay)
            delay = min(.1, delay * 2)
    message = f"Ready: {', '.join(opened) or 'none'}"
    available = [name for name in names if name in opened]
    # Layout uses window handles and requires no keyboard focus. Pin the pair
    # so a replacement window cannot silently become part of the layout.
    if ctx.arranging and not failed and not waiting:
        pair = apps.targets_for(names)
        if any(len(pair[n])!=1 for n in names):
            return Result("failed","Expected one window per app for this layout.")
        ctx.pinned.update({n:pair[n][0] for n in names})
        return Result("verified",message,opened=tuple(new[n] for n in names if n in new))
    target = _show_windows(available, ctx) if personal and available else None
    if ctx.stop.is_set():
        return Result("cancelled", "Launch group interrupted")
    if failed or waiting:
        message += f". Missing: {', '.join(failed + waiting)}"
        return Result("unverified" if waiting else "failed", message)
    if personal and not target:
        return Result("unverified", f"{message}. Couldn't focus {names[-1]}.")
    tracked = tuple(new[name] for name in names if name in new)
    return Result("verified", message, target, tracked)


def minimize_for_game(step, ctx):
    import os
    import win32con
    import win32gui

    games = apps.game_names()
    visible = apps.targets_for(apps._registry())
    if not any(not win32gui.IsIconic(t.hwnd) for g in games for t in visible.get(g, ())):
        return Result("failed", "No visible game detected.")
    count = 0
    for name, windows in visible.items():
        if name in games:
            continue
        for target in windows:
            if ctx.stop.is_set():
                return Result("cancelled", "Interrupted")
            if (target.pid != os.getpid() and apps._identify(target.hwnd) == target
                    and not win32gui.IsIconic(target.hwnd)):
                win32gui.ShowWindow(target.hwnd, win32con.SW_SHOWMINNOACTIVE)
                count += int(win32gui.IsIconic(target.hwnd))
    return Result("verified", f"Minimized {count} registered windows.")


HANDLERS = {"launch_group": launch_group, "minimize_for_game": minimize_for_game}
