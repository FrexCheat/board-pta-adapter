import json

import pytest

from adapter.jsonio import write_json


def test_write_replaces_the_file_whole_and_leaves_no_temporary(tmp_path):
    target = tmp_path / "out" / "run.json"
    write_json(target, [{"name": "旧"}])

    write_json(target, [{"name": "新"}])

    assert json.loads(target.read_text(encoding="utf-8")) == [{"name": "新"}]
    assert [path.name for path in target.parent.iterdir()] == ["run.json"]


def test_failed_write_keeps_the_previous_file(tmp_path):
    target = tmp_path / "run.json"
    write_json(target, [1])

    with pytest.raises(TypeError):
        write_json(target, [object()])

    assert json.loads(target.read_text(encoding="utf-8")) == [1]
