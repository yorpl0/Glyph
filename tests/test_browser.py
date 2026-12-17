from urllib.parse import parse_qs, urlsplit
from types import SimpleNamespace
import pytest

from assistant.actions import browser
from assistant.contracts import Context, Target


@pytest.mark.parametrize("url", ["file:///etc", "javascript:null", "http://", "https://x:invalid",
                                 "https://user:pass@test", "http://a b", "https://[bad"])
def test_bad_url(url):
    assert not browser.valid_url(url)


def test_query(monkeypatch):
    calls = []
    monkeypatch.setattr(browser, "os", SimpleNamespace(startfile=calls.append))
    result = browser.browser(dict(action="search_web", query="A&B हिंदी"), Context("id", "text"))
    assert result.status == "unverified"
    assert parse_qs(urlsplit(calls[0]).query) == {"q": ["A&B हिंदी"]}


def test_tabs(monkeypatch):
    calls = []
    monkeypatch.setattr(browser, "shortcut", lambda k, *_: calls.append(k))
    step = dict(action="tab", operation="previous")
    result = browser.browser(step, Context("id", "text", Target(1, 2, "notepad")))
    assert result.status == "failed" and not calls
    browser.browser(step, Context("id", "text", Target(1, 2, "edge")))
    assert calls == [["ctrl", "shift", "tab"]]
