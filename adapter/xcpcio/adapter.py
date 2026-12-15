import hashlib
from functools import cached_property

from adapter.config import Config
from adapter.judging import to_status
from adapter.pta.client import PTAClient
from adapter.pta.feed import SubmissionFeed
from adapter.pta.models import SubmissionRecord
from adapter.roster import XCPCIORosterRow, read_xcpcio_roster
from adapter.xcpcio.languages import to_language
from adapter.xcpcio.models import Image, Organization, Submission, Team
from adapter.xcpcio.snapshot import ContestSnapshot, build_snapshot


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
            full_resync_interval=config.full_resync_interval,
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

    def get_snapshot(self) -> ContestSnapshot:
        return build_snapshot(self.config, self.pta_client.fetch_problem_types())

    @staticmethod
    def _submission(record: SubmissionRecord, snapshot: ContestSnapshot) -> Submission:
        problem = snapshot.problems.get(record.problem_id)
        if problem is None:
            raise ValueError(
                f"submission {record.id} is for problem {record.problem_id}, which the contest does not list"
            )
        return Submission(
            id=record.id,
            team_id=record.student_number,
            problem_id=problem.id,
            timestamp=record.ms_since(snapshot.start_ms),
            status=to_status(record.status),
            language=to_language(record.compiler),
        )

    def get_submissions(self, snapshot: ContestSnapshot) -> tuple[list[Submission], list[Submission]]:
        """The submissions, incrementally kept current: frozen (as shown during the freeze) and unfrozen."""
        unfrozen = [self._submission(record, snapshot) for record in self.feed.poll()]
        frozen = [
            submission.model_copy(update={"status": "FROZEN"})
            if snapshot.start_ms + submission.timestamp > snapshot.freeze_ms
            else submission
            for submission in unfrozen
        ]
        return frozen, unfrozen

    def get_all_submissions(self, snapshot: ContestSnapshot) -> list[Submission]:
        """Every submission as PTA reports it now, read in full; the CDP is a one-off, so it skips the feed."""
        return [self._submission(record, snapshot) for record in self.pta_client.fetch_all_submissions().submissions]
