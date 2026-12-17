import pytest
from assistant.conditions import evaluate, validate_condition


def test_state_at_runtime(tmp_path):
    path = tmp_path / "new.txt"
    predicate = {"kind":"file_exists", "path":str(path)}
    assert not evaluate(predicate)
    path.touch()
    assert evaluate(predicate)
    with pytest.raises(PermissionError):
        def denied(_):
            raise PermissionError()
        evaluate(predicate, is_file=denied)


def test_running():
    condition = {"kind":"app_running","app":"notepad"}
    assert evaluate(condition, running=lambda _:True)
    assert not evaluate(condition, running=lambda _:False)
    with pytest.raises(ValueError):
        evaluate(condition, running=lambda _:None)


@pytest.mark.parametrize("bad", [None,{},{"kind":"eval"}, {"kind":"file_exists","path":"x"},
                                  {"kind":"app_running","app":"chrome","extra":2}])
def test_condition_validation(bad):
    with pytest.raises(ValueError):
        validate_condition(bad)
