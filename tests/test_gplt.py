from datetime import timedelta

import pytest

from adapter.gplt.adapter import GPLTAdapter

ID = "15000000000000000{:02d}".format
LIST = {"limit": 200, "filter": "{}"}


def test_contest_labels_unlabeled_problems_like_pta(config, pta):
    pta.route("", "gplt/problem_set.json")
    pta.route("/problem-types", "gplt/problem_types.json")

    contest = GPLTAdapter(config).get_contest()

    assert contest.title == "新生程序设计班级天梯赛——热身赛"
    assert [problem.model_dump() for problem in contest.problems] == [
        {"id": "0", "label": "L1-1", "score": 5},
        {"id": "1", "label": "7-2", "score": 25},
        {"id": "2", "label": "7-3", "score": 30},
    ]


def test_contest_problems_follow_the_problem_pool_order(config, pta):
    pta.route("", "gplt/problem_set.json")
    problem_types = pta.load("gplt/problem_types.json")
    problem_types["labels"].reverse()
    pta.route_json("/problem-types", problem_types)

    contest = GPLTAdapter(config).get_contest()

    assert [problem.model_dump() for problem in contest.problems] == [
        {"id": "0", "label": "L1-1", "score": 5},
        {"id": "1", "label": "7-2", "score": 25},
        {"id": "2", "label": "7-3", "score": 30},
    ]


def test_contest_times_are_millisecond_timestamps(config, pta):
    pta.route("", "gplt/problem_set.json")
    pta.route("/problem-types", "gplt/problem_types.json")

    contest = GPLTAdapter(config).get_contest()

    assert contest.start_time == 1_775_440_800_000  # 2026-04-06 10:00 Asia/Shanghai
    assert contest.end_time == 1_775_451_600_000  # 13:00


def _route_problems(pta, count: int = 6) -> None:
    """The recorded problem types plus blank slots up to `count`, so every recorded submission has a problem."""
    problem_types = pta.load("gplt/problem_types.json")
    recorded = {problem["problemPoolIndex"]: problem for problem in problem_types["labels"]}
    problem_types["labels"] = [
        recorded.get(
            index,
            {
                "id": f"11000000000000000{index:02d}",
                "label": "",
                "score": 100,
                "problemPoolIndex": index,
                "problemPoolCompositionCount": 1,
                "title": f"题目 {index}",
                "type": "PROGRAMMING",
                "indexInProblemPool": 1,
                "hideFromExaminee": False,
            },
        )
        for index in range(1, count + 1)
    ]
    pta.route_json("/problem-types", problem_types)


def _route_submissions(pta) -> None:
    _route_problems(pta)
    pta.route("/submissions", "gplt/submissions_page0.json", **LIST)
    pta.route("/submissions", "gplt/submissions_page1.json", before=ID(4), **LIST)
    pta.route("/submissions", "gplt/submissions_after.json", after=ID(6), **LIST)
    pta.route(f"/submissions/{ID(8)}", "gplt/submission_detail.json", root=True)


def test_submissions_are_per_student_with_their_own_score(config, pta):
    _route_submissions(pta)
    adapter = GPLTAdapter(config)

    submissions = adapter.get_submissions(adapter.get_problems())

    def row(n, student, problem, timestamp, status, score):
        return {
            "id": ID(n),
            "student_id": f"5426000000{student:02d}",
            "problem_id": str(problem - 1),
            "timestamp": timestamp,
            "status": status,
            "score": score,
        }

    assert [submission.model_dump() for submission in submissions] == [
        row(9, 1, 1, 10_799_000, "COMPILE_ERROR", 0),
        row(8, 2, 2, 10_799_000, "ACCEPTED", 20),
        row(6, 4, 3, 10_798_000, "PARTIAL_ACCEPTED", 10),
        row(5, 5, 4, 10_798_000, "PARTIAL_ACCEPTED", 8),
        row(4, 6, 5, 10_798_000, "COMPILE_ERROR", 0),
        row(3, 7, 6, 10_798_000, "COMPILE_ERROR", 0),
        row(2, 8, 1, 10_798_000, "PARTIAL_ACCEPTED", 20),
        row(1, 9, 1, 10_797_000, "ACCEPTED", 25),
    ]


def test_a_submission_before_the_start_is_an_error(config, pta):
    # The newest submissions, ...09 and ...08, come at 12:59:59 and so at the start itself; ...06 a second earlier.
    config.gplt.start_time += timedelta(milliseconds=10_799_000)
    _route_submissions(pta)
    adapter = GPLTAdapter(config)
    problems = adapter.get_problems()

    with pytest.raises(ValueError, match=r"submission 1500000000000000006 was made at 2026-04-06T12:59:58\.000\+08:00"):
        adapter.get_submissions(problems)


def test_a_submission_for_an_unlisted_problem_is_an_error(config, pta):
    _route_submissions(pta)
    pta.route("/problem-types", "gplt/problem_types.json")  # only ...001..003 listed; ...005 is for ...004
    adapter = GPLTAdapter(config)
    problems = adapter.get_problems()

    with pytest.raises(ValueError, match="submission 1500000000000000005 is for problem 1100000000000000004"):
        adapter.get_submissions(problems)
