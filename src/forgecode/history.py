from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def history_path(repo: Path) -> Path:
    return repo / ".forgecode" / "history.jsonl"


def record(repo: Path, event: dict) -> None:
    path = history_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **event,
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def read_history(repo: Path) -> list[dict]:
    path = history_path(repo)
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records
