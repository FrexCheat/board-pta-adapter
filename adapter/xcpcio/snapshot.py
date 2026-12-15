import string
from dataclasses import dataclass

from adapter.config import Config
from adapter.pta.models import ProblemTypes


@dataclass(frozen=True)
class SnapshotProblem:
    id: int  # problem pool index - 1, the id run.json uses; the CDP writes it as a string
    ordinal: int
    name: str
    label: str  # A, B, ... in problem pool order
    rgb: str  # the balloon's background color, #rrggbb


@dataclass(frozen=True)
class ContestSnapshot:
    """The contest as one run sees it: config.yaml's clock and PTA's problems, resolved once."""

    contest_id: str
    name: str
    start_ms: int
    end_ms: int
    freeze_ms: int
    freeze_duration_ms: int
    penalty_seconds: int
    groups: dict[str, str]
    problems: dict[str, SnapshotProblem]  # by PTA problem id, in problem pool order


def build_snapshot(config: Config, problem_types: ProblemTypes) -> ContestSnapshot:
    contest = config.require_xcpcio()
    pool_indexes = sorted(problem.problemPoolIndex for problem in problem_types.labels)
    expected = list(range(1, len(contest.problem_id) + 1))
    if pool_indexes != expected:
        raise ValueError(
            f"PTA problem pool indexes {pool_indexes} do not match config problem_id/balloon_color, "
            f"which list {len(contest.problem_id)} problems (pool indexes {expected})"
        )

    freeze_duration_ms = contest.frozen_time * 1000
    return ContestSnapshot(
        contest_id=config.pta.problem_set_id,
        name=contest.contest_name,
        start_ms=contest.start_ms,
        end_ms=contest.end_ms,
        freeze_ms=contest.end_ms - freeze_duration_ms,
        freeze_duration_ms=freeze_duration_ms,
        penalty_seconds=contest.penalty,
        groups=dict(contest.group),
        problems={
            problem.id: SnapshotProblem(
                id=problem.problemPoolIndex - 1,
                ordinal=problem.problemPoolIndex,
                name=problem.title,
                label=string.ascii_uppercase[problem.problemPoolIndex - 1],
                rgb=contest.balloon_color[problem.problemPoolIndex - 1].background_color,
            )
            for problem in sorted(problem_types.labels, key=lambda problem: problem.problemPoolIndex)
        },
    )
