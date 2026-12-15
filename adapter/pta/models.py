from dataclasses import dataclass
from typing import NamedTuple

import pendulum
from pydantic import BaseModel, ConfigDict

from adapter.utils import format_ms_to_time

UNKNOWN = "UNKNOWN"


class Status(NamedTuple):
    xcpcio_status: str
    judgement_id: str | None


# PTA submission status → XCPCIO status and CDP judgement ID; None while the submission is not judged yet.
STATUSES = {
    "WAITING": Status("WAITING", None),
    "PENDING": Status("PENDING", None),
    "JUDGING": Status("JUDGING", None),
    "COMPILING": Status("COMPILING", None),
    "RUNNING": Status("RUNNING", None),
    "ACCEPTED": Status("ACCEPTED", "AC"),
    "WRONG_ANSWER": Status("WRONG_ANSWER", "WA"),
    "PARTIAL_ACCEPTED": Status("WRONG_ANSWER", "WA"),
    "MULTIPLE_ERROR": Status("WRONG_ANSWER", "WA"),
    "COMPILE_ERROR": Status("COMPILATION_ERROR", "CE"),
    "RUNTIME_ERROR": Status("RUNTIME_ERROR", "RTE"),
    "SEGMENTATION_FAULT": Status("RUNTIME_ERROR", "RTE"),
    "NON_ZERO_EXIT_CODE": Status("RUNTIME_ERROR", "RTE"),
    "FLOAT_POINT_EXCEPTION": Status("RUNTIME_ERROR", "RTE"),
    "TIME_LIMIT_EXCEEDED": Status("TIME_LIMIT_EXCEEDED", "TLE"),
    "MEMORY_LIMIT_EXCEEDED": Status("MEMORY_LIMIT_EXCEEDED", "MLE"),
    "OUTPUT_LIMIT_EXCEEDED": Status("OUTPUT_LIMIT_EXCEEDED", "OLE"),
    "PRESENTATION_ERROR": Status("PRESENTATION_ERROR", "PE"),
}


class ExamUser(BaseModel):
    examId: str
    userId: str
    userGroupId: str
    studentUserId: str


class StudentUser(BaseModel):
    studentNumber: str
    name: str
    id: str


class Problem(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str  # PTA's problem id
    label: str
    score: int
    problemPoolIndex: int  # 1-based index in the problem pool; outputs use it - 1 as the problem id
    title: str
    type: str

    @property
    def display_label(self) -> str:
        # PTA's web UI labels an unlabeled programming problem as `7-<problem pool index>`.
        return self.label or f"7-{self.problemPoolIndex}"


class ProblemTypes(BaseModel):
    model_config = ConfigDict(extra="allow")

    labels: list[Problem]


class ProblemSetConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    compilers: list[str]


class ProblemSetDetail(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    problemSetConfig: ProblemSetConfig
    startAt: str
    endAt: str


class ProblemSet(BaseModel):
    model_config = ConfigDict(extra="allow")

    problemSet: ProblemSetDetail


class Submission(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    userId: str
    problemSetProblemId: str
    submitAt: str
    status: str
    # PTA serializes scores as floats (e.g. 20.0); integral values validate as int.
    score: int
    compiler: str
    previewSubmission: bool


class Submissions(BaseModel):
    model_config = ConfigDict(extra="allow")

    submissions: list[Submission]
    hasBefore: bool
    hasAfter: bool
    examMemberByUserId: dict[str, ExamUser]
    studentUserById: dict[str, StudentUser]


class SubmissionDetail(BaseModel):
    """`/api/submissions/<id>`: one submission with its owner."""

    model_config = ConfigDict(extra="allow")

    submission: Submission
    studentUser: StudentUser


@dataclass(frozen=True, slots=True)
class SubmissionRecord:
    """A submission joined to its student number, as the adapters consume it."""

    id: str
    student_number: str
    problem_id: str  # PTA's problem id; adapters map it to the contest problem id (pool index - 1)
    submitted_ms: int  # epoch milliseconds
    status: str  # PTA's own status code
    score: int
    compiler: str

    @classmethod
    def from_wire(cls, submission: Submission, student_number: str) -> SubmissionRecord:
        return cls(
            id=submission.id,
            student_number=student_number,
            problem_id=submission.problemSetProblemId,
            submitted_ms=round(pendulum.parse(submission.submitAt).timestamp() * 1000),
            status=submission.status,
            score=submission.score,
            compiler=submission.compiler,
        )

    def ms_since(self, start_ms: int) -> int:
        """Milliseconds from the contest start to this submission; one made before the start is an error."""
        if self.submitted_ms < start_ms:
            raise ValueError(
                f"submission {self.id} was made at {format_ms_to_time(self.submitted_ms)}, "
                f"before the contest started at {format_ms_to_time(start_ms)}"
            )
        return self.submitted_ms - start_ms


@dataclass(frozen=True, slots=True)
class SubmissionPage:
    """Submissions fetched in one call, newest first.

    `newest_id` and `oldest_id` are the cursor ids of the raw response, so they advance over preview
    submissions that `submissions` leaves out.
    """

    submissions: list[SubmissionRecord]
    newest_id: str | None
    oldest_id: str | None
    has_before: bool
    has_after: bool
