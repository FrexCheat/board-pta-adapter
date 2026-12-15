import pytest
from loguru import logger

from adapter.pta.client import PTAClient, PTAClientError
from adapter.pta.feed import NON_TERMINAL, SubmissionFeed, _warn_unknown, is_terminal
from adapter.pta.models import STATUSES

# The recorded GPLT scenario: page0 holds submissions 06 05 04, page1 holds 03 02 01, `after` holds 09 08 07.
# 08 is unjudged (synthetic) and 07 is a preview submission (synthetic); the detail of 08 is its recorded result.
ID = "15000000000000000{:02d}".format
LIST = {"limit": 200, "filter": "{}"}


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


def _feed(config, clock, *, refresh_batch=30, full_resync_interval=600) -> SubmissionFeed:
    client = PTAClient(pta_session="session", problem_set_id=config.pta.problem_set_id)
    return SubmissionFeed(client, refresh_batch=refresh_batch, full_resync_interval=full_resync_interval, clock=clock)


def _route_everything(pta) -> None:
    """Routes for a first poll that ends with submission 08 judged."""
    pta.route("/submissions", "gplt/submissions_page0.json", **LIST)
    pta.route("/submissions", "gplt/submissions_page1.json", before=ID(4), **LIST)
    pta.route("/submissions", "gplt/submissions_after.json", after=ID(6), **LIST)
    pta.route(f"/submissions/{ID(8)}", "gplt/submission_detail.json", root=True)


def _route_nothing_new(pta) -> None:
    pta.route("/submissions", "pta/submissions_after_empty.json", after=ID(9), **LIST)


def _route_detail_of_08(pta, status, score) -> None:
    detail = pta.load("gplt/submission_detail.json")
    detail["submission"].update(status=status, score=score)
    pta.route_json(f"/submissions/{ID(8)}", detail, root=True)


def _summary(records):
    return [(record.id[-2:], record.status, record.score) for record in records]


def test_first_poll_reads_everything_and_resolves_unjudged_submissions(config, pta, clock):
    _route_everything(pta)

    records = _feed(config, clock).poll()

    assert _summary(records) == [
        ("09", "COMPILE_ERROR", 0),
        ("08", "ACCEPTED", 20),  # listed as PENDING, read again at once
        ("06", "PARTIAL_ACCEPTED", 10),
        ("05", "PARTIAL_ACCEPTED", 8),
        ("04", "COMPILE_ERROR", 0),
        ("03", "COMPILE_ERROR", 0),
        ("02", "PARTIAL_ACCEPTED", 20),
        ("01", "ACCEPTED", 25),
    ]  # 07, a preview submission, is not a contest entry


def test_unjudged_submission_is_read_again_every_poll_until_judged(config, pta, clock):
    _route_everything(pta)
    _route_detail_of_08(pta, "PENDING", 0)
    feed = _feed(config, clock)
    assert ("08", "PENDING", 0) in _summary(feed.poll())

    pta.routes.clear()  # from here on only what is routed below may be requested
    _route_nothing_new(pta)
    _route_detail_of_08(pta, "JUDGING", 0)
    assert ("08", "JUDGING", 0) in _summary(feed.poll())

    _route_detail_of_08(pta, "ACCEPTED", 20)
    assert ("08", "ACCEPTED", 20) in _summary(feed.poll())

    pta.requested.clear()
    feed.poll()
    assert not any(path.startswith("/submissions/") for path, _ in pta.requested)


def test_later_polls_ask_only_for_newer_submissions(config, pta, clock):
    _route_everything(pta)
    feed = _feed(config, clock)
    first = feed.poll()

    pta.routes.clear()
    _route_nothing_new(pta)

    assert feed.poll() == first


def test_full_resync_corrects_submissions_judged_again(config, pta, clock):
    _route_everything(pta)
    feed = _feed(config, clock, full_resync_interval=600)
    feed.poll()
    rejudged = pta.load("gplt/submissions_page0.json")
    rejudged["submissions"][0].update(status="WRONG_ANSWER", score=0)  # submission 06
    pta.route_json("/submissions", rejudged, **LIST)

    clock.now = 599
    _route_nothing_new(pta)
    assert ("06", "PARTIAL_ACCEPTED", 10) in _summary(feed.poll())

    clock.now = 600  # the resync restarts from the newest of the first page, 06
    assert ("06", "WRONG_ANSWER", 0) in _summary(feed.poll())


