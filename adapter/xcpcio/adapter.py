import hashlib
import string
from functools import cached_property

from adapter.config import Config
from adapter.pta.client import PTAClient
from adapter.pta.feed import SubmissionFeed
from adapter.pta.models import SubmissionRecord
from adapter.roster import XCPCIORosterRow, read_xcpcio_roster
from adapter.xcpcio.models import Image, Organization, Problem, Submission, Team


class XCPCIOAdapter:
    def __init__(self, config: Config):
        self.config = config
        self.settings = config.require_xcpcio()
        self.pta_client = PTAClient(
            pta_session=config.pta.pta_session,
            problem_set_id=config.pta.problem_set_id,
            request_interval=config.pta.request_interval,
        )
        self.feed = SubmissionFeed(
            self.pta_client,
            refresh_batch=config.pta.refresh_batch,
            full_resync_interval=config.pta.full_resync_interval,
        )

    @staticmethod
    def _organization_id(school: str) -> str:
        return hashlib.md5(school.encode("utf-8")).hexdigest()[:8]

    @cached_property
    def roster(self) -> list[XCPCIORosterRow]:
        """The roster sheet, read once per run. Every official school has a team in it."""
        rows = read_xcpcio_roster(self.settings.excel_path, self.settings.sheet_name)
        schools = {row.school for row in rows}
        absent = [school for school in self.settings.official_schools if school not in schools]
        if absent:
            raise ValueError(f"official_schools {absent} have no team in {self.settings.excel_path}")
        return rows

    def get_problems(self) -> dict[str, Problem]:
        """The contest's problems keyed by PTA problem id, in problem pool order."""
        ordered = sorted(self.pta_client.fetch_problems().labels, key=lambda problem: problem.problemPoolIndex)
        colors = self.settings.balloon_color
        if len(ordered) != len(colors):
            raise ValueError(f"PTA lists {len(ordered)} problems, balloon_color lists {len(colors)}")
        return {
            problem.id: Problem(
                id=str(problem.problemPoolIndex - 1),
                ordinal=problem.problemPoolIndex,
                name=problem.title,
                label=string.ascii_uppercase[problem.problemPoolIndex - 1],
                rgb=colors[problem.problemPoolIndex - 1],
            )
            for problem in ordered
        }

    def get_languages(self) -> list[str]:
        """The languages the problem set configures, in PTA compiler order."""
        return self.pta_client.fetch_problem_set().problemSet.problemSetConfig.compilers

    def get_board_config(self) -> dict:
        """The board's config.json payload, its problems resolved from PTA."""
        return self.settings.board_config(
            [
                {"id": problem.id, "label": problem.label, "balloon_color": {"background_color": problem.rgb}}
                for problem in self.get_problems().values()
            ]
        )

    def get_organizations(self) -> list[Organization]:
        organizations: list[Organization] = []
        for school in dict.fromkeys(row.school for row in self.roster):
            organization_id = self._organization_id(school)
            organizations.append(
                Organization(
                    id=organization_id,
                    name=school,
                    logo=Image(url=f"{self.settings.contest_path}/assets/logos/{organization_id}.png"),
                )
            )

        return organizations

    def get_teams(self) -> list[Team]:
        official = set(self.settings.official_schools)
        teams: list[Team] = []
        for row in self.roster:
            team_kwargs = {
                "id": row.team_id,
                "name": row.team_name,
                "organization_id": self._organization_id(row.school),
                "group": ["official" if row.school in official else "unofficial"],
                "members": list(row.members),
            }
            if row.room is not None and row.seat is not None:
                team_kwargs["location"] = f"{row.room}-{row.seat}"
            teams.append(Team(**team_kwargs))

        return teams

    def _submission(self, record: SubmissionRecord, problems: dict[str, Problem]) -> Submission:
        problem = problems.get(record.problem_id)
        if problem is None:
            raise ValueError(
                f"submission {record.id} is for problem {record.problem_id}, which the contest does not list"
            )
        return Submission(
            id=record.id,
            team_id=record.student_number,
            problem_id=problem.id,
            timestamp=record.ms_since(self.settings.start_ms),
            status=Submission.to_status(record.status),
            language=record.compiler,
        )

    def get_submissions(self, problems: dict[str, Problem]) -> tuple[list[Submission], list[Submission]]:
        """The submissions, incrementally kept current: frozen (as shown during the freeze) and unfrozen."""
        unfrozen = [self._submission(record, problems) for record in self.feed.poll()]
        frozen = [
            submission.model_copy(update={"status": "FROZEN"})
            if self.settings.start_ms + submission.timestamp > self.settings.freeze_ms
            else submission
            for submission in unfrozen
        ]
        return frozen, unfrozen

    def get_all_submissions(self, problems: dict[str, Problem]) -> list[Submission]:
        """Every submission as PTA reports it now, read in full; the CDP is a one-off, so it skips the feed."""
        return [self._submission(record, problems) for record in self.pta_client.fetch_all_submissions().submissions]
