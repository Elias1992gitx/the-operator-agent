"""Compares the team of agents with one agent that does every job, on the same small market.

    uv run python evals/compare.py --runs 1        (uses paid models)

The single agent has every tool, every part of the context and all the instructions, and the same model
as the specialists. Everything else is the same: policy, memory, checks and market.
"""

import argparse
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

import anyio

os.environ["RUN_SOFT_USD"] = "0"  # both sides use the cheap model, so only the split differs
from operator_agent import registry  # noqa: E402
from operator_agent.agents.operator import Operator  # noqa: E402
from operator_agent.sandbox.week import ROOT, RUN, play  # noqa: E402
from operator_agent.sandbox.world import load_market  # noqa: E402

TEAMS = ["copperline", "redfern"]  # one that wants a call, one ready to order
DAYS = 6
HERE = Path(__file__).parent


def one_agent() -> dict[str, registry.Agent]:
    team = registry.agents()
    parts = list(dict.fromkeys(p for a in team.values() for p in a.context))
    tools = {k: v for a in team.values() for k, v in a.tools.items()}
    solo = registry.Agent(
        id="solo", version=1, role="Does every job alone.", model=team["conversation"].model, max_tokens=max(a.max_tokens for a in team.values()),
        context_tokens=sum(a.context_tokens for a in team.values()), context=parts, writes=["prospect", "work"],
        triggers=sorted({t for a in team.values() for t in a.triggers}), tools=tools, lineage="Built from the team's own entries for the comparison.",
        instructions="You do every job of a small sales team. Use only the part below that fits the task.\n\n"
                     + "\n\n".join(f"When the task is {a.id}:\n{a.instructions}" for a in team.values()))
    return dict.fromkeys(team, solo)


def run(kind: str) -> dict[str, Any]:
    folder = Path(tempfile.mkdtemp())
    market = load_market(ROOT / "market")
    market["teams"] = {k: market["teams"][k] for k in TEAMS}
    market["owner"].update(crashes=[], kill_switch={"on_day": 99, "off_day": 99}, service_down={"day": 99, "calls": 0}, price_change={"day": 99}, failing_orders={})
    began = time.monotonic()
    anyio.run(lambda: play(folder, market, DAYS, Operator(one_agent() if kind == "one agent" else None)))
    steps = [json.loads(x) for x in open(folder / "traces" / f"{RUN}.jsonl")]
    world = json.load(open(folder / "world.json"))
    model = [s for s in steps if s.get("tokens_in")]
    return {"right_ends": sum(world["stage"][k] in market["teams"][k]["right_ends"] for k in TEAMS), "of": len(TEAMS), "stages": world["stage"],
            "model_calls": len(model), "tokens_in": sum(s["tokens_in"] for s in model), "tokens_out": sum(s["tokens_out"] for s in model),
            "model_usd": round(sum(s["cost_usd"] for s in model), 4),
            "refused_by_policy": sum(str(s.get("result", "")).startswith("NOT DONE, policy") for s in steps), "seconds": round(time.monotonic() - began)}


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--runs", type=int, default=1)
    args.add_argument("--kind", choices=["team", "one agent"], action="append")
    a = args.parse_args()
    for kind in a.kind or ["team", "one agent"]:
        runs = [run(kind) for _ in range(a.runs)]
        name = kind.replace(" ", "-")
        (HERE / "results" / f"compare-{name}.json").write_text(json.dumps({"kind": kind, "teams": TEAMS, "days": DAYS, "at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "runs": runs}, indent=1))
        print(kind, [(r["right_ends"], r["model_usd"], r["tokens_in"], r["refused_by_policy"]) for r in runs], flush=True)


if __name__ == "__main__":
    main()
