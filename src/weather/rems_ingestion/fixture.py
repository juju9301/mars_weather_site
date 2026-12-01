import json
from typing import Any


def fixture_json(records: dict[str, Any] | list[dict[str, Any]]) -> str:
    if isinstance(records, dict):
        records = [records]
    return json.dumps(records, indent=2, ensure_ascii=False) + "\n"
