"""Convert a whole utterance to an inert plan. No desktop or HTTP calls here."""
import re

from .contracts import Decision

_VERBS = {
    "open": "open_app", "launch": "open_app", "start": "open_app",
    "switch to": "focus", "focus": "focus", "minimize": "minimize",
    "maximize": "maximize", "close": "close_app",
}
_WINDOW_PHRASES = {
    **{verb: verb for verb in _VERBS},
    "open up": "open", "bring up": "open", "pull up": "open", "fire up": "open",
    "hide": "minimize", "minimise": "minimize", "maximise": "maximize",
    "switch over to": "switch to", "focus on": "focus", "bring to front": "focus",
    "load": "open", "load up": "open", "boot up": "open", "start up": "open",
    "run": "open", "pop open": "open", "get me": "open",
    "quit": "close", "exit": "close", "close down": "close", "shut down the app": "close",
    "go back to": "focus", "bring back": "focus", "return to": "focus",
    "open the app": "open", "start the app": "open", "open the game": "open",
    "play the game": "open", "play game": "open", "go to": "focus",
    "bring me to": "focus", "get back to": "focus", "get rid of": "close",
    "minimize the window for": "minimize", "maximize the window for": "maximize",
}
_WINDOW_PREFIX = re.compile(
    r"^(" + "|".join(sorted(_WINDOW_PHRASES, key=len, reverse=True)) + r")\s+", re.I)
_NEGATION = re.compile(r"\b(?:no|not|never|don['’]?t|won['’]?t|can['’]?t|without|avoid|cancel|except)\b", re.I)
_SEPARATOR = re.compile(
    r"(?:(?:[,;]\s*|[.!?]\s+)(?:and\s+)?(?:(?:then|after that|next up|also|followed by)[,\s]+)?"
    r"|\s+(?:and(?:\s+(?:then|after that|also))?|then|after that|followed by|as well as|also|&)[,\s]+)", re.I)
_POLITE = re.compile(r"^(?:(?:please|could you|can you|would you|will you|kindly|go ahead and|"
                     r"i want you to|i need you to|i['’]d like you to|i want to|i['’]d like to|i wanna|"
                     r"first|and then|then|after that|also)[,\s]+)+", re.I)
_MUSIC = re.compile(r"^(?:(?:i want to|i wanna|i['’]d like to|let['’]s)\s+)?"
                    r"(?:play|put on|listen to|hear)\s+", re.I)
_NEXT = re.compile(r"(?:play|put on|listen to|watch|delete|set|type|press|turn|mute|unmute|find|shuffle (?:my )?liked? songs|"
                   r"lower|raise|pause|resume|search|click|scroll|google|volume|brightness|visit|do|don't)\b", re.I)
_LITERAL = re.compile(r"(?:type|dictate|enter text|search(?: the web)?(?: for)?|google)\s+", re.I)
_SPOKEN = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
           "fourteen fifteen sixteen seventeen eighteen nineteen").split()
_NUMBERS = {word: i for i, word in enumerate(_SPOKEN)}
for _index, _word in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2):
    _NUMBERS[_word] = _index * 10
    for _unit in range(1, 10):
        _NUMBERS[_word + " " + _SPOKEN[_unit]] = _index * 10 + _unit
_NUMBERS["one hundred"] = 100


def _names(text, aliases):
    """Recover dropped commas only if the whole list has one exact segmentation."""
    key = " ".join(text.casefold().rstrip(".!?").split())
    if key in aliases:
        return [key]
    key = re.sub(r"^(?:the |my )?(?:application|app|game) ", "", key)
    key = re.sub(r" (?:please|for me|right now|on my (?:pc|computer))$", "", key)
    if key in aliases:
        return [key]
    short = re.sub(r"^(?:the|my) ", "", key)
    if short in aliases:
        return [short]
    tokens = key.split()
    if not 2 <= len(tokens) <= 20 or _NEGATION.search(key):
        return []
    paths = {len(tokens): [()]}
    for i in reversed(range(len(tokens))):
        choices = []
        for j in range(i+1, len(tokens)+1):
            name = " ".join(tokens[i:j])
            if name in aliases:
                choices.extend((name, *tail) for tail in paths[j])
        paths[i] = choices[:2]
    return list(paths[0][0]) if len(paths[0]) == 1 else []


