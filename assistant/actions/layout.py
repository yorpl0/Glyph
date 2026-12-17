"""Reversible positioning of existing windows. No synthetic keyboard shortcuts."""
import time
import win32api
import win32con as c
import win32gui as gui

from . import apps
from ..contracts import Result


def areas():
    monitors = [win32api.GetMonitorInfo(m) for m,_,_ in win32api.EnumDisplayMonitors()]
    return [m["Work"] for m in sorted(monitors,key=lambda m:(not (m["Flags"] & 1),m["Work"]))]


def rectangles(area, count):
    left,top,right,bottom = area
    return [(left+(right-left)*i//count,top,left+(right-left)*(i+1)//count,bottom)
            for i in range(count)]


def placement(target):
    if apps._identify(target.hwnd) != target:
        raise ValueError("Original window changed.")
    return gui.GetWindowPlacement(target.hwnd)


def geometry(state):
    # Windows rewrites internal min/max position sentinels during restore.
    return state[1], state[4]  # show state and normal rectangle


def remember(ctx, target, before):
    if before is not None:
        after = placement(target)
        if geometry(before) != geometry(after):
            ctx.changes[target] = (ctx.changes.get(target,(before,))[0],after)


def restore(changes, stop):
    if not changes or any(geometry(placement(t)) != geometry(after) for t,(_,after) in changes.items()):
        return Result("failed","Window layout changed. No windows restored.")
    for target,(before,after) in changes.items():
        if stop.is_set():
            return Result("cancelled","Stopped restoring windows.")
        if geometry(placement(target)) != geometry(after):
            return Result("failed","Window changed during restore.")
        gui.SetWindowPlacement(target.hwnd,before)
    if all(geometry(placement(t)) == geometry(before) for t,(before,_) in changes.items()):
        return Result("verified","Restored previous window layout.")
    return Result("unverified","Check the restored windows.")


def arrange(step,ctx):
    if step["action"] == "undo_layout":
        return restore(ctx.undo,ctx.stop)
    names = step["apps"]
    visible = apps.targets_for(names)
    targets = []
    for name in names:
        choices = visible[name]
        if len(choices)!=1 or ctx.pinned.get(name,choices[0]) != choices[0]:
            return Result("failed",f"Select one unchanged {name} window first.")
        targets.append(choices[0])
    before = {t:placement(t) for t in targets}
    moving = step["action"]=="move_monitor"
    if moving:
        screens = areas()
        index = step["monitor"]-1
        if index >= len(screens):
            return Result("failed",f"Only {len(screens)} monitor(s) available.")
        area = screens[index]
    else:
        monitor = win32api.MonitorFromWindow(targets[0].hwnd,c.MONITOR_DEFAULTTONEAREST)
        area = win32api.GetMonitorInfo(monitor)["Work"]
    for target,rect in zip(targets,rectangles(area,len(targets))):
        if ctx.stop.is_set():
            return Result("cancelled","Layout interrupted.")
        if geometry(placement(target)) != geometry(before[target]):
            return Result("failed","Window changed during layout.")
        hwnd = target.hwnd
        if gui.IsIconic(hwnd) or placement(target)[1]==c.SW_SHOWMAXIMIZED:
            gui.ShowWindow(hwnd,c.SW_RESTORE)
        left,top,right,bottom = rect
        if moving:
            x,y,r,b = gui.GetWindowRect(hwnd)
            right = min(right,left+r-x)
            bottom = min(bottom,top+b-y)
        if ctx.stop.is_set() or apps._identify(hwnd)!=target:
            return Result("failed","Window changed or action stopped.")
        gui.SetWindowPos(hwnd,0,left,top,right-left,bottom-top,c.SWP_NOZORDER|c.SWP_NOACTIVATE)
        maximized = moving and before[target][1]==c.SW_SHOWMAXIMIZED
        if maximized:
            gui.ShowWindow(hwnd,c.SW_MAXIMIZE)
        deadline = time.monotonic()+.6
        while True:
            remember(ctx,target,before[target])
            actual = gui.GetWindowRect(hwnd)
            if maximized:
                match = placement(target)[1]==c.SW_SHOWMAXIMIZED and win32api.GetMonitorInfo(win32api.MonitorFromWindow(hwnd))["Work"]==area
            else:
                match = all(abs(a-b)<=12 for a,b in zip(actual,(left,top,right,bottom)))
            if match:
                break
            if time.monotonic()>=deadline or ctx.stop.wait(.025):
                return Result("unverified",f"Check the size of {target.app}. Try undo layout.")
    return Result("verified","Positioned "+", ".join(names))


HANDLERS = dict.fromkeys(("tile_windows","move_monitor","undo_layout"),arrange)
