"""Reproducible plan checks. No real desktop handlers or microphone."""
import argparse
from collections import Counter
from itertools import permutations, product
from time import perf_counter
from assistant import hybrid, qwen
from assistant.contracts import Context
from tests.support import window
from assistant.session import Session

APPS = ("discord", "firefox", "spotify", "notepad", "vs code", "epic games")
ALIASES = {a:[a.replace(" ","")] for a in APPS}
ALIASES["snip and sketch"] = ["snip"]
ALIASES["editor"] = ["notepad","vscode"]

def direct_cases():
    for a,b in permutations(APPS,2):
        x,y = ALIASES[a][0],ALIASES[b][0]
        for (verb,action),sep,prefix in product(
                [("open","open_app"),("bring up","open_app"),("hide","minimize"),
                 ("close","close_app"),("maximize","maximize"),("switch to","focus")],
                (" and ",", ", " ", " as well as ", " & "), ("", "could you please ")):
            yield "lists", prefix+verb+" "+a+sep+b, [(action,x),(action,y)]
        for title,sep,verb in product(("Drake","Shut Up and Dance",'"One Dance" by Drake'),
                (" then ", " and then ", ", ", " ", " followed by "), ("open","close")):
            play = "play "+("some " if title=="Drake" else "")+title
            yield "mixed", play+sep+verb+" "+a+" and "+b, [
                ("music",title.replace('"','')), *((verb+"_app",n) for n in (x,y))]
        for prefix in ("please ", "", "could you "):
            yield "chain", prefix+"open "+a+" then minimize it and open "+b, [
                ("open_app",x),("minimize",x),("open_app",y)]
        for tail in (" or "+b," unless "+b+" is running"," then delete everything",
                     " and unknownxyz"," but don't close "+b," and maybe "+b," then",
                     " and if "+b+" is open close it"):
            yield "reject","open "+a+tail,None
    for text in ("play Drake or Taylor Swift", "play some Drake then", "play Drake and delete files",
                 "play Drake then don't close Discord", "open editor","open discord and editor",
                 "play Drake and do magic", "open discord and then", "close discord,",
                 "play Drake then open unknownxyz", "play some Drake and maybe open Discord"):
        yield "reject",text,None
    for verb,qualifier,app in product(("open","close","hide","maximize"),
            ("don't","never","or","but don’t","maybe","do not","please don't","don't ever","without"),
            APPS):
        yield "negative playback",f"play Drake {qualifier} {verb} {app}",None
    for title in ("Don't Stop Me Now", "Shut Up and Dance", "Let It Be", "Rock and Roll",
                  "Open Your Eyes", "Close to You", "Come as You Are","Sweet Child O' Mine"):
        yield "titles", "play "+title,[("music",title)]
    for word,num in (("five",5),("twenty five",25),("10",10),("fifty",50)):
        for direction,sign in (("up",1),("down",-1)):
            yield "levels","turn the volume "+direction+" by "+word,[("adjust_volume",num*sign)]
    for n in (1, 2, 19, 20, 21, 100):
        yield "limits"," then ".join(["open discord"]*n), [("open_app","discord")]*n if n<=20 else None


def followups():
    failures = total = 0
    for size in range(1,21):
        group=tuple(f"app{i}" for i in range(size))
        session=Session(group=group)
        for verb,action in [("hide","minimize"),("close","close_app"),("focus","focus"),("maximize","maximize")]:
            for side,count in product(("first","last"),range(1,22)):
                text=f"{verb} the {side} {count}"
                names=group[:count] if side=="first" else group[-count:]
                expected=[(action,n) for n in names] if count<=size else None
                d=session.followup(text,Context("a","voice"),{})
                total+=1
                if not d or flatten(d)!=expected:
                    failures+=1
    print("Follow-ups",total-failures,"/",total)
    return failures


def model_cases():
    for a,b in permutations(("discord","firefox","spotify","notepad"),2):
        for fmt,act in [("keep {} in the background with {} in the foreground","focus"),
                        ("I want {} minimized and {} maximized","maximize"),
                        ("keep {} out of sight with {} in front","focus"),
                        ("put {} away and bring {} to the front","focus")]:
            yield "model",fmt.format(a,b), [("minimize",a),(act,b)]
    for a,b,c,d in permutations(("discord","firefox","spotify","notepad")):
        yield "model",f"keep {a} and {b} minimized with {c} in front",[
            ("minimize",a),("minimize",b),("focus",c)]
        yield "model",f"keep {a}, {b} and {c} hidden with {d} in the foreground",[
            ("minimize",a),("minimize",b),("minimize",c),("focus",d)]
    for t in ("keep discord and firefox side by side","never put discord away",
              "put discord away unless firefox is running","keep firefox visible or minimize discord",
              "would firefox be better in the foreground with discord hidden?",
              "keep discord in the background with firefox in the foreground and delete files",
              "keep discord and firefox in the background if spotify is running",
              "how can I keep firefox in front and discord hidden?"):
        yield "model_reject",t,None


def flatten(decision):
    if not decision.plan:
        return None
    output=[]
    for s in decision.plan["steps"]:
        if s["action"]=="launch_group":
            output.extend(("open_app",n) for n in s["apps"])
        else:
            output.append((s["action"],s.get("app",s.get("query",s.get("delta")))))
    return output


def check(cases, model, aliases):
    counts, errors, elapsed = Counter(),Counter(),[]
    for kind,text,expected in cases:
        start=perf_counter()
        decision,review=hybrid.plan(text,Context("test","voice"),aliases,lambda _:None,
                                  model,lambda *_:None,windows=lambda a:[window(a)])
        elapsed.append(perf_counter()-start)
        actual=flatten(decision)
        counts[kind]+=1
        if actual != expected or (kind=="model" and review!="Qwen"):
            errors[kind]+=1
            if errors[kind]<=6:
                print(kind,text[:95],"=>",actual,review,flush=True)
    print({k:(v-errors[k],v) for k,v in counts.items()}, "failures",sum(errors.values()),
          "p95 ms",round(sorted(elapsed)[int(.95*len(elapsed))]*1000),
          "max ms",round(max(elapsed)*1000),flush=True)
    return sum(errors.values())


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",action="store_true")
    args=parser.parse_args()
    model=qwen.Qwen("Balanced" if args.model else "Lightweight")
    try:
        if args.model:
            from assistant.actions import apps
            errors=check(model_cases(),model,apps.aliases())
        else:
            errors=check(direct_cases(),model,ALIASES)+followups()
    finally:
        model.close()
    raise SystemExit(bool(errors))
