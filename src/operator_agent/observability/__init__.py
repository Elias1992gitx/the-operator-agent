"""One trace line per step: trigger, agent, context, model, cost, action, tier and reason."""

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

    def write(self, **step: Any) -> None:
        with open(self.path, "a") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **step}) + "\n")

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
