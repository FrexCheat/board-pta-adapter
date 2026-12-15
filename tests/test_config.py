import json
from copy import deepcopy
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from adapter.config import Config

TEMPLATE = yaml.safe_load((Path(__file__).resolve().parent.parent / "config.template.yaml").read_text(encoding="utf-8"))
DELETE = object()
COLORS = ["#e25b2e", "#f8b7bd", "#14247c"]


def _load(edits=None) -> Config:
    """The template's config with `edits` applied: dotted key path -> new value, or DELETE to drop the key."""
    raw = deepcopy(TEMPLATE)
    for path, value in (edits or {}).items():
        *parents, key = path.split(".")
        section = raw
        for parent in parents:
            section = section[parent]
        if value is DELETE:
            del section[key]
        else:
            section[key] = value
    return Config.model_validate(raw)


def test_times_without_offset_are_asia_shanghai_and_written_as_milliseconds():
    payload = json.loads(json.dumps(_load().xcpcio.board_config()))

    assert payload["start_time"] == 1_775_440_800_000  # 2026-04-06T02:00:00Z
    assert payload["end_time"] == 1_775_458_800_000
    assert list(payload)[:3] == ["contest_name", "start_time", "end_time"]


def test_time_with_offset_keeps_its_own_zone():
    config = _load({"xcpcio.start_time": "2026-04-06T10:00:00+00:00", "xcpcio.end_time": "2026-04-06T15:00:00+00:00"})

    assert config.xcpcio.start_ms == 1_775_469_600_000


def test_millisecond_timestamp_is_rejected():
    with pytest.raises(ValidationError, match="YYYY-MM-DD HH:mm:ss"):
        _load({"xcpcio.start_time": 1_775_440_800_000})


def test_problems_are_derived_from_balloon_color():
    payload = _load({"xcpcio.balloon_color": COLORS[:2]}).xcpcio.board_config()

    assert payload["problems"] == [
        {"id": "0", "label": "A", "balloon_color": {"background_color": "#e25b2e"}},
        {"id": "1", "label": "B", "balloon_color": {"background_color": "#f8b7bd"}},
    ]
    assert "problem_id" not in payload
    assert "balloon_color" not in payload


def test_extend_keys_pass_through_unchanged():
    payload = _load(
        {"xcpcio.extend.status_time_display": {"correct": False}, "xcpcio.extend.theme": {"dark": True}}
    ).xcpcio.board_config()

    assert payload["status_time_display"] == {"correct": False}
    assert payload["theme"] == {"dark": True}  # a key the adapter has never heard of
    assert payload["medal"] == TEMPLATE["xcpcio"]["extend"]["medal"]


def test_extend_keys_left_out_of_the_config_stay_out_of_config_json():
    payload = _load({"xcpcio.extend.medal": DELETE, "xcpcio.extend.logo": DELETE}).xcpcio.board_config()

    assert "medal" not in payload
    assert "logo" not in payload


def test_config_json_says_submission_timestamps_are_milliseconds():
    assert _load().xcpcio.board_config()["options"] == {
        "enable_organization": True,
        "submission_timestamp_unit": "millisecond",
    }
    assert _load({"xcpcio.extend.options": DELETE}).xcpcio.board_config()["options"] == {
        "submission_timestamp_unit": "millisecond"
    }


def test_group_must_name_the_official_and_unofficial_teams():
    with pytest.raises(ValidationError, match=r"missing \['unofficial'\]"):
        _load({"xcpcio.group": {"official": "校内队伍"}})


def test_gplt_times_follow_the_same_rules_as_the_xcpcio_ones():
    gplt = _load({"gplt.end_time": "2026-04-06T13:00:00+00:00"}).gplt

    assert gplt.start_ms == 1_775_440_800_000  # no offset: Asia/Shanghai
    assert gplt.end_ms == 1_775_480_400_000  # 13:00Z

    with pytest.raises(ValidationError, match="YYYY-MM-DD HH:mm:ss"):
        _load({"gplt.start_time": 1_775_440_800_000})


