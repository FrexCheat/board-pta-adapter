from dataclasses import dataclass
from pathlib import Path

from adapter.roster.cells import Column, read_rows


@dataclass(frozen=True, slots=True)
class GPLTRosterRow:
    student_id: str
    team_id: str
    name: str
    team_name: str
    school: str
    college: str | None
    class_name: str | None


# GPLT sheet: 学号, 队伍号, 姓名, 学校, 队伍名称, 学院, 班级 (column positions; header text is not checked).
COLUMNS = (
    Column("student_id", "学号", 0, required=True, unique=True),
    Column("team_id", "队伍号", 1, required=True),
    Column("name", "姓名", 2, required=True),
    Column("school", "学校", 3, required=True),
    Column("team_name", "队伍名称", 4, required=True),
    Column("college", "学院", 5),
    Column("class_name", "班级", 6),
)


def read_gplt_roster(path: str | Path, sheet_name: str) -> list[GPLTRosterRow]:
    return [GPLTRosterRow(**row) for row in read_rows(path, sheet_name, COLUMNS)]
