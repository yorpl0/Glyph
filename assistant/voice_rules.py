"""Compile explicit voice definitions with the ordinary, deterministic command parser."""
import re

from . import commands, history, hybrid, qwen
from .contracts import Context
from .routines import _name

SAFE = {"launch_group", "open_app", "minimize", "maximize", "focus", "close_app",
        "set_volume", "adjust_volume", "set_brightness", "mute", "music",
        "liked_songs", "spotify_resume", "minimize_for_game"}
_ACTION = r"(?:open|launch|start|run|play|close|minimize|maximize|set|lower|raise|turn|mute|shuffle)\b"
_BREAK = rf"(?:,\s*|\s+then\s+|\s+(?={_ACTION}))"
_DAILY = re.compile(r"every (morning|day|evening) at (\d{1,2}|[a-z]+)(?::(\d\d))?"
                    r"(?:\s*([ap])\.?m\.?)?[,\s]+(?:then )?(.+)")


def trigger(text, aliases):
    if m := _DAILY.fullmatch(text):
        period, hour, minute, half, action = m.groups()
        hour = int(hour) if hour.isdigit() else commands._NUMBERS.get(hour, -1)
        half = half or {"morning": "a", "evening": "p"}.get(period)
        if half:
            if not 1 <= hour <= 12:
                raise ValueError("Choose an hour from 1 to 12.")
            hour = hour % 12 + (12 if half == "p" else 0)
        if not 0 <= hour <= 23 or int(minute or 0) > 59:
            raise ValueError("Use a daily time like 09:30.")
        return "daily", f"{hour:02}:{minute or '00'}", action
    if m := re.fullmatch(r"when(?:ever)? (?:my )?(?:headphones|earbuds|headset) "
                         r"(?:connects?|(?:are |is )?connected)[,\s]+(?:then )?(.+)", text):
        return "headphones", "connected", m[1]
    if m := re.fullmatch(r"when(?:ever)? i (?:launch|open|start) (.+?)" + _BREAK + "(.+)", text):
        target = "*" if m[1] in ("a game", "any game") else hybrid.resolve(m[1], aliases)
        if not target:
            raise ValueError("Name one installed app or say 'a game'.")
        return "app", target, m[2]


def compile_plan(action, aliases):
    if action in ("minimize everything else", "minimize all other windows"):
        return {"steps": [{"action": "minimize_for_game"}]}
    decision, review = hybrid.plan(action, Context("preview", "text"), aliases, lambda _: None,
                                   qwen.Qwen("Lightweight"), lambda *_: None)
    if review or decision.kind != "ready" or any(s["action"] not in SAFE for s in decision.plan["steps"]):
        raise ValueError("Use explicit app, window, music or volume commands.")
    return decision.plan


def preview(plan):
    return "\n".join(history.describe(step) for step in plan["steps"])


def manage(auto, text, aliases, confirm):
    routines, events = auto.routines, auto.events
    if m := re.fullmatch(r"(pause|disable|enable|resume|remove) (?:the )?automation (.+)", text):
        matches = [r for r in events.list() if r["name"] == m[2]]
        if len(matches) != 1:
            raise ValueError("Name one automation or select its trigger in Routines.")
        rule = matches[0]
        confirm(f"{m[1].title()} {m[2]} ({rule['kind']} {rule['value']})?")
        if m[1] == "remove":
            events.remove(rule["id"])
        else:
            events.set_enabled(rule["id"], m[1] in ("resume", "enable"))
        return "Updated trigger for " + m[2]

    if m := re.fullmatch(r"(?:move|reschedule) (?:the )?automation (.+?) to (?:every day )?(?:at )?(.+)", text):
        matches = [r for r in events.list() if r["name"] == m[1] and r["kind"] == "daily"]
        daily = trigger("every day at " + m[2] + ", run", aliases)
        if len(matches) != 1 or not daily or daily[2] != "run":
            raise ValueError("Name one daily automation and give a time like 09:00.")
        confirm(f"Move {m[1]} to {daily[1]} daily?")
        events.reschedule(matches[0]["id"], daily[1])
        return f"Moved {m[1]} to {daily[1]}"
    if m := re.fullmatch(r"remember (?:that )?(my .+?) (?:is|are) (.+)", text):
        text = f"remember {m[1]} means open {m[2]}"
    event = trigger(text, aliases)
    replace = False
    if event:
        kind, value, action = event
        name = action.removeprefix("run ")
        if action.startswith("open my "):
            group = routines.lookup(action[5:])
            if group and all(s["action"] in ("open_app", "launch_group") for s in group["steps"]):
                name = action[5:]
        existing = routines.lookup(name)
        if existing:
            plan = existing
        else:
            name = {"daily": "daily " + value, "headphones": "headphones connected",
                    "app": "on " + ("game launch" if value == "*" else value)}[kind]
            plan = compile_plan(action, aliases)
        if any(step["action"] not in SAFE for step in plan["steps"]):
            raise ValueError("Use the editor to attach this routine.")
    else:
        m = (re.fullmatch(r"when(?:ever)? i say (.+?)" + _BREAK + "(.+)", text)
             or re.fullmatch(r"remember (?:that )?(.+?) means (.+)", text)
             or re.fullmatch(r"(?:change|replace|update|create) (?:the )?(?:routine|automation) (.+?) to (.+)", text))
        if not m:
            if re.match(r"^(?:whenever|when i say|when i (?:launch|open|start)|when my |every |remember |(?:change|replace|update|create) (?:the )?(?:routine|automation))", text):
                raise ValueError("Try 'when I say work mode, open Firefox'.")
            return
        name, action = m.groups()
        replace = text.startswith(("change ", "replace ", "update "))
        existing = routines.lookup(name)
        if replace and not existing:
            raise ValueError("No such routine.")
        plan = compile_plan(action, aliases)
    name = _name(name)
    create = not (event and existing)
    if create and not replace and routines.lookup(name):
        raise ValueError(f"Use 'change routine {name} to ...' or choose a different name.")
    title = f"Replace {name} for all triggers?" if replace else f"Save {name}?"
    if event:
        title = f"Automatically run {name} on {kind} {value}?"
    if any(step["action"] == "close_app" for step in plan["steps"]):
        title += "\nClosing windows still requires approval at run time."
    confirm(title + "\n\n" + preview(plan))
    with routines.lock:
        if routines.lookup(name) != existing:
            raise ValueError("Routine changed during review. Try again.")
        if create:
            routines.save(name, plan, overwrite=replace)
        if event:
            try:
                events.add(name, kind, value)
            except (OSError, ValueError):
                if create:
                    routines.delete(name)
                raise
    return "Saved " + name
