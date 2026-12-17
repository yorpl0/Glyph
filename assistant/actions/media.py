"""Music stays in the installed Spotify client. Video uses YouTube."""
from urllib.parse import urlencode, quote
import re
import os
import time

from . import apps
from .browser import browser
from ..contracts import Result


def videos(query):
    from yt_dlp import YoutubeDL
    with YoutubeDL({"quiet":True, "no_warnings":True, "extract_flat":True,
                    "skip_download":True, "socket_timeout":5, "retries":0,
                    "extractor_retries":0, "cachedir":False}) as yt:
        matches = yt.extract_info("ytsearch6:" + query, download=False)
    return list(dict.fromkeys(item["id"] for item in matches.get("entries", []) if item
                              and re.fullmatch(r"[\w-]{11}", item.get("id",""), re.ASCII)
                              and item.get("live_status") != "is_live"))


def spotify_search(query):
    os.startfile("spotify:search:" + quote(query, safe=""))


def normalized(value):
    return re.sub(r"[^\w]+", "", value.casefold())


def same_artist(a, b):
    return normalized(a.removeprefix("the ")) == normalized(b.removeprefix("the "))


def requested(query):
    title, _, artist = query.casefold().rpartition(" by ")
    return (title, artist) if title else (query.casefold(), "")


def search_control(root, query):
    """Spotify can display a track, album and artist with the very same title."""
    title, artist = requested(query)
    search = " ".join((title,artist)).strip()
    pages = [g for g in root.descendants(control_type="Group")
             if normalized(g.window_text()) == normalized(f"Search for {search} | Spotify")]
    if not pages or not normalized(title):
        return None
    page = pages[0]
    artist_button = None
    for grid in page.descendants(title="Search results"):
        for row in grid.children():
            name = row.window_text().casefold()
            if not same_artist(name, title):
                continue
            buttons = row.descendants(control_type="Button",title="Play")
            if len(buttons)!=1 or not buttons[0].is_enabled():
                continue
            details = [i.window_text().casefold() for i in row.descendants(control_type="DataItem")]
            if "artist" in details and not artist:
                artist_button = buttons[0]
            if normalized(name) != normalized(title):
                continue
            song = next((d for d in details if re.search(r"\b(?:song|track)\s*•",d)),None)
            if song and (not artist or any(same_artist(a.strip(),artist)
                                         for a in song.split("•",1)[1].split(","))):
                return buttons[0]
    for button in page.descendants(control_type="Button"):
        label = button.window_text().casefold()
        if not label.startswith("play ") or not button.is_enabled():
            continue
        track, sep, performer = label[5:].rpartition(" by ")
        if sep and normalized(track)==normalized(title) and (not artist or same_artist(performer,artist)):
            return button
    return artist_button


def playing_matches(current,query):
    if not query:
        return True
    title, artist = requested(query)
    track, _, performers = current.casefold().removeprefix("now playing: ").rpartition(" by ")
    names = [n.strip() for n in performers.split(",")]
    if not artist and any(same_artist(title,n) for n in names):
        return True
    return normalized(track)==normalized(title) and (not artist or any(same_artist(artist,n) for n in names))


def spotify(step, ctx):
    from pywinauto import Desktop
    query = step.get("query", "").strip()
    if ctx.stop.is_set():
        return Result("cancelled","Stopped")
    try:
        if query:
            windows = apps.targets("spotify")
            if len(windows) == 1 and apps.foreground() != windows[0]:
                apps.restore(windows[0], ctx.stop)
            if ctx.stop.is_set():
                return Result("cancelled","Stopped")
            spotify_search(" ".join(requested(query)).strip() if step["action"] == "music" else query)
            if step["action"] == "spotify_search":
                return Result("unverified", f"Sent Spotify search for {query}.")
        elif not apps.targets("spotify"):
            apps.launch("spotify")
    except OSError:
        return Result("failed", "Could not open Spotify. Check the installed desktop app.")
    deadline = time.monotonic()+12
    sent = False
    desktop = Desktop(backend="uia")
    while time.monotonic()<deadline and not ctx.stop.wait(.25):
        windows = apps.targets("spotify")
        if len(windows)!=1:
            continue
        target = windows[0]
        try:
            root = desktop.window(handle=target.hwnd)
            if sent or not query or time.monotonic() > deadline - 2:
                groups = root.descendants(control_type="Group")
                now = [g for g in groups if g.window_text().startswith("Now playing: ")]
                player = [g for g in groups if g.window_text()=="Player controls"]
                if not now or not player:
                    continue
                buttons = player[0].descendants(control_type="Button")
                current = now[0].window_text().casefold()
                if any(b.window_text()=="Pause" for b in buttons) and playing_matches(current,query):
                    return Result("verified", "Spotify · " + now[0].window_text(), target)
                if sent or query:
                    continue
                control = next((b for b in buttons if b.window_text()=="Play"),None)
            else:
                if apps.foreground()!=target:
                    continue
                control = search_control(root,query)
            if control and not ctx.stop.is_set() and target in apps.targets("spotify"):
                sent = True
                control.invoke()
        except Exception:
            # Spotify replaces its accessibility tree during navigation. Never replay an invocation.
            continue
    if ctx.stop.is_set():
        return Result("cancelled","Stopped")
    if sent:
        return Result("unverified","Sent Spotify playback request. Check the player.")
    if query:
        return Result("unverified",f"Sent Spotify search for {query}. Select Play in Spotify.")
    return Result("unverified","Open Spotify and select a track to start playback.")


def play(step, ctx):
    if ctx.stop.is_set():
        return Result("cancelled", "Stopped")
    if step["action"] in ("music","spotify_resume","spotify_search"):
        return spotify(step,ctx)
    query = step["query"]
    kind = step["action"]
    url = "https://www.youtube.com/results?" + urlencode({"search_query":query})
    message = f"Sent YouTube search for {query}."
    if kind != "youtube_search":
        try:
            ids = videos(query)
        except Exception:
            ids = []
        if ctx.stop.is_set():
            return Result("cancelled", "Stopped")
        if ids:
            url = "https://www.youtube.com/watch?v=" + ids[0]
            message = f"Sent {query} to YouTube. Playback not verified."
        else:
            message = f"Could not select a video. Sent a YouTube search for {query}."
    result = browser({"action":"open_url","url":url}, ctx)
    if result.status == "unverified":
        result.message = message
    return result


HANDLERS = dict.fromkeys(("music","spotify_resume","spotify_search","youtube","youtube_search"), play)
