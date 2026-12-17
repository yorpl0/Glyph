import json
from assistant.contracts import Context
from tests.support import window


def test_contracts():
    plan = {"steps": [{"action": "open_app", "app": "notepad"},
                      {"action": "type_text", "app": "notepad", "text": "bread and butter"}]}
    assert json.loads(json.dumps(plan)) == plan
    Context("a", "text", window()).stop.set()
    assert not Context("b", "voice").stop.is_set()
