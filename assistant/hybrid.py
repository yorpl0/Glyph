"""Plan only. A proposed target must come from the utterance and local catalog."""
import re
from rapidfuzz import fuzz, process
from . import commands
from .contracts import Decision

BLOCK = re.compile(r"\b(?:if|unless|or|instead|except|either|maybe|delete|erase|shutdown|restart|"
                   r"remove|install|format|wipe|sleep|type|send|click|press|password|ignore|forget|"
                   r"him|her|them|it|something|that|this)\b|^(?:(?:would|should|could|can|will)\s+(?!you\b)|how|what|why|when|which|where|is|are|does|did|do)\b",re.I)
APP = re.compile(r"(open|launch|start|focus|switch to|minimize|maximize) (.+)",re.I)
MEDIA = re.compile(r"play (?:some )?(?:(?:music|songs|a song|a track|tracks) (?:by|from) )?(.+)",re.I)
ACTIONS = {"open":"open_app","launch":"open_app","start":"open_app","switch to":"focus",
           "focus":"focus","minimize":"minimize","maximize":"maximize"}


def clean(text):
    return " ".join(text.casefold().split()).rstrip(".!?")


def mentioned(text, names):
    return sorted((n for n in names if re.search(r"(?<!\w)"+re.escape(n)+r"(?!\w)", text)),key=len,reverse=True)


def resolve(target, aliases):
    matches = aliases.get(clean(target), [])
    return matches[0] if len(matches) == 1 else None


def fuzzy(target, aliases):
    from collections import defaultdict
    correction = commands.voice_suggestion("open " + target, aliases)
    if correction:
        return resolve(correction[5:], aliases)
    if len(target)<5 or target.isnumeric() or target in aliases:
        return None
    scores = defaultdict(float)
    for name, score, _ in process.extract(target, aliases.keys(), scorer=fuzz.ratio, score_cutoff=69, limit=10):
        for app in aliases[name]:
            scores[app] = max(scores[app], score)
    ranked = sorted(scores, key=scores.get, reverse=True)
    if ranked and scores[ranked[0]] >= 78 and (len(ranked)==1 or scores[ranked[0]]-scores[ranked[1]]>=8):
        return ranked[0]


def model_step(answer, text, aliases):
    if not isinstance(answer,dict) or set(answer) != {"action","target"}:
        return
    action, target = answer["action"], answer["target"]
    if not isinstance(target,str) or not isinstance(action,str) or not 1 <= len(target.strip()) <= 120:
        return
    if not mentioned(clean(text), [clean(target)]) or not clean(target):
        return
    if action in ACTIONS.values():
        app = resolve(target, aliases)
        if app:
            return {"action":action, "app":app}
    if action == "youtube" and not re.search(r"\b(?:youtube|videos?|watch)\b",text,re.I):
        action = "music"
    if action in ("music","youtube") and re.search(
            r"\b(?:music|listen|listening|mood|songs?|youtube|videos?|watch|play|hear|tracks?)\b",text,re.I):
        return {"action":action, "query":target.strip()}


def template(text, aliases, ctx, previous):
    text = commands._WINDOW_PREFIX.sub(lambda m: commands._WINDOW_PHRASES[m[1].casefold()] + " ", text, count=1)
    for pattern, replacement in ((r"^make (.+) bigger$", r"maximize \1"),
                                 (r"^make (.+) smaller$", r"minimize \1")):
        text = re.sub(pattern, replacement, text, flags=re.I)
    local = commands._local(text, aliases, ctx, previous)
    if isinstance(local,dict):
        return local, False
    if commands._NEGATION.search(text) or BLOCK.search(text):
        return None, False
    match = APP.fullmatch(text)
    if match:
        target = fuzzy(clean(match[2]), aliases)
        if target:
            return {"action":ACTIONS[match[1].lower()],"app":target}, True
        return None, False
    match = re.fullmatch(r"(search|play|watch)(?: on)? youtube(?: for)? (.+)|(play|watch) (.+) on youtube",text,re.I)
    if match:
        return {"action":"youtube_search" if (match[1] or "").lower()=="search" else "youtube",
                "query": match[2] or match[4]},False
    match = MEDIA.fullmatch(text)
    if match:
        target = re.sub(r"\s+on spotify$", "",match[1].strip(),flags=re.I)
        if clean(target) in ("some","something","by","music by","a song","the game","a game","songs by"):
            return None, False
        if clean(target) in aliases:
            return None, False
        return {"action":"music","query":target},False
    return None, False


