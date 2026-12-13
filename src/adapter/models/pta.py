from pydantic import BaseModel, ConfigDict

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

    id: str
    label: str
    score: int
    problemPoolIndex: int
    title: str
    type: str

    @property
    def display_label(self) -> str:
        return self.label or f"{PROBLEM_TYPE_ORDINALS[self.type]}-{self.problemPoolIndex}"


class ProblemTypes(BaseModel):
    model_config = ConfigDict(extra="allow")

    labels: list[Problem]


class CommonRanking(BaseModel):
    model_config = ConfigDict(extra="allow")

    user: ExamUser
    # PTA serializes scores as floats (e.g. 290.0); integral values validate as int.
    totalScore: int
    # Only problems the user submitted to; {} when the user has no submissions.
    problemScoreByProblemSetProblemId: dict[str, int]


class CommonRankings(BaseModel):
    model_config = ConfigDict(extra="allow")

    total: int
    studentUserById: dict[str, StudentUser]
    commonRankings: list[CommonRanking]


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
    compiler: str


class Submissions(BaseModel):
    model_config = ConfigDict(extra="allow")

    submissions: list[Submission]
    hasBefore: bool
    examMemberByUserId: dict[str, ExamUser]
    studentUserById: dict[str, StudentUser]
