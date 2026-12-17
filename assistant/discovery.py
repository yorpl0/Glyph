"""Local, read-only Windows and game catalog. Never launch shortcut arguments."""
import hashlib
import json
import os
from pathlib import Path
import re

_MAINTENANCE = re.compile(r"\b(?:uninstall\w*|remove|reset|setup|installer|update\w*|repair|unins\w*|recovery)\b", re.I)
_HOSTS = {"cmd", "powershell", "pwsh", "wscript", "cscript", "rundll32", "mshta",
          "explorer", "python", "pythonw", "java", "javaw", "node", "msiexec", "regsvr32",
          "wsl", "bash", "conhost", "shutdown", "reg", "control", "mmc"}


def executable(path):
    return (path.is_absolute() and not str(path).startswith("\\\\")
            and path.suffix.lower() == ".exe" and path.stem.casefold() not in _HOSTS
            and "\\windows\\installer\\" not in str(path).casefold()
            and not re.search(r"unins|setup|install|update|helper|crashreport|autostart|icon\.exe$", path.name, re.I)
            and path.is_file())


def app_paths():
    """Use the executable registered by Windows, never a command line."""
    import winreg
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths",
                                    0, winreg.KEY_READ | view) as root:
                    for i in range(winreg.QueryInfoKey(root)[0]):
                        try:
                            name = winreg.EnumKey(root, i)
                            with winreg.OpenKey(root, name) as key:
                                value, kind = winreg.QueryValueEx(key, "")
                            if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                                continue
                            path = Path(os.path.expandvars(value.strip().strip('"')))
                            if path.name.casefold() == name.casefold() and executable(path):
                                yield path.stem, path
                        except (OSError, ValueError):
                            continue
            except OSError:
                continue


def steam_games(root):
    libraries = {root}
    index = root / "steamapps/libraryfolders.vdf"
    if index.is_file():
        data = index.read_text(encoding="utf-8", errors="replace")
        libraries.update(Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', data))
    for library in sorted(libraries):
        for manifest in (library / "steamapps").glob("appmanifest_*.acf"):
            try:
                data = dict(re.findall(r'"(\w+)"\s+"([^"]*)"', manifest.read_text(encoding="utf8")))
                key = data["appid"]
                location = library / "steamapps/common" / data["installdir"]
                if (key.isascii() and key.isdigit() and manifest.stem == "appmanifest_" + key
                        and int(data["StateFlags"]) & 4 and location.is_dir()
                        and "redistributables" not in data["name"].lower()):
                    yield data["name"], "steam://rungameid/" + key, location
            except (KeyError, ValueError, OSError):
                continue


def epic_games(root):
    for path in root.glob("*.item"):
        try:
            entry = json.loads(path.read_text(encoding="utf-8-sig"))
            key = entry["AppName"]
            loc = Path(entry["InstallLocation"])
            if (entry.get("bIsIncompleteInstall") or entry.get("bIsHidden") or
                    not re.fullmatch(r"[a-zA-Z0-9_.-]+", key) or not loc.is_dir()
                    or not entry.get("LaunchExecutable")):
                continue
            yield entry["DisplayName"], "com.epicgames.launcher://apps/" + key + "?action=launch&silent=true", loc
        except (KeyError, ValueError, TypeError, OSError):
            continue


def shortcuts(roots):
    import win32com.client
    import pywintypes
    shell = win32com.client.Dispatch("WScript.Shell")
    for root in roots:
        for link in sorted(root.rglob("*.lnk")):
            if _MAINTENANCE.search(link.stem):
                continue
            try:
                shortcut = shell.CreateShortcut(str(link))
                exe = Path(shortcut.TargetPath)
                if not executable(exe):
                    continue
                if shortcut.Arguments and exe.name.lower() != "epicgameslauncher.exe":
                    continue
                yield link.stem, exe
            except (OSError, pywintypes.com_error, AttributeError, ValueError):
                continue


def extend(entries, App):
    import win32com.client
    import pywintypes
    from dataclasses import replace
    known = {name: key for key, app in entries.items() for name in (key, *app.names)}
    seen = set()
    def add(name, spec, identity):
        name = " ".join(name.lower().split())
        if not name or identity in seen or name in known or _MAINTENANCE.search(name):
            return
        seen.add(identity)
        names = [name]
        if name.endswith(" launcher"):
            names.append(name.removesuffix(" launcher"))
        if name == "epic games launcher":
            names.append("epic")
        if name == "deadlock":
            names.append("dead lock")
        key = re.sub("[^a-z0-9]+", "_", name).strip("_") or "app"
        if key in entries:
            key += "_" + hashlib.sha256(identity.encode()).hexdigest()[:8]
        entries[key] = replace(spec, names=tuple(names))

    def desktop_app(name, path):
        if not name or _MAINTENANCE.search(name):
            return
        proc = path.name.casefold()
        for key, spec in entries.items():
            if spec.aumid and not spec.processes and any(
                    name.casefold().replace(" ", "") == n.replace(" ", "") for n in spec.names):
                return
            if proc in spec.processes:
                extra = name.casefold().strip()
                if extra and extra != key and extra not in spec.names and extra not in known:
                    entries[key] = replace(spec, names=(*spec.names, extra))
                return
        add(name, App((), (proc,), str(path)), str(path).lower())

    roots = [Path(os.environ[k]) / "Microsoft/Windows/Start Menu/Programs" for k in ("PROGRAMDATA","APPDATA")]
    roots += [Path(os.environ[k]) / "Desktop" for k in ("USERPROFILE", "PUBLIC") if k in os.environ]
    try:
        for name, path in shortcuts(roots):
            desktop_app(name, path)
    except (OSError, pywintypes.com_error):
        pass
    try:
        folder = win32com.client.Dispatch("Shell.Application").NameSpace("shell:AppsFolder")
        for item in folder.Items():
            try:
                aid, name = item.Path, item.Name
                if re.fullmatch(r"[\w.-]+![\w.-]+", aid):
                    if aid not in {a.aumid for a in entries.values()}:
                        add(name, App((), (), aumid=aid), aid)
                elif name.casefold() not in known and not _MAINTENANCE.search(name):
                    path = Path(item.ExtendedProperty("System.Link.TargetParsingPath") or "")
                    # Launch the binary alone for known standalone tools. Never
                    # copy shortcut arguments into the launch command.
                    if executable(path) and (path.name.lower() in {"taskmgr.exe","wmplayer.exe","git-bash.exe"}
                                             or not item.ExtendedProperty("System.Link.Arguments")):
                        desktop_app(name, path)
            except (OSError, ValueError, TypeError, AttributeError, pywintypes.com_error):
                continue
    except (OSError, AttributeError, pywintypes.com_error):
        pass
    for name, path in app_paths():
        desktop_app(name, path)
    steam = Path(os.environ["ProgramFiles(x86)"]) / "Steam"
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam = Path(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        pass
    epic = Path(os.environ["PROGRAMDATA"]) / "Epic/EpicGamesLauncher/Data/Manifests"
    for source in (steam_games(steam), epic_games(epic)):
        try:
            for name, uri, location in source:
                add(name, App((), (), uri=uri, directory=location), uri)
        except OSError:
            continue
