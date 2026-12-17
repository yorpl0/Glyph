"""Versioned, local routine storage. All dispatch goes through the regular runner."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
from threading import RLock


def read_json(path, key, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    if (not isinstance(data, dict) or data.get("version") != 1
            or not isinstance(data.get(key), type(default))):
        raise ValueError(f"Invalid or unsupported {path.name}")
    return data[key]


def write_json(path, key, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temporary = Path(tmp.name)
    try:
        with temporary.open("w", encoding="utf-8") as out:
            json.dump({"version": 1, key: values}, out, indent=2, allow_nan=False)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


_RESERVED = set("""
open close start launch switch maximize minimise minimize maximise focus bring
type click scroll shortcut press move mute unmute volume brightness set lower raise
increase decrease search google tab new next previous pause play resume media
stop cancel delete remove schedule shutdown restart sleep power shut turn save
run record teach create list show if wait don't do enter dictate next previous left right
middle toggle a the please could can visit go
""".split())


def _normalize(name):
    return " ".join(name.casefold().split()).rstrip(".!?")


def _name(name):
    key = _normalize(name)
    if not key or len(key) > 80 or key.split()[0] in _RESERVED or " then " in key:
        raise ValueError("Choose a short routine name distinct from built-in commands.")
    return key


def _check_steps(steps, bound=None):
    for step in steps:
        if any(k in step for k in ("hwnd", "pid", "target")):
            raise ValueError("Window identities cannot be saved")
        action = step["action"]
        if action == "if":
            _check_steps(step["then"], bound)
            _check_steps(step["else"], bound)
        if action in {"run_routine", "routine"}:
            raise ValueError("Nested routines are not supported")
        app = step.get("app")
        if app in ("it", "this", "active", "current"):
            raise ValueError("Resolve the app before saving")
        if action in {"move", "click", "scroll", "shortcut", "type_text"} and not app:
            if not bound:
                raise ValueError("Recorded input needs a named target app")
            step["app"] = bound
        if action in {"open_app", "focus", "maximize"}:
            bound = app
        elif action in {"if", "close_app", "minimize", "launch_group", "open_url", "search_web"}:
            bound = None


class Routines:
    def __init__(self, data_dir, validate):
        self.path = Path(data_dir) / "routines.json"
        self.validate = validate
        self.lock = RLock()

    def _load(self):
        return read_json(self.path, "routines", {})

    def names(self):
        with self.lock:
            return sorted(self._load())

    def lookup(self, name):
        with self.lock:
            plan = self._load().get(_normalize(name))
            if plan is not None:
                self.validate(plan)
                _check_steps(plan["steps"])
            return plan

    def save(self, name, plan, overwrite=False):
        key = _name(name)
        plan = deepcopy(plan)
        self.validate(plan)
        _check_steps(plan["steps"])
        with self.lock:
            data = self._load()
            if key in data and overwrite is not True:
                raise ValueError("Confirm replacement of the existing routine")
            data[key] = plan
            write_json(self.path, "routines", data)

    def delete(self, name):
        with self.lock:
            data = self._load()
            if data.pop(_name(name), None) is None:
                return False
            write_json(self.path, "routines", data)
            return True
