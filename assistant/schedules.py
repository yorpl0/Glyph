"""One-shot commands. Claim a job durably before submitting to the application."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from uuid import uuid4

from .routines import read_json, write_json


def resolve(when, now=None):
    """Return a UTC datetime. A naive timestamp is interpreted in local time."""
    now = now or datetime.now(timezone.utc)
    if isinstance(when, str):
        match = re.fullmatch(r"(?:in\s+)?(\d+)\s*(s(?:econds?)?|m(?:inutes?)?|h(?:ours?)?)",
                             when.strip(), re.I)
        if match:
            count, unit = match.groups()
            seconds = int(count) * {"s": 1, "m": 60, "h": 3600}[unit[0].lower()]
            if not 0 < seconds <= 366 * 86400:
                raise ValueError("Choose a delay between one second and one year")
            when = now + timedelta(seconds=seconds)
        else:
            when = datetime.fromisoformat(when.strip())
    if not isinstance(when, datetime):
        raise ValueError("Expected an ISO local timestamp or delay such as 15m")
    result = when.astimezone(timezone.utc)
    if when.tzinfo is None and result.astimezone().replace(tzinfo=None) != when:
        raise ValueError("Local timestamp does not exist")
    return result


class Schedules:
    """All methods run on the same application timer thread. submit only enqueues."""
    def __init__(self, data_dir, submit, grace=60):
        self.path = Path(data_dir) / "schedules.json"
        self.submit = submit
        self.grace = grace
        self.jobs = read_json(self.path, "schedules", [])
        for job in self.jobs:
            if (not isinstance(job, dict) or not all(isinstance(job.get(k), str)
                    for k in ("id", "name", "due", "status"))
                    or datetime.fromisoformat(job["due"]).tzinfo is None):
                raise ValueError("Invalid schedules.json")
        self.closed = False

    def _save(self, jobs):
        write_json(self.path, "schedules", jobs)
        self.jobs = jobs

    def add(self, name, when):
        if not name.strip():
            raise ValueError("A routine name is required")
        job = dict(id=uuid4().hex, name=name, due=resolve(when).isoformat(), status="pending")
        self._save([*self.jobs, job])
        return job["id"]

    def list(self):
        return deepcopy(self.jobs)

    def remove(self, id):
        self._save([j for j in self.jobs if j["id"] != id])

    def tick(self, now_utc=None):
        now = now_utc or datetime.now(timezone.utc)
        changed = []
        for job in self.jobs:
            if self.closed or job["status"] != "pending":
                continue
            delay = (now - datetime.fromisoformat(job["due"])).total_seconds()
            if delay < 0:
                continue
            expired = delay > self.grace
            job["status"] = "missed" if expired else "uncertain"
            self._save(self.jobs)
            if not expired:
                try:
                    ok = self.submit(job["name"], "schedule", job["id"])
                except Exception:
                    pass  # Durable uncertain status prevents an accidental replay.
                else:
                    job["status"] = "submitted" if ok else "skipped"
                    self._save(self.jobs)
            changed.append(job.copy())
        return changed

    def close(self):
        self.closed = True
