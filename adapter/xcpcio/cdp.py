from adapter.config import Config
from adapter.utils import calc_ms_time_diff, format_ms_to_time
from adapter.xcpcio.languages import LANGUAGE_IDS
from adapter.xcpcio.models import Organization, Problem, Submission, Team

Event = dict

# XCPCIO status → CDP judgement type; None while the submission is not judged yet.
JUDGEMENT_ID_BY_STATUS = {
    "WAITING": None,
    "PENDING": None,
    "JUDGING": None,
    "COMPILING": None,
    "RUNNING": None,
    "ACCEPTED": "AC",
    "WRONG_ANSWER": "WA",
    "COMPILATION_ERROR": "CE",
    "RUNTIME_ERROR": "RTE",
    "TIME_LIMIT_EXCEEDED": "TLE",
    "MEMORY_LIMIT_EXCEEDED": "MLE",
    "OUTPUT_LIMIT_EXCEEDED": "OLE",
    "PRESENTATION_ERROR": "PE",
}
# The judgement types the CDP declares, in declaration order.
JUDGEMENT_TYPES = {
    judgement_id: status for status, judgement_id in JUDGEMENT_ID_BY_STATUS.items() if judgement_id is not None
}


def build_event_feed(
    config: Config,
    problems: list[Problem],
    organizations: list[Organization],
    teams: list[Team],
    submissions: list[Submission],
) -> list[Event]:
    """The ordered CDP event feed. Raises ValueError for a submission whose status or language the CDP lacks."""
    settings = config.require_xcpcio()
    contest_id = config.pta.problem_set_id
    events: list[Event] = []

    def emit(event_type: str, data: dict, event_id: str | int | None = None) -> None:
        event: Event = {"type": event_type, "data": data, "token": f"t{len(events)}"}
        if event_id is not None:
            event["id"] = event_id
        events.append(event)

    emit(
        "state",
        {
            "started": format_ms_to_time(settings.start_ms),
            "ended": format_ms_to_time(settings.end_ms),
            "frozen": format_ms_to_time(settings.freeze_ms),
            "thawed": None,
            "finalized": format_ms_to_time(settings.end_ms + 120 * 1000),
            "end_of_updates": format_ms_to_time(settings.end_ms + 150 * 1000),
        },
    )
    emit(
        "contest",
        {
            "id": contest_id,
            "name": settings.contest_name,
            "formal_name": settings.contest_name,
            "start_time": format_ms_to_time(settings.start_ms),
            "duration": calc_ms_time_diff(settings.start_ms, settings.end_ms),
            "scoreboard_type": "pass-fail",
            "scoreboard_freeze_duration": calc_ms_time_diff(0, settings.freeze_duration_ms),
            "penalty_time": settings.penalty // 60,
        },
        contest_id,
    )

    for judgement_id, name in JUDGEMENT_TYPES.items():
        emit(
            "judgement-types",
            {
                "id": judgement_id,
                "name": name,
                "penalty": judgement_id not in {"AC", "CE"},
                "solved": judgement_id == "AC",
            },
            judgement_id,
        )

    for language_id in LANGUAGE_IDS:
        emit("languages", {"id": language_id, "name": language_id, "entry_point_required": False}, language_id)

    for problem in problems:
        emit(
            "problems",
            {
                "id": problem.id,
                "name": problem.name,
                "label": problem.label,
                "ordinal": problem.ordinal,
                "rgb": problem.rgb,
            },
            problem.id,
        )

    for group_id, name in settings.group.items():
        emit("groups", {"id": group_id, "name": name}, group_id)

    for organization in organizations:
        emit(
            "organizations",
            {"id": organization.id, "name": organization.name, "formal_name": organization.name},
            organization.id,
        )

    for team in teams:
        emit(
            "teams",
            {
                "id": team.id,
                "label": team.id,
                "name": team.name,
                "display_name": team.name,
                "organization_id": team.organization_id,
                "group_ids": team.group,
            },
            team.id,
        )

    for submission in submissions:
        if submission.language not in LANGUAGE_IDS:
            raise ValueError(f"Unknown language {submission.language} for submission {submission.id}!")
        if submission.status not in JUDGEMENT_ID_BY_STATUS:
            raise ValueError(f"Unknown status {submission.status} for submission {submission.id}!")

        submitted_at = format_ms_to_time(settings.start_ms + submission.timestamp)
        contest_time = calc_ms_time_diff(0, submission.timestamp)
        emit(
            "submissions",
            {
                "id": submission.id,
                "team_id": submission.team_id,
                "problem_id": submission.problem_id,
                "language_id": submission.language,
                "time": submitted_at,
                "contest_time": contest_time,
            },
            submission.id,
        )

        judgement_id = JUDGEMENT_ID_BY_STATUS[submission.status]
        if judgement_id is None:  # not judged yet
            continue
        emit(
            "judgements",
            {
                "id": f"j-{submission.id}",
                "submission_id": submission.id,
                "judgement_type_id": judgement_id,
                "start_time": submitted_at,
                "start_contest_time": contest_time,
                "end_time": submitted_at,
                "end_contest_time": contest_time,
            },
            f"j-{submission.id}",
        )

    return events
