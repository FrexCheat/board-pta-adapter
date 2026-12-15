from functools import cached_property

from adapter.config import Config
from adapter.gplt.models import Contest, Problem, Student, Submission, Team
from adapter.pta.client import PTAClient
from adapter.pta.feed import SubmissionFeed
from adapter.roster import GPLTRosterRow, read_gplt_roster


class GPLTAdapter:
    def __init__(self, config: Config):
        self.config = config
        self.settings = config.require_gplt()
        self.pta_client = PTAClient(
            pta_session=config.pta.pta_session,
            problem_set_id=config.pta.problem_set_id,
            request_interval=config.pta.request_interval,
        )
        self.feed = SubmissionFeed(
            self.pta_client,
            refresh_batch=config.pta.refresh_batch,
            full_resync_interval=config.full_resync_interval,
        )

    @cached_property
    def roster(self) -> list[GPLTRosterRow]:
        """The roster sheet, read once per run."""
        return read_gplt_roster(self.settings.excel_path, self.settings.sheet_name)

    def get_problems(self) -> dict[str, Problem]:
        """The contest's problems keyed by PTA problem id, in problem pool order."""
        ordered = sorted(self.pta_client.fetch_problems().labels, key=lambda problem: problem.problemPoolIndex)
        return {
            problem.id: Problem(
                id=str(problem.problemPoolIndex - 1),
                label=problem.display_label,
                score=problem.score,
            )
            for problem in ordered
        }

    def get_contest(self) -> Contest:
        problem_set = self.pta_client.fetch_problem_set()
        return Contest(
            title=problem_set.problemSet.name,
            start_time=self.settings.start_ms,
            end_time=self.settings.end_ms,
            standard_1=self.settings.standard_1,
            standard_2=self.settings.standard_2,
            problems=list(self.get_problems().values()),
        )

    def get_students(self) -> list[Student]:
        return [
            Student.model_validate(
                {
                    "id": row.student_id,
                    "team_id": row.team_id,
                    "name": row.name,
                    "school": row.school,
                    "college": row.college,
                    "class": row.class_name,
                }
            )
            for row in self.roster
        ]

    def get_teams(self) -> list[Team]:
        first_row_by_team_id = {}
        for row in self.roster:
            first_row_by_team_id.setdefault(row.team_id, row)
        return [
            Team.model_validate(
                {
                    "id": row.team_id,
                    "name": row.team_name,
                    "school": row.school,
                    "college": row.college,
                    "class": row.class_name,
                }
            )
            for row in first_row_by_team_id.values()
        ]

    def get_submissions(self, problems: dict[str, Problem]) -> list[Submission]:
        """Every submission, newest first, kept current incrementally."""
        start_ms = self.settings.start_ms
        submissions = []
        for record in self.feed.poll():
            problem = problems.get(record.problem_id)
            if problem is None:
                raise ValueError(
                    f"submission {record.id} is for problem {record.problem_id}, which the contest does not list"
                )
            submissions.append(
                Submission(
                    id=record.id,
                    student_id=record.student_number,
                    problem_id=problem.id,
                    timestamp=record.ms_since(start_ms),
                    status=record.status,
                    score=record.score,
                )
            )
        return submissions
