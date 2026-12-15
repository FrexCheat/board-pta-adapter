from pathlib import Path

import pytest
from openpyxl import Workbook

from adapter.gplt.adapter import GPLTAdapter
from adapter.roster import RosterError, read_gplt_roster, read_xcpcio_roster
from adapter.xcpcio.adapter import XCPCIOAdapter

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
GPLT_HEADER = ["学号", "队伍号", "姓名", "学校", "队伍名称", "学院", "班级"]
XCPCIO_HEADER = ["考场", "座位号", "账号", "队伍名称", "学校", "队员1", "队员2", "队员3"]


def write_sheet(path: Path, header: list[str], rows: list[list]) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "template"
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    workbook.save(path)
    return path


def test_numeric_and_padded_cells_become_trimmed_text(tmp_path):
    path = write_sheet(
        tmp_path / "xcpc.xlsx",
        XCPCIO_HEADER,
        [["R1", 12, "  t001 ", "队伍一", "某大学", " 甲 ", None, "  "], ["R1", 13.0, 20250001, "队伍二", "某大学"]],
    )

    first, second = read_xcpcio_roster(path, "template")

    assert (first.room, first.seat, first.team_id, first.members) == ("R1", "12", "t001", ("甲",))
    assert (second.seat, second.team_id, second.members) == ("13", "20250001", ())


def test_blank_seat_leaves_location_out_of_team_json(config, tmp_path):
    config.xcpcio.official_schools = ["某大学"]
    config.xcpcio.excel_path = str(
        write_sheet(
            tmp_path / "xcpc.xlsx",
            XCPCIO_HEADER,
            [["R1", 12, "t001", "队伍一", "某大学"], ["R1", None, "t002", "队伍二", "某大学"]],
        )
    )

    seated, unseated = XCPCIOAdapter(config).get_teams()

    assert seated.model_dump(exclude_unset=True)["location"] == "R1-12"
    assert "location" not in unseated.model_dump(exclude_unset=True)


def test_blank_college_and_class_are_null_not_text(config, tmp_path):
    config.gplt.excel_path = str(
        write_sheet(tmp_path / "gplt.xlsx", GPLT_HEADER, [[20250001, 202501, "甲", "某大学", "队伍一", None, " "]])
    )
    adapter = GPLTAdapter(config)

    (student,) = adapter.get_students()
    (team,) = adapter.get_teams()

    assert student.model_dump(by_alias=True) == {
        "id": "20250001",
        "team_id": "202501",
        "name": "甲",
        "school": "某大学",
        "college": None,
        "class": None,
    }
    assert team.model_dump(by_alias=True)["class"] is None


def test_gplt_team_comes_from_its_first_row(config, tmp_path):
    config.gplt.excel_path = str(
        write_sheet(
            tmp_path / "gplt.xlsx",
            GPLT_HEADER,
            [
                [1, 202501, "甲", "某大学", "队伍一", "学院A", "班1"],
                [2, 202501, "乙", "某大学", "队伍一", "学院B", "班2"],
            ],
        )
    )

    teams = GPLTAdapter(config).get_teams()

    assert [(team.id, team.college, team.class_) for team in teams] == [("202501", "学院A", "班1")]


def test_bad_rows_are_reported_together_by_sheet_row_number(tmp_path):
    path = write_sheet(
        tmp_path / "gplt.xlsx",
        GPLT_HEADER,
        [
            [1, 202501, "甲", "某大学", "队伍一", None, None],
            [None, None, None, None, None, None, None],
            [None, 202501, "乙", "某大学", "队伍一", None, None],
            [3, 202502, None, "某大学", None, None, None],
        ],
    )

    with pytest.raises(RosterError) as error:
        read_gplt_roster(path, "template")

    assert str(error.value).splitlines()[1:] == [
        "sheet 'template' row 4: 学号 is required",
        "sheet 'template' row 5: 姓名, 队伍名称 is required",
    ]


@pytest.mark.parametrize(
    ("read", "header", "rows", "error"),
    [
        (
            read_gplt_roster,
            GPLT_HEADER,
            [
                [1, 202501, "甲", "某大学", "队伍一"],
                [2, 202501, "乙", "某大学", "队伍一"],
                [1, 202502, "丙", "某大学", "队伍二"],
            ],
            "row 4: 学号 1 repeats row 2",
        ),
        (
            read_xcpcio_roster,
            XCPCIO_HEADER,
            [["R1", 1, "t001", "队伍一", "某大学"], ["R1", 2, "t001", "队伍二", "某大学"]],
            "row 3: 账号 t001 repeats row 2",
        ),
    ],
)
def test_a_repeated_id_is_reported_with_the_row_it_repeats(tmp_path, read, header, rows, error):
    path = write_sheet(tmp_path / "roster.xlsx", header, rows)

    with pytest.raises(RosterError, match=error):
        read(path, "template")


def test_an_official_school_without_a_team_is_an_error(config, tmp_path):
    config.xcpcio.excel_path = str(
        write_sheet(tmp_path / "xcpc.xlsx", XCPCIO_HEADER, [["R1", 1, "t001", "队伍一", "某大学"]])
    )

    with pytest.raises(ValueError, match=r"official_schools \['郑州轻工业大学'\] have no team"):
        XCPCIOAdapter(config).get_teams()


def test_trailing_blank_rows_are_skipped(tmp_path):
    path = write_sheet(
        tmp_path / "xcpc.xlsx",
        XCPCIO_HEADER,
        [["R1", 1, "t001", "队伍一", "某大学"], [None] * 8, ["", " ", None, None, None]],
    )

    assert [row.team_id for row in read_xcpcio_roster(path, "template")] == ["t001"]


def test_shipped_xcpcio_template_row_is_a_placeholder_not_a_team():
    with pytest.raises(RosterError, match=r"row 2: 账号, 队伍名称 is required"):
        read_xcpcio_roster(TEMPLATES / "template.xcpc.xlsx", "template")
