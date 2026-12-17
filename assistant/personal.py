"""Opt-in local counts and a small, portable subset of session memory."""
import json
import re

from . import commands, corrections, voice_rules
from .contracts import Decision
from .routines import read_json, write_json
from .session import Session, ready

FIELDS = ("recent", "closed", "setting", "music", "group")


class Personal:
    def __init__(self, directory, auto, engine):
        self.path = directory / "learning.json"
        self.correction_file = directory / "voice-corrections.json"
        self.auto, self.engine = auto, engine
        try:
            self.data = read_json(self.path, "learning", {})
            context = self.data.get("context", {})
            for category in ("app", "apps", "music", "sequences", "corrections"):
                counts = self.data.get(category, {})
                if not isinstance(counts, dict) or not all(type(n) is int and n > 0 for n in counts.values()):
                    raise ValueError("Invalid learning counts")
            if context.get("setting", "") not in ("", "set_volume", "set_brightness"):
                raise ValueError("Invalid saved setting")
            if self.data.get("enabled") is True:
                for field in FIELDS:
                    value = context.get(field)
                    if field == "group":
                        if isinstance(value, list) and all(isinstance(x, str) for x in value):
                            engine.session.group = tuple(value)
                    elif isinstance(value, str):
                        setattr(engine.session, field, value)
        except (ValueError, OSError, AttributeError):
            self.data = {}

    def save(self, data):
        write_json(self.path, "learning", data)
        self.data = data

    def clear_context(self):
        if "context" in self.data:
            self.save(dict(self.data, context={}))

    def manage(self, value, aliases, confirm):
        text = commands._POLITE.sub("", corrections.key(value))
        if text in ("enable learning", "disable learning", "forget learned preferences"):
            enabled = text == "enable learning"
            confirm("Remember app usage, music requests, repeated corrections and recent context locally?"
                    if enabled else "Disable learning and erase learned preferences and context? Saved routines and approved corrections stay.")
            self.save(dict(self.data, enabled=True) if enabled else {})
            self.engine.session = Session()
            return "Learning enabled" if enabled else "Learning off and learned data erased"
        if commands._NEGATION.search(text):
            return
        return voice_rules.manage(self.auto, text, aliases, confirm)

    def preferred(self, value, aliases):
        m = re.fullmatch(r"(open|launch|play) my (?:usual|favorite|preferred) (app|music|apps)", corrections.key(value))
        if not m:
            phrase = corrections.key(value)
            if phrase.startswith("open my "):
                plan = self.auto.routines.lookup(phrase[5:])
                if plan and all(s["action"] in ("open_app", "launch_group") for s in plan["steps"]):
                    return Decision("ready", plan)
            return
        kind = m[2]
        counts = self.data.get(kind, {})
        if not counts or self.data.get("enabled") is not True or (m[1] == "play") != (kind == "music"):
            return Decision("clarify", message="Enable learning and use that command a few times first.")
        best = max(reversed(counts), key=counts.get)
        if kind == "music":
            return ready({"action": "music", "query": best})
        names = [best] if kind == "app" else json.loads(best)
        if not isinstance(names, list) or not all(isinstance(name, str) and name in aliases.get(name, ()) for name in names):
            return Decision("clarify", message="Preferred application unavailable.")
        return ready({"action": "open_app", "app": best} if kind == "app"
                     else {"action": "launch_group", "apps": names})

    def observe(self, steps, heard, aliases, ask):
        if self.data.get("enabled") is not True:
            return
        data = self.data.copy()

        def count(kind, key):
            counts = dict(data.get(kind, {}))
            counts[key] = counts.pop(key, 0) + 1
            if len(counts) > 40:
                del counts[next(iter(counts))]
            data[kind] = counts
            return counts[key]

        session = self.engine.session
        data["context"] = {key: getattr(session, key) for key in FIELDS}
        routine = correction = None
        for step in steps:
            action = step["action"]
            if action == "music":
                count("music", step["query"])
            elif action == "open_app":
                count("app", step["app"])
            elif action == "launch_group":
                count("apps", json.dumps(step["apps"]))
        if (len(steps) > 1 or steps[0]["action"] == "launch_group") and all(
                s["action"] in voice_rules.SAFE for s in steps):
            if count("sequences", json.dumps(steps, sort_keys=True)) == 3:
                routine = {"steps": steps}
        if heard and len(steps) == 1 and steps[0]["action"] in ("open_app", "music"):
            replacement = corrections.describe(steps[0])
            if (corrections.parse(heard, replacement, aliases) == steps[0]
                    and count("corrections", json.dumps([corrections.key(heard), replacement])) == 2):
                correction = replacement
        self.save(data)
        if correction and ask(f"Remember this voice correction?\n{heard}\n→ {correction}"):
            self.engine.corrections = corrections.save(self.correction_file, self.engine.corrections,
                                                       heard, correction, aliases)
        if routine:
            name = "my usual setup"
            if not self.auto.routines.lookup(name) and ask(
                    f"Save these repeated steps as '{name}'?\n" + voice_rules.preview(routine)):
                self.auto.routines.save(name, routine)