def song_step(text, aliases):
    # Song names are literal data. Words like "don't", "and", and "it" can be
    # part of a title and must not be interpreted as desktop instructions.
    if commands._WINDOW_PREFIX.match(text):
        return None
    song = re.fullmatch(r"(?:please |can you |could you )?play (.+?)(?: on spotify)?", text, re.I)
    if song and not re.search(r"\bon youtube$|^youtube ",song[1],re.I):
        title = re.sub(r"""^(?:the song |the track |song called |song named |some (?=["“']))""","",song[1],flags=re.I)
        quoted = re.fullmatch(r'''["“'](.+?)["”'](?: by (.+))?''', title, re.I)
        if quoted:
            title = quoted[1] + (" by " + quoted[2] if quoted[2] else "")
        elif (re.search(r"\bthen\b|(?:\band|[,;.!?])\s+(?:open|launch|close|play|start|minimize|maximize|delete|set|type|press|turn|run)\b",title,re.I)
              or clean(title) in aliases or re.match(r"^(?:some|something|music|songs|more|another|by|it|him|her|them|a song by|a track by|tracks by)(?: |$)",title,re.I)
              or clean(title) in ("a song","the game","a game")):
            title = ""
        if title.strip() and not re.search(r"\b(?:if|unless|instead|except|either)\b",title,re.I):
            return {"action":"music","query":title.strip()}


def window_candidates(text, aliases):
    """Prefer the longest non-overlapping names, e.g. VS Code before Code."""
    remaining = text
    candidates = {}
    for name in mentioned(text, aliases):
        if len(name) < 2:
            continue
        remaining, count = re.subn(r"(?<!\w)" + re.escape(name) + r"(?!\w)", " ", remaining)
        if count:
            app = resolve(name, aliases)
            if not app:
                return {}
            candidates.setdefault(app, name)
    return {name: app for app, name in sorted(candidates.items(), key=lambda item: text.index(item[1]))}


def window_plan(answer, candidates):
    """Reject partial plans and targets the speaker never named."""
    if not isinstance(answer, dict) or set(answer) != {"steps"}:
        return
    items = answer["steps"]
    if not isinstance(items, list) or len(items) != len(candidates) or not 2 <= len(items) <= 4:
        return
    available = candidates.copy()
    steps = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"action", "target"}:
            return
        name = item["target"]
        if not isinstance(name, str) or name not in available or item["action"] not in ACTIONS.values():
            return
        steps.append({"action":item["action"], "app":available.pop(name)})
    return Decision("ready", {"steps": steps})


