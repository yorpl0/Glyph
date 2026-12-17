"""Small desktop integrations using Windows accessibility and shell controls."""
from pathlib import Path
import os
import re
import time
from . import apps
from ..contracts import Result


def root_for(target):
    from pywinauto import Desktop
    return Desktop(backend="uia").window(handle=target.hwnd)


def live(target,ctx):
    return not ctx.stop.is_set() and apps._identify(target.hwnd)==target


def browser_tab(item):
    # Exclude ARIA tabs that belong to a web page.
    parent = item.parent()
    for _ in range(16):
        if not parent:
            break
        kind = parent.element_info.control_type
        if kind == "Document":
            return False
        if kind == "Window":
            return True
        parent = parent.parent()
    return False


def find_tab(step,ctx):
    words = re.findall(r"\w+",step["query"].casefold())
    if not words:
        return Result("failed","Name a Firefox tab.")
    matches = []
    for target in apps.targets("firefox"):
        if not live(target,ctx):
            continue
        for tab in root_for(target).descendants(control_type="TabItem"):
            title = tab.window_text().casefold()
            if all(w in title for w in words) and browser_tab(tab):
                matches.append((target,tab))
    if len(matches)!=1:
        return Result("failed",f"Found {len(matches)} Firefox tabs. Give a unique title.")
    target,tab = matches[0]
    if not live(target,ctx) or not apps.focus_window(target,ctx.stop):
        return Result("failed","Could not focus Firefox.")
    if (not live(target,ctx) or apps.foreground()!=target or
            not all(w in tab.window_text().casefold() for w in words)):
        return Result("failed","Firefox tab changed.")
    tab.select()
    if tab.is_selected() and apps.foreground()==target:
        return Result("verified","Selected Firefox tab.",target)
    return Result("unverified","Check the selected Firefox tab.")


def mic_state(root):
    controls = []
    for button in root.descendants(control_type="Button"):
        label = re.sub(r"\s*(?:\(|\[|ctrl\+).*","",button.window_text().casefold()).strip()
        if label in ("mute","unmute","mute microphone","unmute microphone") and button.is_enabled():
            # Some Discord builds expose a fixed Mute label plus a checked state.
            try:
                state = button.get_toggle_state()
            except Exception:
                state = None
            if state == 2:
                return None,None
            enabled = state == 0 if state in (0,1) else label.startswith("mute")
            controls.append((enabled,button))
    return controls[0] if len(controls)==1 else (None,None)


def discord_mic(step,ctx):
    windows = apps.targets("discord")
    if len(windows)!=1:
        return Result("failed","Open one Discord window first.")
    target = windows[0]
    wanted = step["enabled"]
    sent = False
    for _ in range(16):
        if not live(target,ctx):
            return Result("cancelled","Discord window changed or stopped.")
        enabled,button = mic_state(root_for(target))
        if enabled is wanted and live(target,ctx):
            return Result("verified","Discord mic "+("unmuted" if wanted else "muted"))
        if not sent:
            if button is None or not live(target,ctx):
                return Result("failed","Could not identify the Discord microphone control.")
            try:
                checked = button.get_toggle_state()
            except Exception:
                checked = None
            if not live(target,ctx):
                return Result("cancelled","Discord changed.")
            if checked in (0,1):
                if (checked == 0) is wanted:
                    continue
                sent = True
                button.iface_toggle.Toggle()
            elif checked != 2:
                sent = True
                button.invoke()
        if ctx.stop.wait(.08):
            break
    return Result("unverified","Check your Discord microphone status.")


def _player_state(root):
    """Only the playback bar identifies the current context independently of navigation."""
    groups = root.descendants(control_type="Group",title="Player controls")
    if len(groups)!=1:
        return None
    labels = {b.window_text().strip().casefold() for b in groups[0].descendants(control_type="Button")
              if b.is_enabled()}
    if "pause" not in labels:
        return None
    for label in labels:
        if label.endswith(" for liked songs") and "shuffle" in label:
            return label.removesuffix(" for liked songs")
    return None


_SHUFFLING = {"disable shuffle","turn off shuffle","enable smart shuffle","disable smart shuffle"}