def _phrases(text, aliases=None):
    """Carry a window verb across exact app names until another command starts."""
    verb = None
    clauses = list(_split(text, aliases))
    for clause in clauses:
        match = _WINDOW_PREFIX.match(clause)
        if match:
            verb = _WINDOW_PHRASES[match[1].casefold()]
        target = clause[match.end():] if match else clause
        names = _names(target, aliases) if verb and aliases else []
        if names:
            for i, name in enumerate(names):
                if match and not i and len(names) == len(clauses) == 1:
                    yield clause[:match.end()] + name, False
                else:
                    yield verb + " " + name, not match or i > 0
        else:
            yield clause, False
            if not match and (_NEXT.match(clause) or _LITERAL.match(clause)):
                verb = None


def group_launches(steps, phrases):
    """Batch only app lists. Explicit sequential commands keep their order."""
    result = []
    for step, (_, inherited) in zip(steps, phrases, strict=True):
        if (inherited and step["action"] == "open_app" and result
                and result[-1]["action"] in ("open_app", "launch_group")):
            if result[-1]["action"] == "open_app":
                if result[-1]["app"] == step["app"]:
                    continue
                result[-1] = _step("launch_group", apps=[result[-1]["app"]])
            if step["app"] not in result[-1]["apps"]:
                result[-1]["apps"].append(step["app"])
        else:
            result.append(step)
    return result


def unknown_target(text, aliases):
    """Look for missing app slots before fuzzy or model-based resolution."""
    if not text or len(text) > 1000:
        return
    previous = False
    try:
        for clause in _split(text, aliases):
            if _LITERAL.match(clause) or _NEGATION.search(clause):
                previous = False
                continue
            prefix = _WINDOW_PREFIX.match(clause)
            if prefix:
                name = clause[prefix.end():]
            elif clause.lower().startswith("play "):
                # A missing pause can leave "open New App" inside the song.
                embedded = re.search(r"\s+(?:open|launch|start|close|quit|minimize|maximize) (.+)$", clause, re.I)
                if embedded and not re.search(r'["“”]', clause):
                    return embedded[1].casefold()
                previous = False
                continue
            elif previous and not _NEXT.match(clause):
                name = clause
            else:
                previous = False
                continue
            previous = True
            name = name.strip().casefold().rstrip(".!?")
            if (name not in ("it", "this", "this window", "active window", "current window", "new tab")
                    and not re.search(r"https?://|\.\w{2,}$", name) and not _names(name, aliases)):
                return name
    except ValueError:
        return


def _play_boundary(text, aliases):
    """Find a command after playback without splitting ordinary song titles."""
    quoted = re.match(r"""play\s+(?:some |the song |the track )?(?:"[^"]*"|“[^”]*”|'[^']*')""", text, re.I)
    if not quoted and re.match(r"""play\s+(?:some |the song |the track )?["“']""", text, re.I):
        raise ValueError("Please close the quotation marks.")
    start = quoted.end() if quoted else 5
    for sep in re.finditer(_SEPARATOR.pattern + r"|\s+(?=" + _WINDOW_PREFIX.pattern[1:] + ")",
                           text[start:], re.I):
        left, right = start + sep.start(), start + sep.end()
        rest = _POLITE.sub("", text[right:])
        if not sep[0].strip():
            # Whisper may omit the pause in "play Drake close Discord".
            prefix = _WINDOW_PREFIX.match(rest)
            if not prefix:
                continue
            name = _SEPARATOR.split(rest[prefix.end():], maxsplit=1)[0]
            if not aliases or not _names(name, aliases):
                continue
        elif not (_WINDOW_PREFIX.match(rest) or _NEXT.match(rest) or _MUSIC.match(rest)
                  or re.match(r"(?:get|bring) .+? (?:running|started|open|to the front|up)\b", rest, re.I)
                  or re.search(r"\b(?:then|after that|followed by)\b", sep[0], re.I)):
            continue
        # Never detach a negation or uncertainty from the verb it modifies.
        tail = text[start:left]
        if not sep[0].strip() and (_NEGATION.search(tail) or re.search(r"\b(?:or|maybe|unless|if|instead)\b",tail,re.I)):
            raise ValueError("Separate the song and command with 'then' or quote the title.")
        if re.search(r"\b(?:or|maybe|unless|except|instead|without|if|never|avoid|not|don['’]?t|cancel|no)"
                     r"(?:\s+(?:you|please|also|ever|just|actually|really|even|go ahead and))*\s*$", tail, re.I):
            raise ValueError("Name the actions you want without alternatives.")
        return left, right


