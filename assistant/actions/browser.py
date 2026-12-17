"""Open URLs using Windows URL associations. Tab commands require foreground checks."""
import os
from urllib.parse import urlencode, urlsplit

from .input import shortcut
from ..contracts import Result


def valid_url(url):
    if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 or c in '\\<>"' for c in url):
        return False
    try:
        parts = urlsplit(url)
        return bool(parts.scheme.lower() in ("http", "https") and parts.hostname
                    and parts.username is None and parts.port != 0 and not parts.netloc.endswith(":"))
    except ValueError:
        return False


def browser(step, ctx):
    if ctx.stop.is_set():
        return Result("cancelled", "Stopped")
    if step["action"] == "tab":
        if not ctx.active or ctx.active.app not in ("chrome", "edge", "firefox", "brave"):
            return Result("failed", "Select a supported browser first")
        keys = {"new": ["ctrl", "t"], "close": ["ctrl", "w"],
                "next": ["ctrl", "tab"], "previous": ["ctrl", "shift", "tab"]}
        return shortcut(keys[step["operation"]], ctx.active, ctx.stop)
    if step["action"] == "search_web":
        url = "https://www.google.com/search?" + urlencode({"q": step["query"]})
    else:
        url = step["url"]
    if not valid_url(url):
        return Result("failed", "Expected an HTTP(S) URL")
    os.startfile(url)
    return Result("unverified", "Sent to the default browser. Navigation not verified.")


HANDLERS = dict.fromkeys(("open_url", "search_web", "tab"), browser)
