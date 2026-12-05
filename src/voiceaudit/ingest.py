import json
from pathlib import Path

from .schema import Call


def load_calls(path: Path):
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                yield Call.model_validate(json.loads(line))
            except ValueError as error:
                raise ValueError(f"{path}:{line_number}: {error}") from error
