"""Opt-in manual integration probes. These run real desktop actions, not mocks."""
import sys
import time
from assistant.actions import apps, integrations, layout
from assistant.app import Engine
from assistant.contracts import Context
from assistant.history import Record


class Live:
    def __init__(self):
        self.engine=Engine(self,lambda _:None)
        self.last=None
        self.approved=None

    def approve(self,request,index,summary):
        return summary==self.approved

    def emit(self,*args):
        pass

    def say(self,text):
        record=Record("text",text)
        ctx=Context("live","text",apps.foreground(),self.last,record=record)
        self.engine.process(ctx,text)
        self.last=ctx.last
        print(text,record.plan,record.state,record.message[:140],flush=True)
        return record


def controls(name):
    target,=apps.targets(name)
    root=integrations.root_for(target)
    group=root.descendants(control_type="Button")
    print(name,len(group),flush=True)
    for b in group:
        label=b.window_text().lower()
        if label in ("play","pause","mute","unmute","disconnect","deafen","undeafen") or "shuffle" in label or (label.startswith(("play ","pause ")) and "liked songs" in label):
            try:
                state=b.get_toggle_state()
            except Exception:
                state=None
            print(label,b.is_enabled(),state,flush=True)


def game(live):
    assert not apps.targets("we_were_here") and apps.steam_game("we_were_here")
    live.say("Switch to Steam")
    live.say("Launch We Were Here through Steam")
    windows = apps.targets("we_were_here")
    print("Game window", windows,flush=True)
    if len(windows)==1:
        time.sleep(4)
        if apps.targets("we_were_here")==windows:
            live.approved="close_app: app='we_were_here'"
            live.say("Close We Were Here")


def mic(live):
    if not apps.targets("discord"):
        live.say("open Discord")
        time.sleep(12)
    t,=apps.targets("discord")
    def status():
        root=integrations.root_for(t)
        labels=[b.window_text().casefold() for b in root.descendants(control_type="Button")]
        assert any(l in ("deafen","undeafen") for l in labels)
        assert not any("disconnect" in l or "leave call" in l or "hang up" in l for l in labels)
        return integrations.mic_state(root)[0]
    assert status() is True
    try:
        for phrase in ["Mute my microphone in Discord","mute my Discord mic","mute Discord's microphone","mute me on Discord"]:
            status()
            result=live.say(phrase)
            print("mic enabled",status(),flush=True)
    finally:
        if status() is False:
            live.approved="Unmute your microphone in Discord?"
            live.say("unmute my Discord mic")
        print("Mic restored",status() is True,flush=True)

def playlist(live):
    t,=apps.targets("spotify")
    def player():
        root=integrations.root_for(t)
        groups=root.descendants(control_type="Group")
        panel,=[g for g in groups if g.window_text()=="Player controls"]
        return {b.window_text().lower():b for b in panel.descendants(control_type="Button")},[g.window_text() for g in groups if g.window_text().startswith("Now playing: ")]
    initial,track=player()
    print("Initial controls",list(initial),"has track",bool(track),flush=True)
    assert "enable shuffle" in initial and ("play" in initial or "pause" in initial)
    try:
        live.say("play my liked songs and shuffle them")
        print("playlist action returned",flush=True)
    finally:
        for _ in range(4):
            buttons,now=player()
            print("player",list(buttons),"same track",now==track,flush=True)
            if "disable shuffle" in buttons:
                buttons["disable shuffle"].invoke()
            elif "enable smart shuffle" in buttons:
                buttons["enable smart shuffle"].invoke()
            elif "pause" in buttons and (now!=track or "play" in initial):
                buttons["pause"].invoke()
            else:
                break
            time.sleep(.45)
        if now!=track and "pause" in initial and len(track)==1:
            from assistant.actions import media
            prior=track[0].removeprefix("Now playing: ")
            print("Restore previous track",media.spotify(dict(action="music",query=prior),Context("restore","text")).status)
            buttons,after=player()
            print("same track",after==track,"state",list(buttons))

if __name__=="__main__":
    live=Live()
    try:
        if sys.argv[1]=="mic":
            mic(live)
        elif sys.argv[1]=="playlist":
            playlist(live)
        elif sys.argv[1]=="game":
            game(live)
        elif sys.argv[1]=="controls":
            for n in ("discord","spotify"):
                controls(n)
    finally:
        live.engine.model.close()
