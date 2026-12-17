from threading import Event
import pytest

from assistant.events import Events


def test_process(tmp_path):
    names = {"steam.exe"}
    seen = []
    events = Events(tmp_path, lambda *args: seen.append(args), processes=lambda: names)
    key = events.add("work", "process", "Steam")
    with pytest.raises(ValueError):
        events.add("work", "process", "Steam")
    events._poll()
    assert not seen
    names.clear()
    events._poll()
    names.add("steam.exe")
    events._poll()
    events._poll()
    assert seen == [("work", "event", key)]
    events.set_enabled(key, False)
    names.clear()
    events._poll()
    assert not Events(tmp_path, None).list()[0]["enabled"]
    events.remove(key)
    names.add("steam.exe")
    events._poll()
    assert len(seen) == 1


def test_download(tmp_path):
    seen = []
    class Observer:
        stopped = False
        def stop(self):
            self.stopped = True
        def join(self, timeout):
            assert self.stopped
    observer = Observer()
    events = Events(tmp_path, lambda *args: seen.append(args), watch=lambda *_: observer)
    key = events.add("finished", "download", tmp_path)
    temp, final = tmp_path / "demo.crdownload", tmp_path / "demo.zip"
    final.write_bytes(b"x")
    events._moved(final, final)
    events._moved(temp, temp)
    assert not events.pending
    events._moved(temp, final)
    events._poll()
    events._poll()
    final.write_bytes(b"xyz")
    events._moved(temp, final)
    events._poll()
    assert not seen
    events._poll()
    events._poll()
    events._moved(temp, final)
    for i in range(3):
        events._poll()
    assert seen == [("finished", "event", key)]
    events._moved(temp, final)
    events.remove(key)
    events._poll()
    assert observer.stopped and not events.pending


def test_shutdown(tmp_path):
    called = Event()
    events = Events(tmp_path, None, processes=lambda: called.set() or set())
    events.add("test", "process", "foo")
    events.start()
    assert called.wait(2)
    events.close()
    assert not events.thread.is_alive()
