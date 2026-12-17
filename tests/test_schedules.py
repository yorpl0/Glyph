from datetime import datetime, timezone, timedelta

import pytest

from assistant.schedules import resolve, Schedules


def test_utc():
    now = datetime.now(timezone.utc)
    assert resolve("in 2 hours", now) == now + timedelta(hours=2)
    assert resolve("5m", now) == now + timedelta(minutes=5)
    assert resolve("2028-01-01T00:00+05:30").hour == 18
    assert resolve("2029-12-12 03:45").astimezone().hour == 3
    for x in ("0m", "2027-02-29", "no", "-1h"):
        with pytest.raises(ValueError):
            resolve(x)


def test_due_restart_and_missed(tmp_path):
    now = datetime.now(timezone.utc)
    seen = []
    def submit(*args):
        seen.append(args)
        if args[0] == "uncertain":
            raise RuntimeError()
        return args[0] != "missing"
    a = Schedules(tmp_path, submit)
    a.remove(a.add("deleted", now))
    a.add("expired", now - timedelta(seconds=61))
    a.add("run", now)
    a.add("missing", now)
    a.add("uncertain", now)
    a.add("future", now + timedelta(minutes=20))
    a = Schedules(tmp_path, submit)
    assert [j["status"] for j in a.tick(now)] == ["missed", "submitted", "skipped", "uncertain"]
    assert a.tick(now) == []
    a = Schedules(tmp_path, submit)
    assert a.tick(now) == []
    a.close()
    assert not a.tick(now + timedelta(minutes=20))
    assert [row[0] for row in seen] == ["run", "missing", "uncertain"]
