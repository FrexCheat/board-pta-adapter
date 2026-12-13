from adapter.xcpcio.adapter import XCPCIOAdapter


def test_submissions_page_until_has_before_is_false(config, pta):
    config.xcpcio.config.frozen_time = 3600  # freeze at 06:00Z, one hour before the 07:00Z end
    pta.route("", "xcpc/problem_set.json")
    pta.route("/problem-types", "xcpc/problem_types.json")
    pta.route("/submissions", "xcpc/submissions_page0.json", limit=200, filter="{}")
    pta.route("/submissions", "xcpc/submissions_page1.json", before="1500000000000000002", limit=200, filter="{}")

    submissions, submissions_unfrozen = XCPCIOAdapter(config).get_submissions()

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
