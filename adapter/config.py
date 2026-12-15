import string
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from adapter.utils import CONTEST_TIMEZONE

OWNED_KEYS = (
    "contest_name",
    "start_time",
    "end_time",
    "penalty",
    "frozen_time",
    "problems",
    "group",
    "freeze_time",
    "problem_id",
    "balloon_color",
)

# Directories of output_dir that xcpcio-cdp writes or reads, so the unfrozen board cannot use them.
CDP_DIRECTORIES = ("cdp", "logos")

# run.json timestamps are milliseconds; config.json tells the board so.
SUBMISSION_TIMESTAMP_UNIT = "millisecond"


class Section(BaseModel):
    """A mapping in config.yaml. A key it does not declare fails the load: it is most likely a typo."""

    model_config = ConfigDict(extra="forbid")


class PTAConfig(Section):
    pta_session: str
    problem_set_id: str
    request_interval: float = Field(default=0.5, ge=0)  # seconds between two PTA requests
    refresh_batch: int = Field(default=30, ge=0)  # unjudged submissions re-read per sync cycle


class ContestClock(Section):
    """Validation and millisecond access for a board section's `start_time` and `end_time`.

    Written by hand as `YYYY-MM-DD HH:mm:ss`; a time without an offset is Asia/Shanghai time. The end comes after
    the start.
    """

    @field_validator("start_time", "end_time", mode="before", check_fields=False)
    @classmethod
    def _reject_timestamps(cls, value):
        if isinstance(value, (int, float)):
            raise ValueError("write the time as 'YYYY-MM-DD HH:mm:ss', not as a timestamp")  # noqa: TRY004
        return value

    @field_validator("start_time", "end_time", check_fields=False)
    @classmethod
    def _localize(cls, value: datetime) -> datetime:
        return value if value.tzinfo is not None else value.replace(tzinfo=CONTEST_TIMEZONE)

    @model_validator(mode="after")
    def _ends_after_it_starts(self):
        if self.end_time <= self.start_time:
            raise ValueError(f"end_time {self.end_time} is not after start_time {self.start_time}")
        return self

    @property
    def start_ms(self) -> int:
        return round(self.start_time.timestamp() * 1000)

    @property
    def end_ms(self) -> int:
        return round(self.end_time.timestamp() * 1000)


class GPLTConfig(ContestClock):
    output_dir: str
    excel_path: str
    sheet_name: str
    start_time: datetime
    end_time: datetime
    standard_1: int = Field(ge=0)
    standard_2: int = Field(ge=0)


HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]


