from datetime import timedelta

import pytest

from adapter.gplt.adapter import GPLTAdapter

P1, P2, P3 = "1100000000000000001", "1100000000000000002", "1100000000000000003"
ID = "15000000000000000{:02d}".format
LIST = {"limit": 200, "filter": "{}"}


def test_contest_labels_unlabeled_problems_like_pta(config, pta):
    pta.route("", "gplt/problem_set.json")
    pta.route("/problem-types", "gplt/problem_types.json")

    contest = GPLTAdapter(config).get_contest()

    assert contest.title == "新生程序设计班级天梯赛——热身赛"
    assert [problem.model_dump() for problem in contest.problems] == [
        {"id": P1, "label": "L1-1", "score": 5},
        {"id": P2, "label": "7-2", "score": 25},
        {"id": P3, "label": "7-3", "score": 30},
    ]


def test_contest_times_are_millisecond_timestamps(config, pta):
    pta.route("", "gplt/problem_set.json")
    pta.route("/problem-types", "gplt/problem_types.json")

    contest = GPLTAdapter(config).get_contest()

    assert contest.start_time == 1_775_440_800_000  # 2026-04-06 10:00 Asia/Shanghai
    assert contest.end_time == 1_775_451_600_000  # 13:00


def _route_submissions(pta) -> None:
    pta.route("/submissions", "gplt/submissions_page0.json", **LIST)
    pta.route("/submissions", "gplt/submissions_page1.json", before=ID(4), **LIST)
    pta.route("/submissions", "gplt/submissions_after.json", after=ID(6), **LIST)
    pta.route(f"/submissions/{ID(8)}", "gplt/submission_detail.json", root=True)


def test_submissions_are_per_student_with_their_own_score(config, pta):
    _route_submissions(pta)

    submissions = GPLTAdapter(config).get_submissions()

    def row(n, student, problem, timestamp, status, score):
        return {
            "id": ID(n),
            "student_id": f"5426000000{student:02d}",
            "problem_id": f"11000000000000000{problem:02d}",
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

    with pytest.raises(ValueError, match=r"submission 1500000000000000006 was made at 2026-04-06T12:59:58\.000\+08:00"):
        GPLTAdapter(config).get_submissions()
