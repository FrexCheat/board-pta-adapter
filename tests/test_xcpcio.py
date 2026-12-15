from datetime import timedelta

import pytest

from adapter.pta.models import UNKNOWN, SubmissionRecord
from adapter.xcpcio.adapter import XCPCIOAdapter
from adapter.xcpcio.models import Submission


@pytest.mark.parametrize(
    ("pta_status", "status"),
    [
        ("ACCEPTED", "ACCEPTED"),
        ("COMPILE_ERROR", "COMPILATION_ERROR"),
        ("SEGMENTATION_FAULT", "RUNTIME_ERROR"),
        ("PARTIAL_ACCEPTED", "WRONG_ANSWER"),
        ("MULTIPLE_ERROR", "WRONG_ANSWER"),
        ("COMPILING", "COMPILING"),
        ("SOMETHING_NEW", UNKNOWN),
    ],
)
def test_pta_status_maps_to_the_board_status(pta_status, status):
    assert Submission.to_status(pta_status) == status


def _route_submissions(pta) -> None:
    pta.route("/problem-types", "xcpc/problem_types.json")
    pta.route("/submissions", "xcpc/submissions_page0.json", limit=200, filter="{}")
    pta.route("/submissions", "xcpc/submissions_page1.json", before="1500000000000000002", limit=200, filter="{}")
    pta.route("/submissions", "pta/submissions_after_empty.json", after="1500000000000000003", limit=200, filter="{}")


def test_submissions_are_read_in_full_then_kept_current(config, pta):
    config.xcpcio.frozen_time = 3600  # freeze at 06:00Z, one hour before the 07:00Z end
    _route_submissions(pta)

    adapter = XCPCIOAdapter(config)
    submissions, submissions_unfrozen = adapter.get_submissions(adapter.get_problems())

    expected = [
        {
            "id": "1500000000000000003",
            "team_id": "team001",
            "problem_id": "1",
            "timestamp": 17_999_000,
            "status": "WRONG_ANSWER",
            "language": "GXX",
        },
        {
            "id": "1500000000000000002",
            "team_id": "team002",
            "problem_id": "0",
            "timestamp": 10_800_000,
            "status": "ACCEPTED",
            "language": "PYPY3",
        },
        {
            "id": "1500000000000000001",
            "team_id": "team001",
            "problem_id": "0",
            "timestamp": 88_000,
            "status": "COMPILATION_ERROR",
            "language": "GCC",
        },
    ]
    assert [submission.model_dump() for submission in submissions_unfrozen] == expected
    assert [submission.model_dump() for submission in submissions] == [
        {**expected[0], "status": "FROZEN"},
        *expected[1:],
    ]


def test_problems_derive_ids_labels_and_colors_from_pta_and_config(config, pta):
    pta.route("/problem-types", "xcpc/problem_types.json")
    adapter = XCPCIOAdapter(config)
    problems = adapter.get_problems()

    assert [(p.id, p.ordinal, p.name, p.label, p.rgb) for p in problems.values()] == [
        ("0", 1, "有人截图了！", "A", "#e25b2e"),
        ("1", 2, "签到", "B", "#f8b7bd"),
    ]


def test_board_config_problems_come_from_get_problems(config, pta):
    pta.route("/problem-types", "xcpc/problem_types.json")

    payload = XCPCIOAdapter(config).get_board_config()

    assert payload["problems"] == [
        {"id": "0", "label": "A", "balloon_color": {"background_color": "#e25b2e"}},
        {"id": "1", "label": "B", "balloon_color": {"background_color": "#f8b7bd"}},
    ]


def test_freeze_fits_the_config_clock(config):
    config.xcpcio.frozen_time = 3600

    assert config.xcpcio.start_ms == 1_775_440_800_000  # 2026-04-06 10:00 Asia/Shanghai
    assert config.xcpcio.freeze_ms == 1_775_458_800_000 - 3_600_000
    assert config.xcpcio.freeze_duration_ms == 3_600_000


def test_cdp_labels_follow_the_problem_pool_order_not_pta_labels(config, pta):
    problem_types = pta.load("xcpc/problem_types.json")
    first, second = problem_types["labels"]
    problem_types["labels"] = [{**second, "label": "7-2"}, {**first, "label": ""}]  # out of pool order
    pta.route_json("/problem-types", problem_types)
    adapter = XCPCIOAdapter(config)
    problems = adapter.get_problems()

    assert [(p.ordinal, p.label) for p in problems.values()] == [(1, "A"), (2, "B")]


def test_languages_come_from_the_problem_set_compilers(config, pta):
    pta.route("", "xcpc/problem_set.json")

    assert XCPCIOAdapter(config).get_languages() == ["GCC", "GXX", "CLANGXX", "PYPY3", "JAVAC"]


def test_get_problems_rejects_pta_problems_the_config_does_not_list(config, pta):
    config.xcpcio.balloon_color = config.xcpcio.balloon_color[:1]
    pta.route("/problem-types", "xcpc/problem_types.json")

    with pytest.raises(ValueError, match=r"PTA lists 2 problems, balloon_color lists 1"):
        XCPCIOAdapter(config).get_problems()


def test_a_submission_before_the_start_is_an_error(config, pta):
    config.xcpcio.start_time += timedelta(minutes=5)  # submission ...01 came at 10:01:28
    _route_submissions(pta)
    adapter = XCPCIOAdapter(config)
    problems = adapter.get_problems()

    with pytest.raises(ValueError, match=r"submission 1500000000000000001 was made at 2026-04-06T10:01:28\.000\+08:00"):
        adapter.get_submissions(problems)


def test_a_submission_for_an_unlisted_problem_is_an_error(config, pta):
    pta.route("/problem-types", "xcpc/problem_types.json")
    adapter = XCPCIOAdapter(config)
    problems = adapter.get_problems()
    record = SubmissionRecord("s1", "team001", "9999", config.xcpcio.start_ms, "ACCEPTED", 100, "GXX")

    with pytest.raises(ValueError, match="submission s1 is for problem 9999"):
        adapter._submission(record, problems)