def _split(text, aliases=None):
    """Only an explicit closing quote can end dictation/search before another step."""
    while text:
        text = _POLITE.sub("", text.strip())
        text = _MUSIC.sub("play ", text, count=1)
        text = re.sub(r"^get (.+?) (?:running|started|open)(?=$|[,.!?;]|\s+(?:and|then)\b)",
                      r"open \1", text, count=1, flags=re.I)
        text = re.sub(r"^bring (.+?) up(?=$|[,.!?;]|\s+(?:and|then)\b)",
                      r"open \1", text, count=1, flags=re.I)
        text = re.sub(r"^bring (.+?) (?:to the front|to front)(?=$|[,.!?;]|\s+(?:and|then)\b)",
                      r"focus \1", text, count=1, flags=re.I)
        if re.match(r"play\s+", text, re.I) and not _WINDOW_PREFIX.match(text):
            boundary = _play_boundary(text, aliases)
            if not boundary:
                yield text
                return
            left, right = boundary
            yield text[:left]
            text = text[right:]
            continue
        literal = _LITERAL.match(text)
        if literal:
            value = text[literal.end():]
            if value[:1] not in ('"', "“", "'"):
                yield text
                return
            end = value.find({"“": "”"}.get(value[0], value[0]), 1)
            if end < 0:
                raise ValueError("Please close the quotation marks.")
            boundary = literal.end() + end + 1
            if text[boundary:] in ("", ".", "!", "?"):
                yield text[:boundary]
                return
            match = _SEPARATOR.match(text, boundary)
            if not match:
                raise ValueError("Separate commands with ‘then’.")
        else:
            # Keep query parameters and commas in URLs intact.
            protected = re.match(
                r"(?:(?:open|visit|go to) https?://\S+|"
                r"move(?: the)?(?: mouse| cursor)?(?: to)? -?\d+,\s*-?\d+)", text, re.I)
            offset = protected.end() if protected else 0
            app = _WINDOW_PREFIX.match(text)
            if app and aliases and not protected:
                # Keep registered names such as "Snip and Sketch" intact.
                tail = text[app.end():].casefold()
                length = max((len(n) for n in aliases if tail.startswith(n) and
                              (len(n) == len(tail) or tail[len(n)] in " ,;.!?")), default=0)
                if length:
                    offset = app.end() + length
                    rest = text[offset:]
                    if rest.startswith(" ") and (_WINDOW_PREFIX.match(rest.lstrip()) or _NEXT.match(rest.lstrip())):
                        yield text[:offset]
                        text = rest.lstrip()
                        continue
            match = _SEPARATOR.search(text, offset)
        if match is None:
            yield text
            return
        yield text[:match.start()]
        text = text[match.end():]
        if not text.strip():
            raise ValueError("Missing next step.")


def _step(action, **kwargs):
    return {"action": action, **kwargs}


