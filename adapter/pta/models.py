from dataclasses import dataclass

import pendulum
from pydantic import BaseModel, ConfigDict

from adapter.utils import format_ms_to_time

# PTA's web UI labels a problem without a custom label as `<type ordinal>-<problem pool index>`, e.g. "7-1".
PROBLEM_TYPE_ORDINALS = {
    "TRUE_OR_FALSE": 1,
    "MULTIPLE_CHOICE": 2,
    "MULTIPLE_CHOICE_MORE_THAN_ONE_ANSWER": 3,
    "FILL_IN_THE_BLANK": 4,
    "FILL_IN_THE_BLANK_FOR_PROGRAMMING": 5,
    "CODE_COMPLETION": 6,
    "PROGRAMMING": 7,
    "SUBJECTIVE": 8,
    "MULTIPLE_FILE": 9,
    "SQL_PROGRAMMING": 10,
    "SCRATCH": 13,
    "CHOICE_BLANK": 14,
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
        return self.label or f"{PROBLEM_TYPE_ORDINALS[self.type]}-{self.problemPoolIndex}"


class ProblemTypes(BaseModel):
    model_config = ConfigDict(extra="allow")

    labels: list[Problem]


class ProblemSetDetail(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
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
