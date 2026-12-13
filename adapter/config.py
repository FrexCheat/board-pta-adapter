from datetime import datetime
from pathlib import Path

import pendulum
import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

CONTEST_TIMEZONE = pendulum.timezone("Asia/Shanghai")


class PTAConfig(BaseModel):
    pta_session: str
    problem_set_id: str


class GPLTConfig(BaseModel):
    output_dir: str
    excel_path: str
    sheet_name: str
    standard_1: int
    standard_2: int


class XCPCIOContestConfig(BaseModel):
    contest_name: str
    # Written by hand as `YYYY-MM-DD HH:mm:ss`; a time without an offset is Asia/Shanghai time.
    start_time: datetime
    end_time: datetime
    penalty: int  # seconds
    frozen_time: int  # seconds
    problem_id: list[str]
    balloon_color: list[dict]
    options: dict
    organizations: dict
    logo: dict
    status_time_display: dict
    group: dict
    medal: dict

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def _reject_timestamps(cls, value):
        if isinstance(value, (int, float)):
            raise ValueError("write the time as 'YYYY-MM-DD HH:mm:ss', not as a timestamp")  # noqa: TRY004
        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def _localize(cls, value: datetime) -> datetime:
        return value if value.tzinfo is not None else value.replace(tzinfo=CONTEST_TIMEZONE)

    @model_validator(mode="after")
    def _problem_lists_match(self):
        if len(self.problem_id) != len(self.balloon_color):
            raise ValueError(
                f"problem_id lists {len(self.problem_id)} problems but balloon_color lists {len(self.balloon_color)}"
            )
        return self

    @property
    def start_ms(self) -> int:
        return round(self.start_time.timestamp() * 1000)

    @property
    def end_ms(self) -> int:
        return round(self.end_time.timestamp() * 1000)

    def board_config(self) -> dict:
        """The payload of the board's config.json, whose contest times are millisecond timestamps."""
        payload = self.model_dump()
        payload["start_time"] = self.start_ms
        payload["end_time"] = self.end_ms
        return payload


class XCPCIOConfig(BaseModel):
    output_dir: str
    excel_path: str
    sheet_name: str
    contest_path: str
    unfrozen_path: str
    official_schools: list[str] = Field(default_factory=list)
    config: XCPCIOContestConfig


class Config(BaseModel):
    sync_interval: int
    pta: PTAConfig
    gplt: GPLTConfig
    xcpcio: XCPCIOConfig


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
