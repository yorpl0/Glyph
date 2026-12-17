"""Shared plan preflight and serial desktop execution."""
from copy import deepcopy
from threading import Lock

from . import conditions
from .contracts import Result

WINDOWS = {"open_app", "focus", "minimize", "maximize", "close_app"}
INPUT = {"click", "type_text", "move", "scroll", "shortcut"}
FIELDS = {
    **{name: {"app"} for name in WINDOWS},
    "set_volume": {"value"}, "adjust_volume": {"delta"}, "set_brightness": {"value"}, "mute": {"enabled"},
    "media": {"key"}, "power": {"mode"}, "move": {"x", "y"}, "scroll": {"amount"},
    "type_text": {"text"}, "click": {"button"}, "shortcut": {"keys"},
    "open_url": {"url"}, "search_web": {"query"}, "tab": {"operation"},
    "music": {"query"}, "youtube": {"query"}, "youtube_search": {"query"},
    "minimize_for_game": set(), "spotify_resume": set(), "spotify_search": {"query"},
    "tile_windows": {"apps"}, "move_monitor": {"apps","monitor"}, "undo_layout": set(),
    "find_tab": {"query"}, "discord_mic": {"enabled"}, "liked_songs": {"shuffle"},
    "latest_download": {"open"}, "launch_group": {"apps"}, "if": {"condition", "then", "else"},
}
ENUM = {
    "button": ("left", "right", "middle"), "key": ("play_pause", "next", "previous"),
    "operation": ("new", "previous", "next", "close"), "mode": ("restart", "shutdown", "sleep"),
}
_WRITER = Lock()


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and "\0" not in value and len(value) <= 10000


def _validate_step(step, handlers, registered):
    _check(isinstance(step, dict), "Each step must be an object")
    name = step.get("action")
    _check(isinstance(name, str) and name in FIELDS, "Unknown action")
    _check(name == "if" or callable(handlers.get(name)), f"Unavailable action: {name}")
    required = FIELDS[name] | {"action"}
    allowed = set(required)
    if name in INPUT:
        allowed.add("app")
    if name == "click":
        allowed.add("selector")
    _check(required <= step.keys() <= allowed, f"Invalid arguments for {name}")
    if "app" in step:
        _check(_text(step["app"]) and registered(step["app"]), "Unregistered application")
    for field, values in ENUM.items():
        if field in step:
            _check(step[field] in values, f"Invalid {field}")
    for field in ("text", "query", "url"):
        if field in step:
            _check(_text(step[field]), f"Invalid {field}")
    for field in ("x", "y", "amount", "value", "delta"):
        if field in step:
            _check(type(step[field]) is int, f"Expected integer {field}")
    if "value" in step:
        _check(0 <= step["value"] <= 100, "Expected a percentage from 0 to 100")
    elif name == "adjust_volume":
        _check(1 <= abs(step["delta"]) <= 50, "Invalid volume adjustment")
    elif name in ("liked_songs","latest_download"):
        _check(type(step["shuffle" if name=="liked_songs" else "open"]) is bool, "Expected a boolean")
    elif name in ("mute","discord_mic"):
        _check(type(step["enabled"]) is bool, "Expected a boolean")
    elif name == "scroll":
        _check(0 < abs(step["amount"]) <= 100, "Invalid scroll amount")
    elif name == "shortcut":
        from .actions.input import ALLOWED_SHORTCUTS
        keys = step["keys"]
        _check(isinstance(keys, list) and all(_text(k) for k in keys)
               and tuple(keys) in ALLOWED_SHORTCUTS, "Unsupported shortcut")
    elif "selector" in step:
        sel = step["selector"]
        _check(isinstance(sel, dict) and "control_type" in sel
               and set(sel) <= {"control_type", "auto_id", "name"}
               and len(sel) > 1 and all(_text(v) for v in sel.values()), "Invalid control selector")
    elif name == "open_url":
        from .actions.browser import valid_url
        _check(valid_url(step["url"]), "Invalid web address")
    elif name in ("launch_group","tile_windows","move_monitor"):
        apps = step["apps"]
        if name == "move_monitor":
            _check(type(step["monitor"]) is int and 1 <= step["monitor"] <= 16, "Invalid monitor")
        low,high = {"launch_group":(2,20),"tile_windows":(2,2),"move_monitor":(1,1)}[name]
        _check(isinstance(apps, list) and low <= len(apps) <= high
               and all(_text(a) and registered(a) for a in apps)
               and len(set(apps)) == len(apps), "Expected distinct registered applications")


