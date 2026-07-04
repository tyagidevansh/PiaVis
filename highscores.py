import json
import os
from typing import List, Dict, Any

_FILE = os.path.join(os.path.dirname(__file__), "scores.json")


def _load() -> Dict[str, Any]:
    try:
        with open(_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"practice": []}


def _save(data: Dict[str, Any]) -> None:
    with open(_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


class HighScores:
    def __init__(self):
        self._data = _load()

    def get_practice_best(self) -> int:
        entries = self._data.get("practice", [])
        return max((e["score"] for e in entries), default=0)

    def get_practice_top(self, n: int = 10) -> List[Dict]:
        entries = self._data.get("practice", [])
        return sorted(entries, key=lambda e: e["score"], reverse=True)[:n]

    def add_practice_score(self, score: int) -> bool:
        prev_best = self.get_practice_best()
        self._data.setdefault("practice", []).append({"score": score})
        self._data["practice"] = sorted(
            self._data["practice"], key=lambda e: e["score"], reverse=True
        )[:20]
        _save(self._data)
        return score > prev_best
