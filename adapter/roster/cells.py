from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook


class RosterError(ValueError):
    """The roster sheet has rows that cannot be turned into teams or students."""


@dataclass(frozen=True, slots=True)
class Column:
    """One roster field: its sheet column (0-based), whether a row must fill it, whether rows may repeat it."""

    field: str
    label: str
    index: int
    required: bool = False
    unique: bool = False


def normalize_cell(value: object) -> str | None:
    """Trim a cell to text; blank cells are None; whole-number floats lose their `.0` (`12.0` -> `"12"`)."""
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    return text or None


def read_rows(path: str | Path, sheet_name: str, columns: Sequence[Column]) -> list[dict[str, str | None]]:
    """Read the data rows (row 2 on; row 1 is the header) of one sheet, picking `columns` by position.

    Rows with every picked cell blank are skipped. Rows missing a required cell or repeating a unique one are all
    reported in one `RosterError`, by the row number Excel shows.
    """
    width = max(column.index for column in columns) + 1
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet_rows = list(workbook[sheet_name].iter_rows(min_row=2, max_col=width, values_only=True))
    finally:
        workbook.close()

    rows: list[dict[str, str | None]] = []
    errors: list[str] = []
    first_rows: dict[tuple[str, str], int] = {}  # (field, value) -> number of the first row holding the value
    for row_number, cells in enumerate(sheet_rows, start=2):
        row = {column.field: normalize_cell(cells[column.index]) for column in columns}
        if all(value is None for value in row.values()):
            continue
        missing = [column.label for column in columns if column.required and row[column.field] is None]
        if missing:
            errors.append(f"sheet '{sheet_name}' row {row_number}: {', '.join(missing)} is required")
            continue
        for column in columns:
            value = row[column.field]
            if column.unique and value is not None:
                first = first_rows.setdefault((column.field, value), row_number)
                if first != row_number:
                    errors.append(f"sheet '{sheet_name}' row {row_number}: {column.label} {value} repeats row {first}")
        rows.append(row)

    if errors:
        raise RosterError(f"invalid roster rows in {path}:\n" + "\n".join(errors))
    return rows
