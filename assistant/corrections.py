"""Explicit, exact voice corrections for a single app or music request."""
import json
import re
from . import commands, hybrid
from .contracts import Decision


def key(text):
    return " ".join(text.casefold().split()).rstrip(".!?")


def describe(step):
    if step.get("action") == "open_app":
        return "Open " + str(step.get("app",""))
    return "Play " + str(step.get("query",""))


def eligible(text):
    phrase = key(text)
    return (len(phrase) <= 120 and re.match(r"^(?:opens?|launch|start|play|plays|put on|listen to) ", phrase)
            and not commands._NEGATION.search(phrase)
            and not re.search(r"[,;]|\b(?:then|or|unless|if|maybe|close|quit|delete|type|send|press|click|restart|shutdown|mute|volume|brightness|also|and (?:open|play|launch|start|hide|maximize|minimize|set|switch))\b", phrase))


def parse(heard, replacement, aliases):
    if not eligible(heard) or len(replacement) > 120:
        return None
    # Store the resolved app ID so a later nickname change cannot retarget it.
    if key(heard).startswith(("open ", "opens ", "start ", "launch ")):
        if not key(replacement).startswith("open "):
            return None
        app = hybrid.resolve(key(replacement)[5:], aliases)
        if app:
            return {"action":"open_app", "app":app}
    elif replacement.casefold().startswith("play "):
        query = replacement[5:].strip()
        if query and not re.search(r"[,;]|\b(?:then|and (?:open|close|launch|start|play))\b",query,re.I):
            return {"action":"music", "query":query}


def lookup(entries, heard, aliases):
    step = entries.get(key(heard))
    if not eligible(heard) or not isinstance(step,dict):
        return
    if step.get("action") == "open_app" and set(step) == {"action","app"}:
        app = step["app"]
        if not isinstance(app,str) or app not in aliases.get(app, ()):
            return Decision("clarify",message="Saved correction unavailable. Check the app in History.")
    elif (step.get("action") != "music" or set(step) != {"action","query"}
          or not isinstance(step["query"],str) or not 1 <= len(step["query"]) <= 120):
        return
    return Decision("ready", {"steps":[dict(step)]})


def load(path):
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):
        return {}


def save(path, entries, heard, replacement, aliases):
    updated = entries.copy()
    if replacement.strip():
        step = parse(heard, replacement.strip(), aliases)
        if not step:
            raise ValueError("Use Open followed by one installed app, or Play followed by a music title.")
        updated[key(heard)] = step
    else:
        updated.pop(key(heard),None)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(updated,indent=2),encoding="utf8")
    tmp.replace(path)
    return updated
