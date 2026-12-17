"""Watch opted-in events and local daily times."""
from copy import deepcopy
from datetime import datetime
import re
from pathlib import Path
from threading import Event, RLock, Thread
from time import monotonic
from uuid import uuid4

from .routines import read_json, write_json

TEMP = {".part", ".tmp", ".crdownload", ".download"}


def _processes():
    import psutil
    return {p.info["name"].casefold() for p in psutil.process_iter(["name"])
            if p.info["name"]}


def _watch(path, moved):
    from watchdog.events import FileSystemEventHandler
    from watchdog.observers import Observer

    class Handler(FileSystemEventHandler):
        def on_moved(self, event):
            if not event.is_directory:
                moved(Path(event.src_path), Path(event.dest_path))

    observer = Observer()
    observer.schedule(Handler(), path, recursive=False)
    observer.start()
    return observer


def _headphones():
    from pycaw.pycaw import AudioUtilities
    return {d.id for d in AudioUtilities.GetAllDevices(data_flow=0, device_state=1)
            if re.search(r"headphones?|headset|buds|airpods", d.FriendlyName or "", re.I)}


def _visible(values):
    from .actions import apps
    names = values - {"*"}
    if "*" in values:
        names.update(apps.game_names())
    return {name for name, targets in apps.targets_for(names).items() if targets}


def _check(kind, value):
    value = str(value).strip()
    if kind == "daily":
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("Use a local daily time like 09:00")
        return value
    if kind == "headphones":
        return "connected"
    if kind == "app" and value:
        return value.casefold()
    if not value:
        raise ValueError("Provide a process name or directory")
    if kind == "process":
        if Path(value).name != value:
            raise ValueError("Enter the executable name without a path")
        return value.casefold() if value.lower().endswith(".exe") else value.casefold() + ".exe"
    if kind == "download" and Path(value).is_absolute():
        return value
    raise ValueError("Choose process or download with an absolute directory path")


