import json

import pytest

from adapter.pta.models import STATUSES
from adapter.xcpcio.adapter import XCPCIOAdapter
from adapter.xcpcio.cdp import JUDGEMENT_ID_BY_STATUS, build_event_feed
from adapter.xcpcio.cli import _write_cdp_package
from adapter.xcpcio.models import Organization, Submission, Team


def test_judgement_ids_keep_xcpcio_status_order():
    assert list(JUDGEMENT_ID_BY_STATUS) == [
        "WAITING",
        "PENDING",
        "JUDGING",
        "COMPILING",
        "RUNNING",
        "ACCEPTED",
        "WRONG_ANSWER",
        "COMPILATION_ERROR",
        "RUNTIME_ERROR",
        "TIME_LIMIT_EXCEEDED",
        "MEMORY_LIMIT_EXCEEDED",
        "OUTPUT_LIMIT_EXCEEDED",
        "PRESENTATION_ERROR",
    ]


@pytest.mark.parametrize("status", ["WAITING", "PENDING", "JUDGING", "COMPILING", "RUNNING"])
def test_unjudged_xcpcio_statuses_have_no_judgement_id(status):
    assert JUDGEMENT_ID_BY_STATUS[status] is None


def test_pta_aliases_share_the_same_judgement_id():
    for spec in STATUSES.values():
        assert JUDGEMENT_ID_BY_STATUS[spec.xcpcio_status] == spec.judgement_id


@pytest.fixture
def pta_problems(config, pta):
    pta.route("/problem-types", "xcpc/problem_types.json")
    return XCPCIOAdapter(config).get_problems()


@pytest.fixture
def board_problems(pta_problems):
    return list(pta_problems.values())


@pytest.fixture
def board_languages(config, pta):
    pta.route("", "xcpc/problem_set.json")
    return XCPCIOAdapter(config).get_languages()


ORGANIZATIONS = [Organization(id="a6b83b4d", name="School")]
TEAMS = [Team(id="team001", name="Team", organization_id="a6b83b4d", group=["official"])]


def _submission(status="ACCEPTED", language="GXX", id="s1"):
    return Submission(id=id, team_id="team001", problem_id="0", timestamp=88_000, status=status, language=language)


def _types(events):
    return [(event["type"], event["token"], event.get("id")) for event in events]


def test_event_feed_lists_every_event_type_in_order(config, pta, pta_problems, board_problems, board_languages):
    pta.route("/submissions", "xcpc/submissions_page0.json", limit=200, filter="{}")
    pta.route("/submissions", "xcpc/submissions_page1.json", before="1500000000000000002", limit=200, filter="{}")
    submissions = XCPCIOAdapter(config).get_all_submissions(pta_problems)

    events = build_event_feed(config, board_problems, ORGANIZATIONS, TEAMS, board_languages, submissions)

    judgement_types = ["AC", "WA", "CE", "RTE", "TLE", "MLE", "OLE", "PE"]
    expected = [
        ("state", None),
        ("contest", "1000000000000000000"),
        *[("judgement-types", judgement_id) for judgement_id in judgement_types],
        *[("languages", language) for language in board_languages],
        ("problems", "0"),
        ("problems", "1"),
        ("groups", "official"),
        ("groups", "unofficial"),
        ("organizations", "a6b83b4d"),
        ("teams", "team001"),
    ]
    for submission_id in ["1500000000000000003", "1500000000000000002", "1500000000000000001"]:
        expected += [("submissions", submission_id), ("judgements", f"j-{submission_id}")]
    assert _types(events) == [(kind, f"t{i}", event_id) for i, (kind, event_id) in enumerate(expected)]

    judgement_statuses = [
        "ACCEPTED",
        "WRONG_ANSWER",
        "COMPILATION_ERROR",
        "RUNTIME_ERROR",
        "TIME_LIMIT_EXCEEDED",
        "MEMORY_LIMIT_EXCEEDED",
        "OUTPUT_LIMIT_EXCEEDED",
        "PRESENTATION_ERROR",
    ]
    assert [(event["id"], event["data"]["name"]) for event in events if event["type"] == "judgement-types"] == list(
        zip(judgement_types, judgement_statuses)
    )

    state, contest = events[0]["data"], events[1]["data"]
    assert state == {
        "started": "2026-04-06T10:00:00.000+08:00",
        "ended": "2026-04-06T15:00:00.000+08:00",
        "frozen": "2026-04-06T14:00:00.000+08:00",
        "thawed": None,
        "finalized": "2026-04-06T15:02:00.000+08:00",
        "end_of_updates": "2026-04-06T15:02:30.000+08:00",
    }
    assert contest["duration"] == "05:00:00.000"
    assert contest["scoreboard_freeze_duration"] == "01:00:00.000"
    assert contest["penalty_time"] == 20
    assert events[15]["data"] == {
        "id": "0",
        "name": "有人截图了！",
        "label": "A",
        "ordinal": 1,
        "rgb": "#e25b2e",
    }
    assert events[-6]["data"] == {
        "id": "1500000000000000003",
        "team_id": "team001",
        "problem_id": "1",
        "language_id": "GXX",
        "time": "2026-04-06T14:59:59.000+08:00",
        "contest_time": "04:59:59.000",
    }
    assert events[-5]["data"]["judgement_type_id"] == "WA"
    assert events[-5]["data"]["end_contest_time"] == "04:59:59.000"


@pytest.mark.parametrize("status", ["WAITING", "PENDING", "JUDGING", "COMPILING", "RUNNING"])
def test_unjudged_submission_has_no_judgement(config, board_problems, board_languages, status):
    events = build_event_feed(
        config, board_problems, ORGANIZATIONS, TEAMS, board_languages, [_submission(status=status)]
    )

    assert [event["type"] for event in events][-1] == "submissions"


@pytest.mark.parametrize(
    "submission, message",
    [
        (_submission(status="UNKNOWN"), "Unknown status UNKNOWN for submission s1"),
        (_submission(language="UNKNOWN"), "Unknown language UNKNOWN for submission s1"),
    ],
)
def test_unmapped_status_or_language_names_the_submission(config, board_problems, board_languages, submission, message):
    with pytest.raises(ValueError, match=message):
        build_event_feed(config, board_problems, ORGANIZATIONS, TEAMS, board_languages, [submission])


def test_missing_logo_keeps_the_previous_package(tmp_path):
    previous = tmp_path / "cdp" / "event-feed.ndjson"
    previous.parent.mkdir()
    previous.write_text("previous run\n", encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="a6b83b4d"):
        _write_cdp_package(tmp_path, [], ORGANIZATIONS)

    assert previous.read_text(encoding="utf-8") == "previous run\n"


def test_package_is_event_lines_and_logos(tmp_path):
    (tmp_path / "logos").mkdir()
    (tmp_path / "logos" / "a6b83b4d.png").write_bytes(b"png")
    events = [{"type": "state", "data": {"started": "开始"}, "token": "t0"}]

    _write_cdp_package(tmp_path, events, ORGANIZATIONS)

    feed = (tmp_path / "cdp" / "event-feed.ndjson").read_text(encoding="utf-8")
    assert [json.loads(line) for line in feed.splitlines()] == events
    assert "开始" in feed
    assert (tmp_path / "cdp" / "organizations" / "a6b83b4d" / "logo.png").read_bytes() == b"png"
