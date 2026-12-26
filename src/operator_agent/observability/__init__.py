"""One trace line per step: trigger, agent, context, model, cost, action, tier and reason.

What entered an agent's context is kept too. Most parts repeat, so each distinct part is
saved once in <run>.parts.jsonl, and a step names its parts by their hash.
"""

import hashlib
import json
import os
import time
from typing import Any

from operator_agent import config


class Trace:
    def __init__(self, run: str) -> None:
        folder = os.path.join(config.WORKDIR, "traces")
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, f"{run}.jsonl")
        self.parts_path = os.path.join(folder, f"{run}.parts.jsonl")
        self.day: int | None = None
        self._saved: set[str] | None = None

    def write(self, **step: Any) -> None:
        with open(self.path, "a") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "day": self.day, **step}) + "\n")

    def parts(self, parts: dict[str, str]) -> dict[str, str]:
        """Save each part of a brief once. Returns the hash of each part."""
        if self._saved is None:
            self._saved = set()
            if os.path.exists(self.parts_path):
                with open(self.parts_path) as f:
                    self._saved = {json.loads(line)["hash"] for line in f}
        names = {name: hashlib.sha256(text.encode()).hexdigest()[:12] for name, text in parts.items() if text}
        with open(self.parts_path, "a") as f:
            for name, key in names.items():
                if key not in self._saved:
                    self._saved.add(key)
                    f.write(json.dumps({"hash": key, "part": name, "text": parts[name]}) + "\n")
        return names

    def actions(self, event: str, lead: str) -> str:
        """What was tried for one company in one event, in words."""
        if not os.path.exists(self.path):
            return ""
        with open(self.path) as f:
            steps = [x for x in map(json.loads, f) if x.get("event") == event and x.get("lead") == lead and isinstance(x.get("action"), dict)]
        return "\n".join(f"- {json.dumps(x['action'])[:500]} => {x.get('result')}" for x in steps)

    def cost(self) -> float:
        if not os.path.exists(self.path):
            return 0.0
        with open(self.path) as f:
            return sum(json.loads(line).get("cost_usd") or 0 for line in f)

    def cost_today(self) -> float:
        if not os.path.exists(self.path):
            return 0.0
        with open(self.path) as f:
            return sum(x.get("cost_usd") or 0 for x in map(json.loads, f) if x.get("day") == self.day)