def validate(plan, handlers, *, registered=None):
    """Validate both branches before allowing any desktop interaction."""
    if registered is None:
        from .actions.apps import registered
    _check(isinstance(plan, dict) and set(plan) == {"steps"}, "Expected a steps object")
    steps = plan["steps"]
    _check(isinstance(steps, list) and 1 <= len(steps) <= 20, "Expected 1–20 steps")
    count = len(steps)
    for step in steps:
        _validate_step(step, handlers, registered)
        if step["action"] != "if":
            continue
        condition = step["condition"]
        conditions.validate_condition(condition)
        if condition["kind"] == "app_running":
            _check(registered(condition["app"]), "Unregistered condition application")
        for branch in (step["then"], step["else"]):
            _check(isinstance(branch, list), "Expected branch steps")
            count += len(branch)
            _check(count <= 20, "At most 20 steps including branches")
            for child in branch:
                _validate_step(child, handlers, registered)
                _check(child["action"] != "if", "Nested conditions are unsupported")


def _needs_approval(step):
    return (step["action"] in {"power", "close_app", "click", "shortcut", "type_text"}
            or step.get("operation") == "close"
            or step["action"]=="discord_mic" and step["enabled"])


def _bind(step, ctx, foreground, targets):
    name = step["action"]
    app = step.get("app")
    if name in INPUT or name == "tab":
        _check(ctx.active is not None and (not app or ctx.active.app == app)
               and foreground() == ctx.active, "Foreground changed or target unavailable")
    elif name in WINDOWS - {"open_app"}:
        choices = targets(app)
        if app in ctx.pinned:
            _check(ctx.pinned[app] in choices, f"Original {app} window changed.")
            if name != "close_app":
                choices = [ctx.pinned[app]]
        elif name != "close_app" and len(choices) > 1 and ctx.active in choices and foreground() == ctx.active:
            choices = [ctx.active]
        _check(len(choices) == 1, "Expected exactly one matching window")
        if ctx.active and ctx.active.app == app:
            _check(ctx.active == choices[0], "Original window is no longer available")
        ctx.active = choices[0]


def _close_group(first, queue, ctx, targets):
    """Snapshot the exact windows covered by one consecutive close request."""
    windows = {}
    for step in [first, *queue]:
        if step["action"] != "close_app":
            break
        app = step["app"]
        _check(app not in windows, f"{app} appears twice. Name each app once.")
        choices = targets(app)
        if app in ctx.pinned:
            _check(list(choices) == [ctx.pinned[app]], f"Original {app} window changed. No windows closed.")
        _check(len(choices) <= 1, f"Found multiple {app} windows. No windows closed.")
        if not choices:
            windows[app] = None
            continue
        if ctx.active and ctx.active.app == app:
            _check(ctx.active == choices[0], "Original window is no longer available")
        windows[app] = choices[0]
    return windows