def app_command(clause,ctx):
    cmd = " ".join(clause.casefold().split()).rstrip(".!?")
    if _NEGATION.search(cmd):
        return
    liked = re.fullmatch(r"(play|shuffle) (?:my )?liked? songs(?: on spotify)?(?: (and shuffle(?: them)?|on shuffle))?",cmd)
    if liked:
        return _step("liked_songs",shuffle=liked[1]=="shuffle" or bool(liked[2]))
    mic = re.fullmatch(r"(mute|unmute) (?:my |the )?(?:(discord)(?:['’]s)? )?(?:mic|microphone|me|myself)(?: (?:in|on) (discord))?",cmd)
    if mic:
        if mic[2] or mic[3] or ctx.active and ctx.active.app=="discord":
            return _step("discord_mic",enabled=mic[1]=="unmute")
        return Decision("clarify",message="Specify Discord or select its window first.")
    tab = re.fullmatch(r"(?:find|show|switch to|go to|select|take me to|bring me to|jump to) (?:me )?(?:the |my )?(?:firefox )?tab (?:where i was (?:watching|reading|using) |(?:with|for|containing|called|named) )?(.+?)(?: in firefox)?",cmd)
    if not tab:
        tab = re.fullmatch(r"(?:find|show|switch to|go to|select|take me to|bring me to|jump to) (?:the |my )?(.+?) (?:firefox )?tab(?: in firefox)?",cmd)
    if tab and tab[1] not in ("next","previous","new","current","last","first"):
        return _step("find_tab",query=tab[1])
    download = re.fullmatch(r"(open|show|find|reveal) (?:my |the )?(?:most recently downloaded file|(?:newest|latest|last|most recent) file in (?:my |the )?downloads(?: folder)?|last download|latest download|newest download|latest downloaded file|most recent download)(?: in (?:file )?explorer)?",cmd)
    if download:
        return _step("latest_download",open=download[1]=="open" and not cmd.endswith("explorer"))


