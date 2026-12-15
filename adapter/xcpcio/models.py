from typing import Literal

from pydantic import BaseModel, Field

from adapter.pta.models import STATUSES, UNKNOWN


class Image(BaseModel):
    url: str | None = None
    mime: str | None = None
    base64: str | None = None
    type: Literal["png", "svg", "jpg", "jpeg"] | None = None
    width: int | None = None
    height: int | None = None
    preset: Literal["ICPC", "CCPC", "HUNAN_CPC"] | None = None


class Organization(BaseModel):
    id: str
    name: str
    logo: Image | None = None


class Team(BaseModel):
    id: str
    name: str
    organization_id: str
    group: list[str] = Field(default_factory=list)
    coaches: list[str] | None = None
    members: list[str] = Field(default_factory=list)
    location: str | None = None


class Problem(BaseModel):
    id: str  # problem pool index - 1, as a string
    ordinal: int  # the problem pool index
    name: str  # PTA's problem title
    label: str  # A, B, ... in problem pool order
    rgb: str  # the balloon's background color, #rrggbb


class Submission(BaseModel):
    id: str
    team_id: str
    problem_id: str  # problem pool index - 1, as a string
    timestamp: int
    status: str
    language: str

    @staticmethod
    def to_status(pta_status: str) -> str:
        spec = STATUSES.get(pta_status)
        return UNKNOWN if spec is None else spec.xcpcio_status
