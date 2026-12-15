import json
import os
from pathlib import Path


def write_json(path: Path, data) -> None:
    """Write `data` as JSON, replacing `path` in one step so a reader never sees a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(temporary, path)
