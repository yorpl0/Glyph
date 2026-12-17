"""One-level conditions. An observation failure must never mean 'false'."""
import stat
from pathlib import Path


def validate_condition(condition):
    if not isinstance(condition, dict):
        raise ValueError("Expected a condition object")
    if condition.get("kind") == "app_running":
        field = "app"
    elif condition.get("kind") == "file_exists":
        field = "path"
    else:
        raise ValueError("Unsupported condition")
    value = condition.get(field)
    if (set(condition) != {"kind", field} or not isinstance(value, str)
            or not value.strip() or "\0" in value):
        raise ValueError(f"Invalid condition {field}")
    if field == "path" and (not Path(value).is_absolute() or value.startswith(("\\\\", "//"))):
        raise ValueError("Choose an absolute local file path")


def _is_file(path):
    try:
        return stat.S_ISREG(Path(path).stat().st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def evaluate(condition, *, running=None, is_file=None):
    validate_condition(condition)
    if condition["kind"] == "app_running":
        if running is None:
            from .actions.apps import ready as running
        state = running(condition["app"])
    else:
        state = (is_file or _is_file)(condition["path"])
    if type(state) is not bool:
        raise ValueError("Could not establish condition")
    return state
