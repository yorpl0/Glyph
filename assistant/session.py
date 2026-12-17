"""Small session memory for verified personal commands. No raw command history."""
from dataclasses import dataclass, field
import re

from .commands import _NUMBERS
from .contracts import Decision, Target

_ORDINAL = {"first":0, "second":1, "third":2, "fourth":3, "last":-1}
_ACTION = {"hide":"minimize", "minimize":"minimize", "maximize":"maximize",
           "close":"close_app", "switch to":"focus", "focus":"focus", "bring back":"open_app",
           "open":"open_app", "reopen":"open_app"}


def ready(*steps):
    return Decision("ready", {"steps":list(steps)})


def unsure():
    return Decision("clarify", message="I can't identify that target. Please name it.")


@dataclass
class Session:
    group: tuple[str, ...] = ()
    recent: str = ""
    closed: str = ""
    previous: Target | None = None
    opened: dict[str, Target] = field(default_factory=dict)
    setting: str = ""
    music: str = ""
    undo: dict[Target,tuple] = field(default_factory=dict)
    repeat: str = ""

    def remember(self, steps, results, before):
        if any(s["action"] in ("launch_group", "open_app") for s in steps):
            self.opened.clear()
            self.group = ()
        self.repeat = ""
        if len(steps)==len(results)==1 and results[0].status=="verified":
            if steps[0]["action"] in ("open_app","focus","maximize","minimize","close_app"):
                self.repeat = steps[0]["action"]
        group = []
        opened = {}
        for step, result in zip(steps, results):
            if result.status != "verified":
                continue
            action = step["action"]
            if action in ("open_app","launch_group"):
                group.extend(step["apps"] if action == "launch_group" else [step["app"]])
                opened.update((t.app, t) for t in result.opened)
                self.recent = group[-1]
            elif action=="tile_windows":
                self.group = tuple(step["apps"])
                self.recent = self.group[-1]
            elif action=="move_monitor":
                self.recent = step["apps"][0]
            elif action in ("focus","minimize","maximize"):
                self.recent = step["app"]
            elif action == "close_app":
                if not result.message.startswith("No visible"):
                    self.closed = self.recent = step["app"]
                    self.opened.pop(self.closed, None)
                    opened.pop(self.closed, None)
            elif action == "music":
                self.music = step["query"]
            elif action in ("set_volume","set_brightness","adjust_volume"):
                self.setting = "set_volume" if action == "adjust_volume" else action
            if action in ("open_app","launch_group","focus","music") and result.target:
                if before and result.target != before:
                    self.previous = before
                before = result.target
        if group:
            self.group = tuple(dict.fromkeys(group))
            self.opened = opened

    def followup(self, text, ctx, aliases):
        phrase = " ".join(text.casefold().split()).rstrip(".!?")
        phrase = re.sub(r"^(?:please |actually,? |can you |could you )+", "", phrase)
        background = re.fullmatch(r"(?:open|launch|start) (.+?) (?:but|and) (?:keep|leave|put) (.+?) in the background",phrase)
        if background:
            front,back = (aliases.get(n,[]) for n in background.groups())
            if len(front)!=1 or len(back)!=1 or front==back:
                return unsure()
            return ready({"action":"minimize","app":back[0]},{"action":"open_app","app":front[0]})
        if phrase in ("undo","undo that","undo layout","undo what you just did","undo the last command"):
            if not self.undo:
                return Decision("clarify",message="Only the most recent window layout change can be undone.")
            ctx.undo = self.undo.copy()
            return ready({"action":"undo_layout"})
        repeat = re.fullmatch(r"(?:do (?:that|it) (?:with|for)|same (?:with|for)) (.+?)(?: instead| too)?",phrase)
        if repeat:
            target = aliases.get(repeat[1],[])
            if not self.repeat or len(target)!=1:
                return unsure()
            return ready({"action":self.repeat,"app":target[0]})
        move = re.fullmatch(r"(?:move|send|put) (.+?) (?:over )?to (?:my |the )?(?:(first|second|third|fourth|\d+)(?:st|nd|rd|th)? (?:monitor|screen|display)|(?:monitor|screen|display) (\d+|one|two|three|four))",phrase)
        if move:
            name = move[1]
            number = move[2] or move[3]
            index = int(number) if number.isdigit() and len(number)<=2 else _NUMBERS.get(number,_ORDINAL.get(number,-1)+1)
            if name in ("that","it","that window","this","this window"):
                original = (ctx.last or ctx.active) if name.startswith(("that","it")) else ctx.active
                if not original:
                    return unsure()
                app = original.app
                ctx.pinned[app] = original
            else:
                matches = aliases.get(name,[])
                if len(matches)!=1:
                    return unsure()
                app = matches[0]
            return ready({"action":"move_monitor","apps":[app],"monitor":index})
        # Normalize layout requests only, never song titles or dictated text.
        pair = re.fullmatch(r"(put|place|arrange|snap|tile|open|launch|start|show) (.+?) (?:beside|next to|alongside) (.+)",phrase)
        if pair and pair[3]!="each other":
            phrase = f"{pair[1]} {pair[2]} and {pair[3]} side by side"
        if phrase.startswith(("tile ","arrange ","snap ")):
            phrase = re.sub(r" horizontally$", " side by side", phrase)
        phrase = re.sub(r" side-by-side$", " side by side", phrase)
        combined = re.fullmatch(r"(?:open|launch|start) (.+?) (?:and |then |and then )?(?:put |arrange |place )?(?:them |both )?side by side",phrase)
        if combined:
            phrase = combined[1]+" side by side"
        tile = re.fullmatch(r"(?:(?:put|arrange|keep|show|place|snap|tile) )?(.+?) (?:side by side|next to each other)",phrase)
        if tile and not re.match(r"^(?:play|type|dictate|search|google|watch) ",phrase):
            if tile[1] in ("them","both","the two windows"):
                names = list(self.group)
            else:
                names = []
                for name in re.split(r"\s+and\s+|\s*&\s*|,\s*",tile[1]):
                    options = aliases.get(name,[])
                    if len(options)!=1:
                        return unsure()
                    names.append(options[0])
            if len(set(names))!=2 or len(names)!=2:
                return unsure()
            steps = [{"action":"tile_windows","apps":names}]
            if combined:
                steps.insert(0,{"action":"launch_group","apps":names})
            return ready(*steps)
        except_for = re.fullmatch(r"(?:close|quit) (?:everything|all apps|all windows) (?:except(?: for)?|but) (.+)",phrase)
        if except_for:
            return close_except(except_for[1],ctx,aliases)
        if phrase in ("go back", "go back to what i was doing", "switch back", "previous window"):
            if not self.previous or self.previous.app not in aliases:
                return unsure()
            ctx.pinned[self.previous.app] = self.previous
            return ready({"action":"focus","app":self.previous.app})
        if phrase in ("close everything i just opened", "close what i just opened",
                      "close the apps i just opened"):
            if not self.opened:
                return Decision("clarify", message="No newly opened windows tracked. Name the apps to close.")
            ctx.pinned.update(self.opened)
            return ready(*({"action":"close_app","app":name} for name in self.opened))
        if phrase in ("open that again","open it again","reopen it","bring it back","bring that back",
                      "reopen the last app","reopen the last closed app"):
            name = self.closed if "last closed" in phrase else self.recent
            return ready({"action":"open_app","app":name}) if name else unsure()
        level = re.fullmatch(r"(?:make|set|change) (?:it|that)(?: to)? (\d{1,3}|[a-z]+(?: [a-z]+)?)(?: ?%| percent)?",phrase)
        if level:
            value = int(level[1]) if level[1].isdigit() else _NUMBERS.get(level[1])
            if value is None:
                return None
            if not self.setting or value > 100:
                return unsure()
            return ready({"action":self.setting, "value":value})
        match = re.fullmatch(r"(hide|minimize|maximize|close|switch to|focus|open|reopen|bring back) "
                             r"(?:the )?(first|second|third|fourth|last|both|them|all of them)"
                             r"(?: (\d{1,2}|[a-z]+))?(?: apps| windows)?", phrase)
        if not match:
            return None
        action, position, count = match.groups()
        group = self.group
        if not group:
            return unsure()
        if position in ("them","all of them","both"):
            if count or len(group) < 2 or position == "both" and len(group) != 2:
                return unsure()
            names = group
        elif count and count not in ("one","1","app","window"):
            n = int(count) if count.isdigit() else _NUMBERS.get(count,0)
            if not 1 <= n <= len(group) or position not in ("first","last"):
                return unsure()
            names = group[:n] if position == "first" else group[-n:]
        else:
            index = _ORDINAL[position]
            if index >= len(group):
                return unsure()
            names = (group[index],)
        if _ACTION[action] == "open_app" and len(names) > 1:
            return ready({"action":"launch_group", "apps":list(names)})
        for name in names:
            if name in self.opened and _ACTION[action] != "open_app":
                ctx.pinned[name] = self.opened[name]
        return ready(*({"action":_ACTION[action], "app":name} for name in names))


def close_except(text,ctx,aliases):
    import os
    from .actions import apps
    keep = set()
    for name in re.split(r"(?:,\s*(?:and )?|\s+and\s+)",text):
        matches = aliases.get(name,[])
        if len(matches)!=1:
            return unsure()
        keep.add(matches[0])
    visible = apps.targets_for(apps._registry())
    if not all(visible.get(name) for name in keep):
        return Decision("clarify",message="Open the apps you want to keep first.")
    targets = {}
    for name,windows in visible.items():
        if name in keep or not windows or any(t.pid==os.getpid() for t in windows):
            continue
        if len(windows)!=1:
            return Decision("clarify",message=f"Multiple {name} windows. Name the apps to close.")
        targets[name] = windows[0]
    if not 1 <= len(targets) <= 20:
        return Decision("clarify",message="Name the apps to close. No windows closed.")
    ctx.pinned.update(targets)
    return ready(*({"action":"close_app","app":name} for name in targets))
