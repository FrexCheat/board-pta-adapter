import hashlib
import time

import pendulum

from adapter.config import Config
from adapter.pta.client import PTAClient
from adapter.roster import read_xcpcio_roster
from adapter.xcpcio.models import Image, Organization, Submission, Team

LANGUAGE_MAPPING = {
    "GCC": "C",
    "CLANG": "C",
    "MODERN_GCC": "C",
    "GXX": "CPP",
    "CLANGXX": "CPP",
    "PYPY3": "PYTHON",
    "PYTHON3": "PYTHON",
    "PYTHON2": "PYTHON",
    "JAVAC": "JAVA",
}

STATUS_MAPPING = {
    "WAITING": "WAITING",
    "PENDING": "PENDING",
    "JUDGING": "JUDGING",
    "RUNNING": "RUNNING",
    "ACCEPTED": "ACCEPTED",
    "WRONG_ANSWER": "WRONG_ANSWER",
    "COMPILE_ERROR": "COMPILATION_ERROR",
    "RUNTIME_ERROR": "RUNTIME_ERROR",
    "SEGMENTATION_FAULT": "RUNTIME_ERROR",
    "NON_ZERO_EXIT_CODE": "RUNTIME_ERROR",
    "FLOAT_POINT_EXCEPTION": "RUNTIME_ERROR",
    "TIME_LIMIT_EXCEEDED": "TIME_LIMIT_EXCEEDED",
    "MEMORY_LIMIT_EXCEEDED": "MEMORY_LIMIT_EXCEEDED",
    "OUTPUT_LIMIT_EXCEEDED": "OUTPUT_LIMIT_EXCEEDED",
    "PRESENTATION_ERROR": "PRESENTATION_ERROR",
}


class XCPCIOAdapter:
    def __init__(self, config: Config):
        self.config = config
        self.pta_client = PTAClient(
            pta_session=config.pta.pta_session,
            problem_set_id=config.pta.problem_set_id,
        )

    @staticmethod
    def get_languages(language: str) -> str:
        return LANGUAGE_MAPPING.get(language, "UNKNOWN")

    @staticmethod
    def get_status(status: str) -> str:
        return STATUS_MAPPING.get(status, "UNKNOWN")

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

    def get_submissions(self) -> tuple[list[Submission], list[Submission]]:
        submissions: list[Submission] = []
        submissions_unfrozen: list[Submission] = []

        contest_info = self.pta_client.fetch_problem_set()
        problem_info = self.pta_client.fetch_problem_types()

        start_time = pendulum.parse(contest_info.problemSet.startAt)
        end_time = pendulum.parse(contest_info.problemSet.endAt)
        frozen_time = end_time.subtract(seconds=self.config.xcpcio.config.frozen_time)
        problem_mapping = {problem.id: problem.problemPoolIndex - 1 for problem in problem_info.labels}

        before = None
        while True:
            submissions_info = self.pta_client.fetch_submissions(before=before, limit=200)
            exam_member_by_user_id = submissions_info.examMemberByUserId
            student_user_by_id = submissions_info.studentUserById
            for submission in submissions_info.submissions:
                submit_at = pendulum.parse(submission.submitAt)
                unfrozen = Submission(
                    id=submission.id,
                    team_id=student_user_by_id[exam_member_by_user_id[submission.userId].studentUserId].studentNumber,
                    problem_id=problem_mapping[submission.problemSetProblemId],
                    timestamp=int((submit_at - start_time).total_seconds() * 1000),
                    status=self.get_status(submission.status),
                    language=self.get_languages(submission.compiler),
                )
                submissions_unfrozen.append(unfrozen)
                submissions.append(
                    unfrozen.model_copy(update={"status": "FROZEN"}) if submit_at > frozen_time else unfrozen
                )

            if not submissions_info.hasBefore:
                return submissions, submissions_unfrozen
            before = submissions_info.submissions[-1].id
            time.sleep(1)
