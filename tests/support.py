from datetime import datetime, timezone
from threading import Event
from assistant.contracts import Result, Target


def window(app="notepad"):
    return Target(10, 42, app)


def clock():
    return datetime(2026, 12, 12, 12, tzinfo=timezone.utc)


def stop_flag():
    return Event()


def handler(log, target=None):
    def execute(step, ctx):
        log.append(step)
        return Result("verified", step["action"], target)
    return execute
