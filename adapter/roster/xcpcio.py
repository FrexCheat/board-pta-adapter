from dataclasses import dataclass
from pathlib import Path

from adapter.roster.cells import Column, read_rows


@dataclass(frozen=True, slots=True)
class XCPCIORosterRow:
    room: str | None
    seat: str | None
    team_id: str
    team_name: str
    school: str
    members: tuple[str, ...]


# XCPCIO sheet: 考场, 座位号, 账号, 队伍名称, 学校, 队员1, 队员2, 队员3 (column positions; header text is not checked).
COLUMNS = (
    Column("room", "考场", 0),
    Column("seat", "座位号", 1),
    Column("team_id", "账号", 2, required=True, unique=True),
    Column("team_name", "队伍名称", 3, required=True),
    Column("school", "学校", 4, required=True),
    Column("member_1", "队员1", 5),
    Column("member_2", "队员2", 6),
    Column("member_3", "队员3", 7),
)


def read_xcpcio_roster(path: str | Path, sheet_name: str) -> list[XCPCIORosterRow]:
    rows = []
    for row in read_rows(path, sheet_name, COLUMNS):
        members = (row["member_1"], row["member_2"], row["member_3"])
        rows.append(
            XCPCIORosterRow(
                room=row["room"],
                seat=row["seat"],
                team_id=row["team_id"],
                team_name=row["team_name"],
                school=row["school"],
                members=tuple(member for member in members if member is not None),
            )
        )
    return rows
