from pydantic import BaseModel, Field


class Problem(BaseModel):
    id: str  # problem pool index - 1, as a string
    label: str  # PTA's own label (e.g. L1-1, 7-2)
    score: int


class Contest(BaseModel):
    title: str
    start_time: int  # epoch milliseconds
    end_time: int  # epoch milliseconds
    standard_1: int
    standard_2: int
    problems: list[Problem]


class Student(BaseModel):
    id: str
    team_id: str
    name: str
    school: str
    college: str | None = None
    class_: str | None = Field(..., alias="class")


class Team(BaseModel):
    id: str
    name: str
    school: str
    college: str | None = None
    class_: str | None = Field(..., alias="class")


class Submission(BaseModel):
    """One submission by one student; the board scores a student's problem by their best `score`."""

    id: str
    student_id: str
    problem_id: str  # problem pool index - 1, as a string
    timestamp: int  # milliseconds since the contest started
    status: str  # PTA's own status code
    score: int