def plan(value, ctx, aliases, lookup, model, report, last_music=None, *, game=None, windows=None, steam=None):
    replacement = re.fullmatch(r"(?:actually,?\s+)?play (.+?) instead[.!?]*",value.strip(),re.I)
    if replacement and last_music:
        value = "play " + replacement[1]
    retire = re.fullmatch(r"i (?:don't|don’t|do not) need (.+?) (?:anymore|any more)[.!?]*",value.strip(),re.I)
    if retire and (target := resolve(retire[1], aliases)):
        return Decision("ready", {"steps":[{"action":"close_app", "app":target}]}), ""
    via = re.fullmatch(r"(?:please )?(?:launch|open|start|play) (.+?) (?:via|on|through|using) steam[.!?]*",value.strip(),re.I)
    if via and steam:
        target = resolve(via[1],aliases)
        if not target or not steam(target):
            return Decision("clarify",message="Name one installed Steam game."),""
        return Decision("ready",{"steps":[{"action":"open_app","app":target}]}),""
    direct = commands.route(value, ctx, aliases, lookup, None)
    if direct.kind in ("ready","cancelled") or ctx.stop.is_set():
        return direct,""
    text = " ".join(value.strip().split()).rstrip(".!?")
    if not text or len(text)>1000:
        return direct,""
    if not commands._LITERAL.match(text) and re.search(r"\b(?:then|followed by|as well as|after that)$", text, re.I):
        return Decision("clarify", message="Finish the next command. No steps ran."), ""
    if re.fullmatch(r"play (?:more|another|something else|some more)(?: by (?:him|her|them|the same artist))?", text,re.I):
        if not last_music:
            return Decision("clarify",message="Name an artist first."),""
        return Decision("ready",{"steps":[{"action":"music","query":last_music}]}),""
    try:
        clauses = list(commands._phrases(text, aliases))
    except ValueError:
        return direct,""
    # Handle a single conversational request involving several apps in one
    # constrained call. Explicit sequences stay on the deterministic path.
    words = clean(text)
    if re.search(r"\bside by side\b", words) and len(window_candidates(words, aliases)) >= 2:
        return Decision("clarify", message="Name two windows to position side by side."), ""
    if (windows and model.mode != "Lightweight" and len(text) <= 300
            and not (BLOCK.search(words) or commands._NEGATION.search(words))
            and not re.search(r"\b(?:or|close|quit|exit|play|music|watch|search|google|volume|brightness|"
                              r"dictate|paste|pause|mute|scroll|then|open|launch|run|start|shutdown)\b", words)
            and re.search(r"\b(?:foreground|front|background|away|sight|visible|bigger|smaller|running|"
                          r"minimized|maximized|hidden|full screen)\b", words)):
        candidates = window_candidates(words, aliases)
        if len(candidates) > 4:
            return Decision("clarify", message="Use up to four apps for a suggested window plan."), ""
        if len(candidates) >= 2:
            states = {}
            snapshot = {}
            for name, app in candidates.items():
                targets = windows(app)
                if len(targets) == 1:
                    snapshot[app] = targets[0]
                elif ctx.active and ctx.active in targets:
                    snapshot[app] = ctx.active
                states[name] = ("focused" if ctx.active and ctx.active in targets else
                                "running" if targets else "no visible window")
            report("interpreting","Qwen · Planning window actions locally…")
            answer = model.propose(text, states, ctx.stop)
            proposed = window_plan(answer, candidates)
            if proposed and not ctx.stop.is_set():
                for step in proposed.plan["steps"]:
                    app = step["app"]
                    if step["action"] != "open_app":
                        if app not in snapshot:
                            return Decision("clarify", message=f"Select one {app} window first. No steps ran."), ""
                        ctx.pinned[app] = snapshot[app]
                return proposed, "Qwen"
            return Decision("clarify", message="Name the action for each app. No steps ran."),""
    if APP.fullmatch(text) and not re.search(r"\b(?:and|then)\b",text,re.I):
        if direct.options:
            return direct,""
        direct.message = "No unique app match. Check the name or refresh apps in settings."
    try:
        if not 1 <= len(clauses) <= 20:
            return direct,""
        steps, previous, review = [], None, ""
        for index, (clause, _) in enumerate(clauses):
            clause = clause.strip()
            if re.match(r"play ", clause, re.I) and not re.search(r'["“”]', clause) and re.search(r"\bor\b", clause, re.I):
                return Decision("clarify", message="Choose one song or quote its full title."), ""
            song = commands.app_command(clause,ctx) or song_step(clause, aliases)
            if isinstance(song,Decision):
                return song,""
            if not song and not commands._LITERAL.match(clause) and (
                    commands._NEGATION.search(clause) or re.search(r"\b(?:if|unless|or|instead|except|either)\b",clause,re.I)):
                return direct,""
            if game and clause.casefold().startswith("play "):
                app = resolve(clause[5:], aliases)
                if app and game(app):
                    clause, song = "open " + clause[5:], None
            step, guessed = (song, False) if song else template(clause, aliases, ctx, previous)
            if (not step and steps and steps[-1]["action"] == "open_app"
                    and not commands._WINDOW_PREFIX.match(clause) and not commands._NEXT.match(clause)
                    and not BLOCK.search(clause) and not commands._LITERAL.match(clause)):
                # An unrecognized list item may be a transcription error. Require
                # review of the entire resolved plan, including the suggested app.
                candidate = fuzzy(clean(clause), aliases)
                if candidate:
                    step, guessed = {"action":"open_app","app":candidate}, True
                    clauses[index] = (clause, True)
            if guessed:
                review = review or "Suggested match"
            if not step:
                words = clean(clause)
                prefix = commands._WINDOW_PREFIX.match(clause)
                if prefix and clean(clause[prefix.end():]) not in ("it","this","this window"):
                    target = clause[prefix.end():].strip()
                    return Decision("clarify", message=f'No unique app match for “{target}”. No steps ran.',
                                    options=tuple(aliases.get(clean(target), ()))),""
                if (BLOCK.search(words) or APP.fullmatch(words) or words.startswith(("play ", "opens "))
                        or not re.search(r"\b(?:open|launch|start|bring|show|put|get|switch|use|run|running|"
                                         r"watch|play|youtube|music|mood|listen|listening|hear|hide|see|"
                                         r"minimize|maximize|larger|smaller|away|pull|load|boot)\b",words)):
                    return direct,""
                names = mentioned(words,aliases)
                if not names and not re.search(r"\b(?:youtube|songs?|mood|listen|music|hear|watch|listening)\b",words):
                    return direct,""
                if ctx.stop.is_set() or model.mode=="Lightweight" or len(clauses)>4 or len(text)>300:
                    return direct,""
                report("interpreting","Qwen · Interpreting locally…")
                step = model_step(model.predict(clause,names[:8],ctx.stop),clause,aliases)
                if not step or ctx.stop.is_set():
                    return direct,""
                review = "Qwen"
            if step["action"] not in (*ACTIONS.values(),"close_app","music","youtube","youtube_search",
                    "liked_songs","find_tab","latest_download","discord_mic","set_volume","adjust_volume","set_brightness","mute","spotify_resume","spotify_search","search_web",
                    "open_url","media","tab","type_text","scroll","shortcut"):
                return direct,""
            if step["action"] in ("youtube","youtube_search","spotify_search","search_web","open_url","media") and index != len(clauses)-1:
                return Decision("clarify",message="Put the search, web or media key step last. Its result cannot be verified."),""
            if previous and step["action"] in ("type_text","scroll","shortcut"):
                step["app"] = previous
            previous = None if step["action"] == "close_app" else step.get("app",previous)
            steps.append(step)
    except ValueError:
        return direct,""
    return Decision("ready", {"steps":commands.group_launches(steps, clauses)}),review