def liked_songs(step,ctx):
    if ctx.stop.is_set():
        return Result("cancelled","Stopped")
    windows = apps.targets("spotify")
    shuffle = step["shuffle"]

    def success(target):
        return Result("verified","Playing Liked Songs"+(" on shuffle" if shuffle else ""),target)

    if len(windows)==1:
        target = windows[0]
        try:
            current = _player_state(root_for(target))
            if current and (not shuffle or current in _SHUFFLING) and live(target,ctx):
                return success(target)
        except Exception:
            pass  # The playback bar may not have loaded yet.
        if apps.foreground()!=target:
            apps.focus_window(target,ctx.stop)
    if ctx.stop.is_set():
        return Result("cancelled","Stopped")
    os.startfile("spotify:collection:tracks")
    played = shuffled = False
    deadline = time.monotonic()+15
    while time.monotonic()<deadline and not ctx.stop.wait(.25):
        windows = apps.targets("spotify")
        if len(windows)!=1:
            continue
        target = windows[0]
        try:
            root = root_for(target)
            current = _player_state(root)
            if current and (not shuffle or current in _SHUFFLING) and live(target,ctx):
                return success(target)
            buttons = {}
            for b in root.descendants(control_type="Button"):
                label = b.window_text().strip().casefold()
                if ("liked songs" in label or "shuffle" in label) and b.is_enabled():
                    buttons.setdefault(label,[]).append(b)
            def unique(*labels):
                matches = [b for label in labels for b in buttons.get(label,())]
                return matches[0] if len(matches)==1 else None
            if not live(target,ctx):
                continue
            if not current and not unique("pause liked songs","pause playlist liked songs"):
                play = unique("play liked songs","play playlist liked songs")
                if play and not played:
                    played = True
                    play.invoke()
                continue
            # The header and playback bar can duplicate the same control.
            states = {label.removesuffix(" for liked songs") for label in buttons if "shuffle" in label}
            if not shuffle or (not current and states & _SHUFFLING and "enable shuffle" not in states):
                return success(target)
            toggle = unique("enable shuffle","turn on shuffle")
            if buttons.get("enable shuffle for liked songs"):
                toggle = buttons["enable shuffle for liked songs"][0]
            if toggle and not shuffled:
                shuffled = True
                toggle.invoke()
        except Exception:
            # Spotify replaces its UI tree during navigation. Never replay a click.
            continue
    if ctx.stop.is_set():
        return Result("cancelled","Stopped")
    return Result("unverified","Check Liked Songs in Spotify. Could not verify playback or shuffle.")


def latest():
    from win32com.shell import shell
    from pywintypes import IID
    folder = Path(shell.SHGetKnownFolderPath(IID("{374DE290-123F-4565-9164-39C4925E467B}"),0,None))
    return newest(folder)


def newest(folder):
    files = []
    for path in folder.iterdir():
        if (path.name.startswith((".","~")) or path.name.lower()=="desktop.ini" or
                path.suffix.lower() in (".part",".tmp",".crdownload",".download",".partial") or
                path.is_symlink() or not path.is_file()):
            continue
        stat = path.stat()
        files.append((stat.st_ctime_ns,stat.st_mtime_ns,stat.st_size,path))
    return max(files,default=None)


VIEWABLE = {".txt",".pdf",".png",".jpg",".jpeg",".webp",".mp3",".wav",".mp4",".mkv"}


def latest_download(step,ctx):
    from win32com.shell import shell
    entry = latest()
    if not entry:
        return Result("failed","No completed file in Downloads.")
    path = entry[-1]
    if ctx.stop.is_set():
        return Result("cancelled","Stopped")
    if step["open"] and path.suffix.lower() in VIEWABLE:
        if ctx.download != entry:
            return Result("failed","Latest download changed. Ask again.")
        os.startfile(str(path))
        return Result("unverified",f"Sent {path.name} to its default viewer.")
    shell.SHOpenFolderAndSelectItems(shell.SHILCreateFromPath(str(path),0)[0],[],0)
    # Shell activation is asynchronous. Confirm the exact item, not just a folder window.
    try:
        from win32com.client import Dispatch
        windows = Dispatch("Shell.Application").Windows()
        deadline = time.monotonic()+1.5
        while time.monotonic()<deadline and not ctx.stop.wait(.08):
            for window in windows:
                try:
                    if any(Path(item.Path)==path for item in window.Document.SelectedItems()):
                        return Result("verified",f"Selected {path.name} in Explorer.")
                except Exception:
                    continue  # A navigating Explorer window may not have a document yet.
    except Exception:
        pass
    return Result("unverified",f"Requested selection of {path.name} in Explorer. File not opened.")


HANDLERS = {"find_tab":find_tab,"discord_mic":discord_mic,"liked_songs":liked_songs,
            "latest_download":latest_download}
