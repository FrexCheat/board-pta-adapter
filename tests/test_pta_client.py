import pytest

from adapter.pta.client import PTAClient, PTAClientError, PTAFatalError

# The recorded GPLT scenario: page0 holds submissions 06 05 04, page1 holds 03 02 01, `after` holds 09 08 07.
ID = "15000000000000000{:02d}".format


def _client(config) -> PTAClient:
    return PTAClient(pta_session="session", problem_set_id=config.pta.problem_set_id)


def test_construction_does_no_io(config, pta):
    _client(config)

    assert pta.requested == []


def test_client_rejection_is_fatal_and_not_retried(config, pta):
    # PTA answers an unknown problem set with HTTP 404 PROBLEM_SET_NOT_FOUND.
    pta.route("", "pta/problem_set_not_found.json", status=404)

    with pytest.raises(PTAFatalError, match="HTTP 404"):
        _client(config).fetch_problem_set()

    assert len(pta.requested) == 1
    assert not issubclass(PTAFatalError, PTAClientError)


def test_bad_request_on_the_submission_list_is_fatal_too(config, pta):
    # PTA answers a malformed cursor with HTTP 400 and an empty body (recorded with `before=abc`).
    pta.route_body("/submissions", b"", 400, after="abc", limit=200, filter="{}")

    with pytest.raises(PTAFatalError, match="HTTP 400"):
        _client(config).fetch_submissions_after("abc")

    assert len(pta.requested) == 1


@pytest.mark.parametrize(
    ("status", "body"),
    [(500, b"oops"), (429, b"slow down"), (200, b"<html>maintenance</html>")],
    ids=["server error", "rate limited", "not json"],
)
def test_transient_failures_are_retried_then_reported_as_client_error(config, pta, status, body):
    pta.route_body("", body, status)

    with pytest.raises(PTAClientError):
        _client(config).fetch_problem_set()

    assert len(pta.requested) == PTAClient.MAX_RETRIES


def test_requests_are_spaced_by_the_request_interval(config, pta, monkeypatch):
    pta.route("", "gplt/problem_set.json")
    sleeps = []
    monkeypatch.setattr("time.sleep", sleeps.append)
    client = PTAClient(pta_session="session", problem_set_id=config.pta.problem_set_id, request_interval=0.5)

    client.verify()
    assert sleeps == []
    client.verify()

    assert len(sleeps) == 1
    assert 0.4 < sleeps[0] <= 0.5


def test_fetch_problems_reads_pta_problem_metadata(config, pta):
    pta.route("/problem-types", "xcpc/problem_types.json")

    problems = _client(config).fetch_problems()

    assert [(p.id, p.problemPoolIndex, p.label, p.score) for p in problems.labels] == [
        ("1100000000000000001", 1, "A", 81),
        ("1100000000000000002", 2, "B", 60),
    ]


def test_all_submissions_page_back_to_the_oldest(config, pta):
    pta.route("/submissions", "gplt/submissions_page0.json", limit=200, filter="{}")
    pta.route("/submissions", "gplt/submissions_page1.json", before=ID(4), limit=200, filter="{}")

    everything = _client(config).fetch_all_submissions()

    assert [record.id for record in everything.submissions] == [ID(n) for n in (6, 5, 4, 3, 2, 1)]
    assert everything.newest_id == ID(6)
    assert everything.submissions[0].student_number == "542600000004"
    assert everything.submissions[-1].score == 25


def test_submissions_after_follow_has_after_to_the_newest(config, pta):
    # Not a real sequence: page0 stands in for a page of newer submissions that has more after it.
    pta.route("/submissions", "gplt/submissions_page0.json", after=ID(3), limit=200, filter="{}")
    pta.route("/submissions", "gplt/submissions_after.json", after=ID(6), limit=200, filter="{}")

    newer = _client(config).fetch_submissions_after(ID(3))

    assert [record.id for record in newer.submissions] == [ID(6), ID(5), ID(4), ID(9), ID(8)]  # 07 is a preview
    assert newer.newest_id == ID(9)


def test_cursor_moves_past_preview_submissions(config, pta):
    page = pta.load("gplt/submissions_after.json")
    page["submissions"][0]["previewSubmission"] = True  # the newest one
    pta.route_json("/submissions", page, after=ID(6), limit=200, filter="{}")

    newer = _client(config).fetch_submissions_after(ID(6))

    assert [record.id for record in newer.submissions] == [ID(8)]
    assert newer.newest_id == ID(9)


def test_submissions_after_with_nothing_new_keep_the_cursor(config, pta):
    pta.route("/submissions", "pta/submissions_after_empty.json", after=ID(9), limit=200, filter="{}")

    newer = _client(config).fetch_submissions_after(ID(9))

    assert newer.submissions == []
    assert newer.newest_id == ID(9)


def test_single_submission_carries_its_student_number(config, pta):
    pta.route(f"/submissions/{ID(8)}", "gplt/submission_detail.json", root=True)

    record = _client(config).fetch_submission(ID(8))

    assert (record.id, record.student_number, record.status, record.score) == (ID(8), "542600000002", "ACCEPTED", 20)
    assert record.problem_id == "1100000000000000002"
    assert record.submitted_ms == 1_775_451_599_000  # 2026-04-06T04:59:59Z


def test_fractional_score_is_rejected_rather_than_truncated(config, pta):
    detail = pta.load("gplt/submission_detail.json")
    detail["submission"]["score"] = 12.5
    pta.route_json(f"/submissions/{ID(8)}", detail, root=True)

    with pytest.raises(ValueError, match="score"):
        _client(config).fetch_submission(ID(8))