def test_resync_interval_zero_never_reads_everything_again(config, pta, clock):
    _route_everything(pta)
    feed = _feed(config, clock, full_resync_interval=0)
    feed.poll()

    pta.routes.clear()
    _route_nothing_new(pta)
    clock.now = 10**9

    feed.poll()


def test_failed_resync_keeps_what_was_read(config, pta, clock):
    _route_everything(pta)
    feed = _feed(config, clock)
    first = feed.poll()

    clock.now = 600
    pta.route_body("/submissions", b"down", 500, **LIST)
    _route_nothing_new(pta)

    assert feed.poll() == first


def test_first_read_that_fails_is_an_error(config, pta, clock):
    pta.route_body("/submissions", b"down", 500, **LIST)

    with pytest.raises(PTAClientError):
        _feed(config, clock).poll()


def test_refresh_batch_takes_turns_between_unjudged_submissions(config, pta, clock):
    newer = pta.load("gplt/submissions_after.json")
    newer["submissions"][0].update(status="JUDGING", score=0)  # 09 is unjudged too
    _route_everything(pta)
    pta.route_json("/submissions", newer, after=ID(6), **LIST)
    _route_detail_of_08(pta, "PENDING", 0)
    detail_of_09 = pta.load("gplt/submission_detail.json")
    detail_of_09["submission"].update(id=ID(9), status="JUDGING", score=0)
    pta.route_json(f"/submissions/{ID(9)}", detail_of_09, root=True)
    feed = _feed(config, clock, refresh_batch=1)

    feed.poll()
    assert pta.requested[-1] == (f"/submissions/{ID(9)}", frozenset())  # read longest ago after the list

    pta.requested.clear()
    _route_nothing_new(pta)
    feed.poll()
    assert (f"/submissions/{ID(8)}", frozenset()) in pta.requested
    assert (f"/submissions/{ID(9)}", frozenset()) not in pta.requested


def test_failed_re_read_ends_the_batch_and_goes_to_the_back(config, pta, clock):
    newer = pta.load("gplt/submissions_after.json")
    newer["submissions"][0].update(status="JUDGING", score=0)  # 09 is unjudged too; read before 08, re-read first
    _route_everything(pta)
    pta.route_json("/submissions", newer, after=ID(6), **LIST)
    pta.route_body(f"/submissions/{ID(9)}", b"down", 500, root=True)
    feed = _feed(config, clock)

    first = _summary(feed.poll())
    assert ("09", "JUDGING", 0) in first
    assert ("08", "PENDING", 0) in first  # the poll still returns the new submissions
    assert (f"/submissions/{ID(8)}", frozenset()) not in pta.requested

    pta.requested.clear()
    _route_nothing_new(pta)
    assert ("08", "ACCEPTED", 20) in _summary(feed.poll())
    re_reads = [path for path, _ in pta.requested if path.startswith("/submissions/")]
    assert list(dict.fromkeys(re_reads)) == [f"/submissions/{ID(8)}", f"/submissions/{ID(9)}"]


@pytest.mark.parametrize("pta_status", ["WAITING", "PENDING", "JUDGING", "COMPILING", "RUNNING"])
def test_submission_without_a_result_is_not_terminal(pta_status):
    assert not is_terminal(pta_status)


@pytest.mark.parametrize("pta_status", sorted(set(STATUSES) - NON_TERMINAL))
def test_judged_submission_status_is_terminal(pta_status):
    assert is_terminal(pta_status)


def test_unknown_status_is_terminal_and_warned_about_once():
    _warn_unknown.cache_clear()
    messages = []
    sink = logger.add(lambda message: messages.append(message.record["message"]), level="WARNING")
    try:
        assert is_terminal("SOMETHING_NEW")
        assert is_terminal("SOMETHING_NEW")
    finally:
        logger.remove(sink)

    assert messages == ["unknown PTA submission status SOMETHING_NEW, treating it as final"]
