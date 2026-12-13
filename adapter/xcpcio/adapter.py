import hashlib
import time

import pendulum

from adapter.config import Config
from adapter.pta.client import PTAClient
from adapter.roster import read_xcpcio_roster
from adapter.xcpcio.judging import to_language, to_status
from adapter.xcpcio.models import Image, Organization, Submission, Team
from adapter.xcpcio.snapshot import ContestSnapshot, build_snapshot


class XCPCIOAdapter:
    def __init__(self, config: Config):
        self.config = config
        self.pta_client = PTAClient(
            pta_session=config.pta.pta_session,
            problem_set_id=config.pta.problem_set_id,
        )

    @staticmethod
    def _organization_id(school: str) -> str:
        return hashlib.md5(school.encode("utf-8")).hexdigest()[:8]

    def _team_group(self, school: str) -> list[str]:
        official_schools = set(self.config.xcpcio.official_schools)
        if school in official_schools:
            return ["official"]
        return ["unofficial"]

    def get_organizations(self) -> list[Organization]:
        rows = read_xcpcio_roster(self.config.xcpcio.excel_path, self.config.xcpcio.sheet_name)
        organizations: list[Organization] = []
        for school in dict.fromkeys(row.school for row in rows):
            organization_id = self._organization_id(school)
            organizations.append(
                Organization(
                    id=organization_id,
                    name=school,
                    logo=Image(url=f"{self.config.xcpcio.contest_path}/assets/logos/{organization_id}.png"),
                )
            )

        return organizations

    def get_teams(self) -> list[Team]:
        rows = read_xcpcio_roster(self.config.xcpcio.excel_path, self.config.xcpcio.sheet_name)
        teams: list[Team] = []
        for row in rows:
            team_kwargs = {
                "id": row.team_id,
                "name": row.team_name,
                "organization_id": self._organization_id(row.school),
                "group": self._team_group(row.school),
                "members": list(row.members),
            }
            if row.room is not None and row.seat is not None:
                team_kwargs["location"] = f"{row.room}-{row.seat}"
            teams.append(Team(**team_kwargs))

        return teams

    def get_snapshot(self) -> ContestSnapshot:
        return build_snapshot(self.config, self.pta_client.fetch_problem_types())

    def get_submissions(self, snapshot: ContestSnapshot) -> tuple[list[Submission], list[Submission]]:
        submissions: list[Submission] = []
        submissions_unfrozen: list[Submission] = []

        before = None
        while True:
            submissions_info = self.pta_client.fetch_submissions(before=before, limit=200)
            exam_member_by_user_id = submissions_info.examMemberByUserId
            student_user_by_id = submissions_info.studentUserById
            for submission in submissions_info.submissions:
                submit_ms = round(pendulum.parse(submission.submitAt).timestamp() * 1000)
                unfrozen = Submission(
                    id=submission.id,
                    team_id=student_user_by_id[exam_member_by_user_id[submission.userId].studentUserId].studentNumber,
                    problem_id=snapshot.problems[submission.problemSetProblemId].id,
                    timestamp=submit_ms - snapshot.start_ms,
                    status=to_status(submission.status),
                    language=to_language(submission.compiler),
                )
                submissions_unfrozen.append(unfrozen)
                submissions.append(
                    unfrozen.model_copy(update={"status": "FROZEN"}) if submit_ms > snapshot.freeze_ms else unfrozen
                )

            if not submissions_info.hasBefore:
                return submissions, submissions_unfrozen
            before = submissions_info.submissions[-1].id
            time.sleep(1)