def test_pta_pacing_and_resync_default_when_not_written():
    config = _load({"pta.request_interval": DELETE, "pta.refresh_batch": DELETE, "full_resync_interval": DELETE})

    assert (config.pta.request_interval, config.pta.refresh_batch, config.full_resync_interval) == (0.5, 30, 600)


@pytest.mark.parametrize("section", ["gplt", "xcpcio"])
def test_a_board_section_is_only_needed_by_its_own_commands(section):
    other = "xcpcio" if section == "gplt" else "gplt"

    config = _load({section: DELETE})

    assert getattr(config, f"require_{other}")() is getattr(config, other)
    with pytest.raises(ValueError, match=f"no '{section}' section"):
        getattr(config, f"require_{section}")()


@pytest.mark.parametrize(
    ("edits", "message"),
    [
        ({"pta.refresh_bach": 10}, "Extra inputs are not permitted"),  # a typo is not ignored
        ({"gplt.end_time": "2026-04-06 10:00:00"}, "is not after start_time"),  # the start itself
        ({"xcpcio.end_time": "2026-04-06 09:00:00"}, "is not after start_time"),
        ({"xcpcio.frozen_time": -1}, "greater than or equal to 0"),
        ({"xcpcio.frozen_time": 5 * 3600 + 1}, r"frozen_time 18001s is longer than the contest \(18000s\)"),
        ({"xcpcio.penalty": -60}, "greater than or equal to 0"),
        ({"xcpcio.penalty": 90}, "90 seconds is not a whole number of minutes"),
        ({"sync_interval": 0}, "greater than 0"),
        ({"gplt.standard_2": -1}, "greater than or equal to 0"),
        ({"pta.refresh_batch": 0, "full_resync_interval": 0}, "never updates a submission"),
        ({"xcpcio.balloon_color": ["red"] * 12}, "should match pattern"),
        ({"xcpcio.balloon_color": COLORS * 9}, "26 at most"),
        ({"xcpcio.balloon_color": []}, "at least 1 item"),
        ({"xcpcio.extend.start_time": "2026-04-06 10:00:00"}, r"sets \['start_time'\], which the adapter reads"),
        ({"xcpcio.extend.problem_id": ["A"]}, r"sets \['problem_id'\]"),
        ({"xcpcio.extend.options": {"submission_timestamp_unit": "second"}}, "the adapter writes 'millisecond'"),
        ({"xcpcio.extend.options": True}, "options must be a mapping"),
        ({"xcpcio.config": {"theme": {"dark": True}}}, "Extra inputs are not permitted"),  # the old subsections
        ({"xcpcio.unfrozen_path": "unfrozen"}, "Extra inputs are not permitted"),
        ({"xcpcio.problem_id": ["A"]}, "Extra inputs are not permitted"),
        ({"xcpcio.official_schools": DELETE}, "Field required"),
        *[
            ({"xcpcio.unfrozen_prefix": prefix}, "one directory inside output_dir, not a path")
            for prefix in ["", ".", "..", "boards/unfrozen", "../unfrozen", "/srv/unfrozen", "boards\\unfrozen"]
        ],
        ({"xcpcio.unfrozen_prefix": "cdp"}, "'cdp' is a directory xcpcio-cdp uses"),
        ({"xcpcio.unfrozen_prefix": "logos"}, "'logos' is a directory xcpcio-cdp uses"),
    ],
)
def test_values_the_adapter_cannot_honour_fail_the_load(edits, message):
    with pytest.raises(ValidationError, match=message):
        _load(edits)


@pytest.mark.parametrize(
    "edits",
    [
        {"xcpcio.frozen_time": 5 * 3600},  # frozen from the start
        {"xcpcio.frozen_time": 0, "xcpcio.penalty": 0},
        {"pta.refresh_batch": 0},  # the full resync still updates unjudged submissions
        {"sync_interval": 1},
        {"xcpcio.unfrozen_prefix": "unfrozen"},
        {"xcpcio.balloon_color": COLORS * 8 + COLORS[:2]},  # 26 problems, the most A to Z labels there are
    ],
)
def test_values_on_the_bounds_load(edits):
    _load(edits)
