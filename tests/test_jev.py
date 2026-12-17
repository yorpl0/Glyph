from threading import Event
from urllib.error import HTTPError

import pytest
from assistant.jev import choose


@pytest.fixture(autouse=True)
def config(monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-key")
    monkeypatch.delenv("JEV_MIN_MARGIN", raising=False)
    monkeypatch.delenv("JEV_MIN_CONFIDENCE", raising=False)


def call(post, stop=None):
    return choose("bring up <app>", {"open_app":"Launch it"}, stop or Event(), post=post)


def answer(**updates):
    value = dict(type="choice", choice="open_app", confidence=.95,
                 probabilities={"open_app":.96,"clarify":.03,"unsupported":.01})
    value.update(updates)
    return {"answers":{"intent":value}}


def test_request(monkeypatch):
    def post(body, key):
        assert "test-key" not in str(body)
        assert body["state"] == {"command":"bring up <app>"}
        assert key == "test-key"
        return answer()

    assert call(post) == "open_app"
    monkeypatch.delenv("TYPESAFE_API_KEY")
    monkeypatch.setattr("assistant.jev.api_key", lambda: "")
    assert call(lambda *_: pytest.fail("unexpected request")) == "clarify"


@pytest.mark.parametrize("bad", [
    None, {}, answer(choice="power"), answer(confidence=.40), answer(confidence=True),
    answer(probabilities={"open_app":.51,"clarify":.49,"unsupported":0}),
    answer(probabilities={"open_app":1}), answer(type="text"),
    TimeoutError(), HTTPError("test",429,"slow",{},None), ValueError("invalid JSON"),
])
def test_untrusted(bad):
    def post(*_):
        if isinstance(bad, Exception):
            raise bad
        return bad
    assert call(post) == "clarify"


def test_late():
    stop = Event()
    assert call(lambda *_: stop.set() or answer(), stop) == "clarify"


def test_key_catalog_and_storage(monkeypatch):
    from unittest.mock import Mock, MagicMock
    from assistant import jev
    import win32cred
    monkeypatch.delenv("TYPESAFE_API_KEY")
    monkeypatch.delenv("JEV_MODEL", raising=False)
    store = {}
    monkeypatch.setattr(win32cred, "CredWrite", lambda item, flags: store.update(item))
    monkeypatch.setattr(win32cred, "CredRead", lambda *_: store)
    monkeypatch.setattr(win32cred, "CredDelete", lambda *_: store.clear())
    response = MagicMock()
    response.__enter__.return_value.read.return_value = b'{"models":[{"name":"jev-latest"}]}'
    opener = Mock()
    opener.open.return_value = response
    monkeypatch.setattr(jev.request, "build_opener", lambda *_: opener)
    assert not jev.check_key("dummy")
    req = opener.open.call_args.args[0]
    assert req.full_url == "https://api.typesafe.ai/v1/models" and req.data is None
    assert req.get_header("Authorization") == "Bearer dummy"
    jev.store_key("dummy")
    assert jev.api_key() == "dummy"
    jev.store_key("")
    assert not jev.api_key()
    opener.open.side_effect = HTTPError("test", 401, "denied", {}, None)
    assert "401" in jev.check_key("dummy")