def run(plan, ctx, handlers, approve, emit, *, registered=None, foreground=None,
        targets=None, evaluate=None):
    if foreground is None or targets is None:
        from .actions import apps
        foreground = foreground or apps.foreground
        targets = targets or apps.targets
    evaluate = evaluate or conditions.evaluate
    if not _WRITER.acquire(blocking=False):
        return [Result("denied", "Desktop busy")]
    results = []
    try:
        plan = deepcopy(plan)
        validate(plan, handlers, registered=registered)
        queue = list(plan["steps"])
        approved_closes = {}
        index = 0
        while queue:
            if ctx.stop.is_set():
                return results + [Result("cancelled", "Stopped")]
            step = queue.pop(0)
            name = step["action"]
            index += 1
            ctx.arranging = bool(name=="launch_group" and queue and queue[0]["action"]=="tile_windows"
                                 and queue[0]["apps"]==step["apps"])
            if name == "if":
                verdict = evaluate(step["condition"])
                _check(type(verdict) is bool, "Unknown condition state")
                branch = "then" if verdict else "else"
                queue[:0] = step[branch]
                results.append(Result("verified", f"Selected {branch} branch"))
                continue
            if (name == "close_app" and not approved_closes and queue
                    and queue[0]["action"] == "close_app" and ctx.source in ("text", "voice")):
                windows = _close_group(step, queue, ctx, targets)
                visible = [app for app, target in windows.items() if target is not None]
                missing = [app for app, target in windows.items() if target is None]
                if visible:
                    summary = "Close these windows?\n\n" + ", ".join(visible)
                    if missing:
                        summary += "\n\nNo visible window, skipping " + ", ".join(missing)
                    accepted = approve(ctx.request_id, index, summary)
                    if ctx.stop.is_set():
                        return results + [Result("cancelled", "Stopped")]
                    if accepted is not True:
                        return results + [Result("denied", "No windows closed.")]
                    for app in visible:
                        _check(list(targets(app)) == [windows[app]], f"{app} changed. No windows closed.")
                approved_closes = windows
            grouped = name == "close_app" and step["app"] in approved_closes
            if grouped and approved_closes[step["app"]] is None:
                del approved_closes[step["app"]]
                results.append(Result("verified", f"No visible {step['app']} window to close."))
                continue
            _bind(step, ctx, foreground, targets)
            if grouped:
                _check(ctx.active == approved_closes.pop(step["app"]), "Approved window changed.")
            emit(ctx.request_id, "running", f"Step {index} · {name.replace('_', ' ')}")
            if name=="latest_download" and step["open"]:
                from .actions.integrations import latest, VIEWABLE
                ctx.download = latest()
                _check(ctx.download is not None,"No completed file in Downloads.")
                path = ctx.download[-1]
                if path.suffix.lower() in VIEWABLE:
                    if approve(ctx.request_id,index,f"Open this download?\n\n{path.name}") is not True:
                        return results + [Result("denied","Download not opened.")]
            if not grouped and _needs_approval(step):
                details = ", ".join(f"{k}={v!r}" for k, v in step.items() if k != "action")
                target = f" in {ctx.active.app}" if ctx.active and name in INPUT | {"tab"} else ""
                prompt = "Unmute your microphone in Discord?" if name=="discord_mic" else f"{name}{target}: {details}"
                accepted = approve(ctx.request_id, index, prompt)
                if ctx.stop.is_set():
                    return results + [Result("cancelled", "Stopped")]
                if accepted is not True:
                    return results + [Result("denied", "Approval declined or expired")]
                _bind(step, ctx, foreground, targets)
            if ctx.stop.is_set():
                return results + [Result("cancelled", "Stopped")]
            try:
                result = handlers[name](step, ctx)
                if not isinstance(result, Result):
                    raise TypeError("Invalid handler result")
            except Exception:
                return results + [Result("unverified", f"Unknown outcome for {name}. Check before repeating.")]
            results.append(result)
            if result.status != "verified":
                break
            if result.target:
                ctx.active = ctx.last = result.target
            if name == "close_app":
                ctx.active = ctx.last = None
        return results
    except ValueError as exc:
        return results + [Result("failed", str(exc))]
    except Exception:
        return results + [Result("failed", "Could not verify the request or desktop state")]
    finally:
        _WRITER.release()