class XCPCIOConfig(ContestClock):
    """The XCPCIO board: where its files go, and the contest as the adapter reads it.

    The board's config.json is this section's own keys (contest times in milliseconds, `problems` adapted from
    PTA's problem set and coloured by `balloon_color`), then `extend` as written, with `submission_timestamp_unit`
    added to `options`.
    """

    output_dir: str
    excel_path: str
    sheet_name: str
    contest_path: str
    unfrozen_prefix: str
    official_schools: list[str]
    contest_name: str
    start_time: datetime
    end_time: datetime
    penalty: int = Field(ge=0)
    frozen_time: int = Field(ge=0)
    balloon_color: list[HexColor] = Field(min_length=1)
    group: dict[str, str]
    extend: dict[str, Any] = Field(default_factory=dict)

    @field_validator("unfrozen_prefix")
    @classmethod
    def _unfrozen_board_has_its_own_directory(cls, value: str) -> str:
        if value in {"", ".", ".."} or "/" in value or "\\" in value:
            raise ValueError("must be the name of one directory inside output_dir, not a path")
        if value in CDP_DIRECTORIES:
            raise ValueError(f"'{value}' is a directory xcpcio-cdp uses inside output_dir")
        return value

    @field_validator("penalty")
    @classmethod
    def _penalty_is_whole_minutes(cls, value: int) -> int:
        if value % 60:
            raise ValueError(f"{value} seconds is not a whole number of minutes, which the CDP's penalty_time counts")
        return value

    @field_validator("balloon_color")
    @classmethod
    def _problems_fit_the_labels(cls, value: list[str]) -> list[str]:
        if len(value) > len(string.ascii_uppercase):
            raise ValueError(f"lists {len(value)} problems; they are labelled A to Z, so 26 at most")
        return value

    @field_validator("extend")
    @classmethod
    def _extend_leaves_the_adapter_keys_alone(cls, value: dict[str, Any]) -> dict[str, Any]:
        owned = [key for key in OWNED_KEYS if key in value]
        if owned:
            raise ValueError(f"sets {owned}, which the adapter reads or derives from the xcpcio section's own keys")
        options = value.get("options", {})
        if not isinstance(options, dict):
            raise ValueError("options must be a mapping")  # noqa: TRY004
        if "submission_timestamp_unit" in options:
            raise ValueError(
                f"sets options.submission_timestamp_unit; the adapter writes '{SUBMISSION_TIMESTAMP_UNIT}'"
            )
        return value

    @model_validator(mode="after")
    def _groups_cover_team_kinds(self):
        missing = [key for key in ("official", "unofficial") if key not in self.group]
        if missing:
            raise ValueError(f"group must name the team groups 'official' and 'unofficial'; missing {missing}")
        return self

    @model_validator(mode="after")
    def _freeze_fits_the_contest(self):
        if self.frozen_time * 1000 > self.end_ms - self.start_ms:
            raise ValueError(
                f"frozen_time {self.frozen_time}s is longer than the contest ({(self.end_ms - self.start_ms) // 1000}s)"
            )
        return self

    @property
    def freeze_ms(self) -> int:
        """When the board freezes: `frozen_time` seconds before the end."""
        return self.end_ms - self.frozen_time * 1000

    @property
    def freeze_duration_ms(self) -> int:
        return self.frozen_time * 1000

    def board_config(self, problems: list[dict]) -> dict:
        """The payload of the board's config.json; `problems` are its problems, in problem pool order."""
        payload = {
            "contest_name": self.contest_name,
            "start_time": self.start_ms,
            "end_time": self.end_ms,
            "penalty": self.penalty,
            "frozen_time": self.frozen_time,
            "problems": problems,
            "group": dict(self.group),
            **self.extend,
        }
        payload["options"] = {**payload.pop("options", {}), "submission_timestamp_unit": SUBMISSION_TIMESTAMP_UNIT}
        return payload


class Config(Section):
    sync_interval: int = Field(gt=0)  # seconds between two sync cycles
    full_resync_interval: int = Field(default=600, ge=0)  # seconds; 0 never re-reads submissions already seen
    pta: PTAConfig
    gplt: GPLTConfig | None = None
    xcpcio: XCPCIOConfig | None = None

    @model_validator(mode="after")
    def _unjudged_submissions_are_read_again(self):
        if self.pta.refresh_batch == 0 and self.full_resync_interval == 0:
            raise ValueError(
                "pta.refresh_batch 0 with full_resync_interval 0 never updates a submission PTA had not judged yet"
            )
        return self

    def require_gplt(self) -> GPLTConfig:
        if self.gplt is None:
            raise ValueError("config.yaml has no 'gplt' section, which the gplt commands need")
        return self.gplt

    def require_xcpcio(self) -> XCPCIOConfig:
        if self.xcpcio is None:
            raise ValueError("config.yaml has no 'xcpcio' section, which the xcpcio commands need")
        return self.xcpcio


def load_config(path: str | Path = "config.yaml") -> Config:
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if raw is None:
        raise ValueError(f"Config file is empty: {config_path}")
    if not isinstance(raw, dict):
        raise TypeError(f"Config file must contain a YAML mapping: {config_path}")

    return Config.model_validate(raw)