def _local(clause, aliases, ctx, previous):
    special = app_command(clause,ctx)
    if special:
        return special
    if re.fullmatch(r"(?:play|resume) (?:some music|music|spotify|music on spotify|some music on spotify)[.!?]*",clause,re.I):
        return _step("spotify_resume")
    spotify = re.fullmatch(r"search (?:on )?spotify(?: for)? (.+)", clause, re.I)
    if spotify:
        return _step("spotify_search",query=spotify[1].rstrip(".!?"))
    youtube = re.fullmatch(r"search (?:on )?youtube(?: for)? (.+)", clause, re.I)
    if youtube:
        return _step("youtube_search", query=youtube[1].rstrip(".!?"))
    literal = _LITERAL.match(clause)
    if literal:
        value = clause[literal.end():]
        if value.startswith(('"', "'", "“")):
            value = value[1:-1]
        if not value.strip():
            raise ValueError("What text should I use?")
        if literal[0].lower().startswith(("search", "google")):
            return _step("search_web", query=value)
        return _step("type_text", text=value)
    url = re.fullmatch(r"(?:open|visit|go to) (https?://\S+)", clause, re.I)
    if url:
        return _step("open_url", url=url[1])
    cmd = " ".join(clause.casefold().rstrip(".!?").split())
    if _NEGATION.search(cmd):
        return Decision("unsupported", message="No action taken for a negative command.")
    match = re.fullmatch(r"(?:open |close )?(?:a |the )?(new|next|previous|current)?\s*tab", cmd)
    if match:
        if cmd.startswith("close ") and match[1] in (None, "current"):
            return _step("tab", operation="close")
        if not cmd.startswith("close") and match[1] in ("new", "next", "previous"):
            return _step("tab", operation=match[1])
        raise ValueError("Specify new, next, previous or close tab.")
    match = re.fullmatch(r"(open|start|launch|focus|switch to|minimize|maximize|close) (.+)", cmd)
    if match:
        verb, target = match.groups()
        if target in ("it", "this", "this window", "current window", "active window"):
            if previous:
                app = previous
            elif target == "it" and ctx.last and ctx.active and ctx.last != ctx.active:
                raise ValueError("The previous and current windows differ. Name the app.")
            else:
                bound = (ctx.last if target == "it" else None) or ctx.active
                if not bound:
                    raise ValueError("Name the target application.")
                app = bound.app
        else:
            options = aliases.get(target, ())
            if len(options) != 1:
                if not options and verb == "open" and re.fullmatch(r"[\w.-]+\.[a-z]{2,}", target):
                    return _step("open_url", url="https://" + target)
                return Decision("clarify", message="Name one registered app.", options=tuple(options))
            app = options[0]
        return _step(_VERBS[verb], app=app)
    if cmd in ("mute", "unmute", "mute volume", "unmute volume"):
        return _step("mute", enabled=cmd.startswith("mute"))
    if re.fullmatch(r"(?:lower|raise) (?:the )?volume", cmd):
        return _step("adjust_volume", delta=-10 if cmd.startswith("lower") else 10)
    relative = re.fullmatch(r"(?:turn (?:it|(?:the )?volume) (down|up)|"
                            r"make (?:it|(?:the )?volume) (?:a little |a bit )?(quieter|louder)|"
                            r"(?:volume|sound) (up|down))(?: (?:a little|a bit|by (\d{1,2}|[a-z]+(?: [a-z]+)?)(?: ?%| percent)?))?", cmd)
    if relative:
        direction = relative[1] or relative[2] or relative[3]
        raw = relative[4] or "10"
        amount = int(raw) if raw.isdigit() else _NUMBERS.get(raw, 0)
        if not 1 <= amount <= 50:
            raise ValueError("Choose a volume change of 1 to 50 points.")
        return _step("adjust_volume", delta=amount if direction in ("up","louder") else -amount)
    match = re.fullmatch(r"(?:(?:set|turn|put|change|raise|lower|adjust) )?(?:the |my )?"
                         r"(volume|brightness)(?: up| down)?(?: to| at)? (.+?)(?:\s*%| percent)?", cmd)
    if match:
        amount = match[2].replace("-", " ")
        value = int(amount) if re.fullmatch(r"[0-9]{1,3}", amount) else _NUMBERS.get(amount)
        if value is None or not 0 <= value <= 100:
            raise ValueError("Specify a level from 0 to 100.")
        return _step("set_" + match[1], value=value)
    if re.fullmatch(r"(pause|play|resume|toggle|play pause)(?: music| media| playback)?", cmd):
        return _step("media", key="play_pause")
    if cmd in ("next track", "previous track", "next song", "previous song"):
        return _step("media", key=cmd.split()[0])
    match = re.fullmatch(r"(shut down|shutdown|restart|sleep)(?: (?:the |my )?(?:pc|computer))?", cmd)
    if match:
        return _step("power", mode=match[1].replace(" ", ""))
    match = re.fullmatch(r"move(?: the)?(?: mouse| cursor)?(?: to)? (-?\d{1,6})(?:, ?| )(-?\d{1,6})", cmd)
    if match:
        return _step("move", x=int(match[1]), y=int(match[2]))
    match = re.fullmatch(r"(?:(left|right|middle) )?click", cmd)
    if match:
        return _step("click", button=match[1] or "left")
    match = re.fullmatch(r"scroll (up|down)(?: (\d{1,3}))?", cmd)
    if match:
        return _step("scroll", amount=(1 if match[1] == "up" else -1) * int(match[2] or 3))
    match = re.fullmatch(r"(?:press|shortcut) ([a-z+ ]+)", cmd)
    if match:
        keys = re.split(r"[+ ]+", match[1].replace("control", "ctrl"))
        return _step("shortcut", keys=keys)
    return None