class Events:
    def __init__(self, data_dir, submit, *, processes=_processes, watch=_watch,
                 on_error=lambda message: None, now=datetime.now, devices=_headphones, visible=_visible):
        self.now, self.devices, self.visible = now, devices, visible
        self.path = Path(data_dir) / "events.json"
        self.submit, self.processes, self.watch = submit, processes, watch
        self.on_error = on_error
        self.rules = read_json(self.path, "events", [])
        for r in self.rules:
            if (not isinstance(r, dict) or type(r.get("enabled")) is not bool
                    or not all(isinstance(r.get(k), str) for k in ("kind", "id", "name", "value"))
                    or _check(r["kind"], r["value"]) != r["value"]):
                raise ValueError("Invalid events.json")
        self.lock, self.closed = RLock(), Event()
        self.thread = None
        self.observers = {}
        self.baseline = {}
        self.pending = {}
        self.recent = {}

    def list(self):
        with self.lock:
            return deepcopy(self.rules)

    def _save(self, rules):
        write_json(self.path, "events", rules)
        self.rules = rules
        enabled = {r["id"] for r in rules if r["enabled"]}
        self.baseline = {k: v for k, v in self.baseline.items() if k in enabled}
        self.pending = {k: v for k, v in self.pending.items() if k[0] in enabled}

    def add(self, name, kind, value):
        value = _check(kind, value)
        if kind == "app" and value != "*":
            from .actions import apps
            if not apps.registered(value):
                raise ValueError("Use a registered application ID or * for games")
        if kind == "download" and not Path(value).is_dir():
            raise ValueError("Choose an existing directory")
        if not name.strip():
            raise ValueError("Choose a routine")
        with self.lock:
            if any((r["name"], r["kind"], r["value"]) == (name, kind, value) for r in self.rules):
                raise ValueError("This rule already exists")
            rule = dict(id=uuid4().hex, name=name, kind=kind, value=value, enabled=True)
            self._save([*self.rules, rule])
            return rule["id"]

    def reschedule(self, id, value):
        value = _check("daily", value)
        with self.lock:
            rule = next((r for r in self.rules if r["id"] == id and r["kind"] == "daily"), None)
            if not rule or any(r != rule and r["kind"] == "daily" and r["value"] == value
                               and r["name"] == rule["name"] for r in self.rules):
                raise ValueError("Unavailable or duplicate daily rule")
            self._save([dict(r, value=value) if r == rule else r for r in self.rules])

    def remove(self, id):
        with self.lock:
            self._save([r for r in self.rules if r["id"] != id])

    def set_enabled(self, id, enabled):
        with self.lock:
            self._save([dict(r, enabled=bool(enabled)) if r["id"] == id else r for r in self.rules])

    def _moved(self, src, dest):
        if src.suffix.lower() not in TEMP or dest.suffix.lower() in TEMP:
            return
        with self.lock:
            for r in self.rules:
                if r["enabled"] and r["kind"] == "download" and Path(r["value"]) == dest.parent:
                    self.pending.setdefault((r["id"], dest), (None, 0))

    def _sync_folders(self):
        paths = {r["value"] for r in self.list() if r["kind"] == "download" and r["enabled"]}
        for path in self.observers.keys() - paths:
            old = self.observers.pop(path)
            old.stop()
            old.join(timeout=1)
        for path in paths - self.observers.keys():
            try:
                self.observers[path] = self.watch(path, self._moved)
            except OSError as exc:
                self.on_error(f"Cannot watch {path} ({exc})")

    def _poll(self):
        self._sync_folders()
        active = {r["id"]: r for r in self.list() if r["enabled"]}
        kinds = {r["kind"] for r in active.values()}
        observations = {}
        for kind, read in (("process", self.processes), ("headphones", self.devices),
                           ("app", lambda: self.visible({r["value"] for r in active.values()
                                                         if r["kind"] == "app"}))):
            if kind in kinds:
                try:
                    observations[kind] = read()
                except Exception as exc:
                    self.on_error(f"Cannot check {kind} ({exc})")
        local = self.now()
        now = monotonic()
        with self.lock:
            ready = []
            for r in self.rules:
                key, kind, value = r["id"], r["kind"], r["value"]
                if not r["enabled"] or key not in active:
                    continue
                if kind == "daily":
                    day = local.date().isoformat()
                    if local.strftime("%H:%M") == value and r.get("last_day") != day:
                        self._save([dict(item, last_day=day) if item["id"] == key else item
                                    for item in self.rules])
                        ready.append((r, (key, day)))
                elif kind in observations:
                    current = observations[kind]
                    if kind == "app" and value == "*":
                        from .actions import apps
                        current = {name for name in current if apps.game(name)}
                    elif kind != "headphones":
                        current = current & {value}
                    if current - self.baseline.get(key, current):
                        ready.append((r, key))
                    self.baseline[key] = set(current)
                elif kind == "download":
                    for token, (prev, count) in list(self.pending.items()):
                        if token[0] != key:
                            continue
                        try:
                            info = token[1].stat()
                        except OSError:
                            self.pending.pop(token)
                            continue
                        fingerprint = (info.st_size, info.st_mtime_ns)
                        stable = count + 1 if fingerprint == prev else 0
                        if stable >= 2:
                            ready.append((r, (token, fingerprint)))
                            self.pending.pop(token)
                        else:
                            self.pending[token] = fingerprint, stable
            self.recent = {k: v for k, v in self.recent.items() if v > now}
            for r, key in ready:
                if self.closed.is_set() or key in self.recent:
                    continue
                self.recent[key] = now + 5
                self.submit(r["name"], "event", r["id"])

    def _loop(self):
        import pythoncom
        pythoncom.CoInitializeEx(0)
        try:
            while not self.closed.is_set():
                try:
                    self._poll()
                except Exception as exc:
                    self.on_error(f"Event polling failed ({exc})")
                self.closed.wait(1)
        finally:
            pythoncom.CoUninitialize()
            for obs in self.observers.values():
                obs.stop()
                obs.join(timeout=1)

    def start(self):
        if self.thread is None:
            self.thread = Thread(target=self._loop, name="trigger-watcher", daemon=True)
            self.thread.start()

    def close(self):
        self.closed.set()
        if self.thread:
            self.thread.join(timeout=3)
