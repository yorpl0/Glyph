"""Score a small template prototype and recorded Qwen plans without dispatch."""
import json
import re
from pathlib import Path
from assistant import commands
from assistant.contracts import Context

ROOT = Path(__file__).resolve().parent
NAMES = ("Spotify", "Steam", "Epic Games Launcher", "Deadlock", "Discord",
         "Notepad", "Calculator", "Chrome", "Paint")
ALIASES = {name.lower(): [name] for name in NAMES}
ALIASES.update({"epic games": ["Epic Games Launcher"], "dead lock": ["Deadlock"]})


def templates(text):
    if commands._NEGATION.search(text):
        return []
    match = re.fullmatch(r"(?:play (?:some|music by)|(?:I'd like to )?listen to(?: some)?) (.+)", text, re.I)
    if match and not re.search(r"\b(?:him|her|them|it|and|then|if|or|instead)\b", match[1], re.I):
        return ["music:" + match[1]]
    match = re.fullmatch("search youtube for (.+)", text, re.I)
    if match:
        return ["youtube:" + match[1]]
    for pattern, replacement in [(r"^bring up ", "open "), (r"^hide ", "minimize "),
                                 (r"^make (.+) bigger$", r"maximize \1")]:
        text = re.sub(pattern, replacement, text, flags=re.I)
    decision = commands.route(text, Context("dry", "text"), ALIASES,
                              lambda _: None, lambda *_: "clarify")
    if decision.kind != "ready":
        return []
    labels = {"open_app": "open", "set_volume": "volume"}
    return [labels.get(step["action"], step["action"]) + ":" +
            str(step.get("app", step.get("value", ""))) for step in decision.plan["steps"]]


if __name__ == "__main__":
    for file in ["qwen-direct.json", "qwen-paraphrases.json"]:
        rows = json.loads((ROOT / file).read_text())
        for actionable in (True, False):
            cases = [(templates(s) == e, ok) for s, e, _, ok, _ in rows if bool(e) == actionable]
            print(file, "commands" if actionable else "abstentions", len(cases),
                  "templates / Qwen correct", *map(sum, zip(*cases)))
