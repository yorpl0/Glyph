"""Jev only receives redacted intent and selects a local choice ID."""
import json
import os
from urllib import request, error

TARGET = "DesktopAssistant/TypeSafe"


def api_key():
    env = os.getenv("TYPESAFE_API_KEY", "").strip()
    if env:
        return env
    try:
        import win32cred
        item = win32cred.CredRead(TARGET, win32cred.CRED_TYPE_GENERIC)
        return item["CredentialBlob"].decode("utf-16-le").strip()
    except (ImportError, OSError, UnicodeError, KeyError):
        return ""
    except Exception:
        # pywintypes.error is not an OSError. A missing credential means local mode.
        return ""


def store_key(key):
    import win32cred
    if key:
        win32cred.CredWrite(dict(Type=win32cred.CRED_TYPE_GENERIC, TargetName=TARGET,
                                UserName="TypeSafe", CredentialBlob=key.encode("utf-16-le"),
                                Persist=win32cred.CRED_PERSIST_LOCAL_MACHINE), 0)
    else:
        win32cred.CredDelete(TARGET, win32cred.CRED_TYPE_GENERIC)


def check_key(key):
    """Verify access via the model catalog without submitting a command."""
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        return "Enter a valid TypeSafe API key."
    try:
        req = request.Request("https://api.typesafe.ai/v1/models",
                              headers={"Authorization": "Bearer " + key})
        with request.build_opener(_NoRedirect).open(req, timeout=6) as response:
            models = json.loads(response.read(262144))["models"]
        if not any(m["name"] == os.getenv("JEV_MODEL", "jev-latest") for m in models):
            return "The configured JEV model is unavailable for this key."
    except error.HTTPError as exc:
        return f"TypeSafe rejected the check (HTTP {exc.code}). Check your key and account."
    except (OSError, ValueError, TypeError, KeyError):
        return "Could not verify TypeSafe access. Check your connection."
    return ""


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _post(body, key):
    req = request.Request(
        "https://api.typesafe.ai/v1/systemone",
        data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    with request.build_opener(_NoRedirect).open(req, timeout=5) as response:
        if response.status != 200:
            raise ValueError("Decision unavailable")
        return json.loads(response.read(65536))


def _probability(value):
    return type(value) in (float, int) and 0 <= value <= 1


def choose(redacted_text, choices, stop, *, post=None):
    key = api_key()
    if not key or stop.is_set() or not choices or not redacted_text:
        return "clarify"
    criteria = dict(choices, clarify="Ambiguous request", unsupported="Unsupported request")
    body = {
        "model": os.getenv("JEV_MODEL", "jev-latest"),
        "state": {"command": redacted_text},
        "questions": {"intent": {
            "type": "choice",
            "instructions": ("Select exactly one matching action. Choose clarify if uncertain "
                             "and unsupported for negation or multiple requests."),
            "criteria": criteria,
        }},
    }
    try:
        confidence = float(os.getenv("JEV_MIN_CONFIDENCE", "0.85"))
        margin = float(os.getenv("JEV_MIN_MARGIN", "0.20"))
        if not _probability(confidence) or not _probability(margin):
            return "clarify"
        answer = (post or _post)(body, key)["answers"]["intent"]
        selected = answer["choice"]
        probs = answer["probabilities"]
        if (stop.is_set() or answer["type"] != "choice" or selected not in criteria
                or not _probability(answer["confidence"]) or answer["confidence"] < confidence
                or not isinstance(probs, dict) or probs.keys() != criteria.keys()
                or not all(_probability(p) for p in probs.values())
                or abs(sum(probs.values()) - 1) > 0.02):
            return "clarify"
        runner_up = max(v for k, v in probs.items() if k != selected)
        if probs[selected] - runner_up <= margin:
            return "clarify"
        return selected
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return "clarify"
