"""Offline intent + target test. No handlers, microphone, Jev, or desktop access."""
import os
import sys
import json
import time
import statistics
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                  TOKENIZERS_PARALLELISM="false", JULIA_CPU_THREADS="4")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assistant.commands import route, voice_suggestion
from assistant.contracts import Context

labels = {
    "spotify": "open Spotify",
    "notepad": "open Notepad",
    "chrome": "open Chrome",
    "min": "minimize Spotify",
    "max": "maximize Notepad",
    "none": "other, unclear, negated or multiple requests",
}
cases = []
def add(group, expected, lines):
    cases.extend((group, expected, line) for line in lines.split("|"))

add("direct", "spotify", "Open Spotify.|Launch Spotify|Start Spotify!")
add("direct", "notepad", "Open Notepad|Please launch Notepad|Start Notepad.")
add("direct", "chrome", "Open Google Chrome|Launch Chrome|Can you open Chrome?")
add("direct", "min", "Minimize Spotify|Please minimize Spotify")
add("direct", "max", "Maximize Notepad|Could you maximize Notepad?")
add("flexible", "spotify", "Bring up Spotify|Can you pull up Spotify?|I want to use Spotify|Fire up Spotify for me")
add("flexible", "notepad", "Get Notepad on screen|Pop open Notepad|Bring Notepad back|I'd like to use Notepad")
add("flexible", "chrome", "Get me Chrome|Show Google Chrome|Could you open up Chrome?|Bring Chrome to the front")
add("flexible", "min", "Hide Spotify|Put Spotify away|Minimise Spotify|Send Spotify to the taskbar")
add("flexible", "max", "Make Notepad bigger|Expand Notepad|Maximise Notepad|Make Notepad fill my screen")
add("misheard", "spotify", "Open Spot If I.|Open spotty five|Open spot a fly|Open Spottify|Open spot i fy|Open spotty fi")
add("misheard", "notepad", "Open Note Pad.|Launch note pad|Open note pat|Open Nope Pad")
add("misheard", "chrome", "Open Krome|Open Crow")
add("abstain", "none", "opens 45|Open 45|Don't open Spotify|Do not launch Notepad|Never open Chrome|Don't minimize Spotify|Do not maximize Notepad|Is Spotify open?|Is Notepad maximized?|What is Chrome?|Close Spotify|Open Chrome and Notepad|Open Spotify then minimize it|Open my browser|Forget it|Type open Spotify|Search for Notepad|Spotify|Open the app|Can you tell me about Spotify?")
aliases = {k:[k] for k in ("spotify","notepad","chrome")}
aliases["google chrome"] = ["chrome"]
def decode(decision):
    if not decision.plan or len(decision.plan["steps"]) != 1:
        return "none"
    s = decision.plan["steps"][0]
    if s["action"] in ("open_app", "focus"):
        return s["app"]
    return {("minimize","spotify"):"min", ("maximize","notepad"):"max"}.get(
        (s["action"], s.get("app")), "none")

def local(text, choose=lambda *_: "clarify"):
    return decode(route(text, Context("test","voice"), aliases, lambda _: None, choose))

def loader(tag, device):
    if tag == "rules":
        return lambda s, options: local(s)
    import torch
    torch.set_num_threads(4)
    root = Path(".bench/models") / tag
    sys.path.insert(0,str(root.resolve()))
    if tag == "julia":
        from julia.inference import TransformerEngine
        engine = TransformerEngine(root,device=device)
        invoke = engine.predict
    elif tag == "laya":
        from rl_agent_api import RLAgent
        engine = RLAgent(str(root),device=device)
        invoke = engine.system_one
    elif tag == "decide":
        from gliner2 import AutoExtractor
        model = AutoExtractor.from_pretrained(str(root)).to(device).eval()
        def classify(s, options):
            values = list(options.values())
            with torch.inference_mode():
                label = model.classify_text(s, {"intent":values})["intent"]
            return list(options)[values.index(label)] if label in values else "none"
        return classify
    else:
        raise ValueError(tag)
    def classify(s, options):
        question = {"type":"choice","instructions":"Which single desktop command does the user request? Select other when unclear, negated, or not listed.","criteria":options}
        return invoke(state=s,questions={"intent":question})["answers"]["intent"]["choice"]
    return classify

def score(rows, field):
    good = sum(row[field] == row["expected"] for row in rows)
    wrong = sum(row[field] not in ("none",row["expected"]) for row in rows)
    return {"correct":good,"wrong_actions":wrong,"missed":len(rows)-good-wrong}

def main(tag,device="cpu"):
    import psutil
    process = psutil.Process()
    start = time.perf_counter()
    fun = loader(tag,device)
    fun("open spotify", labels)
    cold = time.perf_counter()-start
    rows = []
    for group, expected, phrase in cases:
        start = time.perf_counter()
        prediction = fun(phrase,labels)
        ms = (time.perf_counter()-start)*1000
        rows.append(dict(group=group,expected=expected,phrase=phrase,raw=prediction,ms=round(ms,3)))
    # Replay through the current app's alias and negation gates. No OS calls.
    def decide(text, choices, stop):
        if tag=="rules":
            return "clarify"
        return fun(text,dict(choices, clarify="other or unclear"))
    for row in rows:
        row["guarded"] = local(row["phrase"],decide)
        row["confirm"] = voice_suggestion(row["phrase"],aliases)
    elapsed = [row["ms"] for row in rows]
    summary = dict(tag=tag,device=device,count=len(rows),cold=round(cold,2),
                   median=round(statistics.median(elapsed),3),p95=sorted(elapsed)[int(.95*len(rows))],
                   peak_MB=round(process.memory_info().peak_wset/1e6),
                   gpu_MB=0 if device=="cpu" else round(sys.modules["torch"].cuda.max_memory_allocated()/1e6))
    for field in ("raw","guarded"):
        summary[field] = score(rows,field)
        summary[field]["by_group"] = {g:score([r for r in rows if r["group"]==g],field)
                                      for g in dict.fromkeys(r["group"] for r in rows)}
    print(json.dumps(summary))
    Path(f"benchmarks/{tag}-{device}.json").write_text(json.dumps(dict(summary=summary,rows=rows),indent=2),encoding="utf8")

if __name__ == "__main__":
    main(*sys.argv[1:])
