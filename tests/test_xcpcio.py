import pytest

from adapter.xcpcio.adapter import XCPCIOAdapter


def test_submissions_page_until_has_before_is_false(config, pta):
    config.xcpcio.config.frozen_time = 3600  # freeze at 06:00Z, one hour before the 07:00Z end
    pta.route("/problem-types", "xcpc/problem_types.json")
    pta.route("/submissions", "xcpc/submissions_page0.json", limit=200, filter="{}")
    pta.route("/submissions", "xcpc/submissions_page1.json", before="1500000000000000002", limit=200, filter="{}")

    adapter = XCPCIOAdapter(config)
    submissions, submissions_unfrozen = adapter.get_submissions(adapter.get_snapshot())

    expected = [
        {
            "id": "1500000000000000003",
            "team_id": "team001",
            "problem_id": 1,
            "timestamp": 17_999_000,
            "status": "WRONG_ANSWER",
            "language": "CPP",
        },
        {
            "id": "1500000000000000002",
            "team_id": "team002",
            "problem_id": 0,
            "timestamp": 10_800_000,
            "status": "ACCEPTED",
            "language": "PYTHON",
        },
        {
            "id": "1500000000000000001",
            "team_id": "team001",
            "problem_id": 0,
            "timestamp": 88_000,
            "status": "COMPILATION_ERROR",
            "language": "C",
        },
    ]
    assert [submission.model_dump() for submission in submissions_unfrozen] == expected
    assert [submission.model_dump() for submission in submissions] == [
        {**expected[0], "status": "FROZEN"},
        *expected[1:],
    ]


def test_snapshot_derives_problems_and_freeze_from_config_clock(config, pta):
    config.xcpcio.config.frozen_time = 3600
    pta.route("/problem-types", "xcpc/problem_types.json")

    snapshot = XCPCIOAdapter(config).get_snapshot()

    assert snapshot.start_ms == 1_775_440_800_000  # 2026-04-06 10:00 Asia/Shanghai
    assert snapshot.freeze_ms == 1_775_458_800_000 - 3_600_000
    assert [(p.id, p.ordinal, p.label, p.color) for p in snapshot.problems.values()] == [
        (0, 1, "A", config.xcpcio.config.balloon_color[0]),
        (1, 2, "B", config.xcpcio.config.balloon_color[1]),
    ]


def test_snapshot_rejects_pta_problems_the_config_does_not_list(config, pta):
    config.xcpcio.config.problem_id = config.xcpcio.config.problem_id[:1]
    config.xcpcio.config.balloon_color = config.xcpcio.config.balloon_color[:1]
    pta.route("/problem-types", "xcpc/problem_types.json")

    with pytest.raises(ValueError, match=r"pool indexes \[1, 2\] do not match .* 1 problems"):
        XCPCIOAdapter(config).get_snapshot()