def voice_suggestion(text, aliases):
    """Only whole, standalone launch requests. Never alter numbers or dictation."""
    phrase = " ".join(text.casefold().rstrip(".!?").split())
    match = re.fullmatch(r"(?:please )?(?:opens?|launch|start) (.+)", phrase)
    if not match:
        return None
    heard = match[1]
    replacements = {"spot if i": "spotify", "spot i fy": "spotify",
                    "spatifi": "spotify", "spatifia": "spotify",
                    "spot a fly": "spotify", "spotty five": "spotify",
                    "note pad": "notepad", "v s code": "vs code"}
    name = "spotify" if phrase in ("opens 45", "opens forty five", "opens forty-five") else replacements.get(heard)
    if name and heard not in aliases and len(aliases.get(name, [])) == 1:
        return "open " + name


def _paraphrase(clause, aliases, choose, stop):
    # No arbitrary user content goes to the provider. A closed set of intent
    # words plus a placeholder supports paraphrases about one known application.
    words = clause.casefold().rstrip(".!?")
    cues = set("i want need would like to use get me my the a please could can you "
               "bring pull put up back on screen show make visible foreground "
               "hide reduce enlarge expand full size run fire boot start already running "
               "again launch window app switch return focus into front open opens "
               "give take move restore send down away display pop load want see "
               "switching minimize minimise maximise maximize bigger smaller".split())
    for alias in sorted(aliases, key=len, reverse=True):
        if not alias or len(aliases[alias]) != 1:
            continue
        redacted, count = re.subn(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", "<app>", words)
        if count != 1 or not set(redacted.split()) <= (cues | {"<app>"}):
            continue
        if not set(redacted.split()) & {"get", "use", "bring", "pull", "show", "visible", "hide",
                                        "reduce", "enlarge", "expand", "run", "fire", "boot",
                                        "start", "launch", "switch", "return", "focus", "foreground",
                                        "open", "opens", "restore", "display", "pop", "load", "see",
                                        "minimize", "minimise", "maximize", "maximise", "bigger", "smaller"}:
            continue
        choices = {"open_app": "Launch or bring the application to the front",
                   "minimize": "Minimize the window", "maximize": "Maximize the window",
                   "focus": "Switch to the running application"}
        selected = choose(redacted, dict(choices), stop)
        if selected in choices:
            return _step(selected, app=aliases[alias][0])
        break
    return None


def route(text, ctx, aliases, lookup, choose):
    if ctx.stop.is_set():
        return Decision("cancelled", message="Stopped")
    text = text.strip()
    if not text or len(text) > 10000:
        return Decision("unsupported", message="Provide a short command.")
    aliases = aliases() if callable(aliases) else aliases
    steps, previous = [], None
    try:
        if not _NEGATION.search(text):
            routine = lookup(re.sub(r"^run\s+", "", text.rstrip(".!?"), flags=re.I))
            if routine is not None:
                return Decision("ready", plan=routine)
        phrases = list(_phrases(text, aliases))
        for clause, _ in phrases:
            if len(steps) >= 20:
                raise ValueError("Split this into shorter commands.")
            step = _local(clause.strip(), aliases, ctx, previous)
            if isinstance(step, Decision):
                if step.kind != "clarify" or step.options:
                    return step
                alternative = _paraphrase(clause, aliases, choose, ctx.stop) if choose else None
                if not alternative:
                    return step
                step = alternative
            if step is None and choose:
                step = _paraphrase(clause, aliases, choose, ctx.stop)
            if ctx.stop.is_set():
                return Decision("cancelled", message="Stopped")
            if step is None:
                raise ValueError("Please rephrase the unsupported step. No steps ran.")
            if step["action"] in ("open_app", "focus", "maximize", "minimize"):
                previous = step["app"]
            elif step["action"] == "close_app":
                previous = None
            elif previous and step["action"] in ("move", "click", "scroll", "type_text", "shortcut"):
                step["app"] = previous
            steps.append(step)
    except (ValueError, OSError) as exc:
        return Decision("clarify", message=str(exc))
    return Decision("ready", plan={"steps": group_launches(steps, phrases)})
