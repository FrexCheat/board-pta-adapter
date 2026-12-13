import json
from copy import deepcopy
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from adapter.config import Config

TEMPLATE = yaml.safe_load((Path(__file__).resolve().parent.parent / "config.template.yaml").read_text(encoding="utf-8"))


def _contest_config(**overrides):
    raw = deepcopy(TEMPLATE)
    raw["xcpcio"]["config"].update(overrides)
    return Config.model_validate(raw).xcpcio.config


def test_times_without_offset_are_asia_shanghai_and_written_as_milliseconds():
    payload = json.loads(json.dumps(_contest_config().board_config()))

    assert payload["start_time"] == 1_775_440_800_000  # 2026-04-06T02:00:00Z
    assert payload["end_time"] == 1_775_458_800_000
    assert list(payload)[:3] == ["contest_name", "start_time", "end_time"]


def test_time_with_offset_keeps_its_own_zone():
    contest = _contest_config(start_time="2026-04-06T10:00:00+00:00")

    assert contest.start_ms == 1_775_469_600_000


def test_millisecond_timestamp_is_rejected():
    with pytest.raises(ValidationError, match="YYYY-MM-DD HH:mm:ss"):
        _contest_config(start_time=1_775_440_800_000)


def test_problem_id_and_balloon_color_must_list_the_same_problems():
    with pytest.raises(ValidationError, match="problem_id lists 3 problems but balloon_color lists 12"):
        _contest_config(problem_id=["A", "B", "C"])
