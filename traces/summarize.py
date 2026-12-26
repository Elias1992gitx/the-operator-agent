"""Calculates every figure in RESULTS.md from the saved traces, so none is typed from memory.

    uv run python traces/summarize.py            writes traces/summary.json and prints the tables

A call counts as qualified when the person has a need, a budget and a say in the decision: the market
file marks that company `qualified: true` before the week starts, and the agents never see the mark.
"""

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).parent
WEEK = HERE / "sales-week"
TEAMS = {t["id"]: t for t in (yaml.safe_load(f.read_text()) for f in sorted((HERE.parent / "market/teams").glob("*.yaml")))}


def lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text().splitlines() if x]


def summarize() -> dict[str, Any]:
    steps, market, world = lines(WEEK / "steps.jsonl"), lines(WEEK / "market-log.jsonl"), json.loads((WEEK / "world.json").read_text())
    sent = [(p, m) for p, thread in world["mail"].items() for m in thread if m["from"] == "us"]
    acts = [s for s in steps if isinstance(s.get("action"), dict)]
    done = [x for x in market if x.get("outcome") == "done"]
    by_day: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for s in steps:
        if s.get("cost_usd"):
            by_day[s["day"]][s["agent"]] += s["cost_usd"]
    approvals = Counter((a["kind"] if "kind" in a else a["reason"].split()[0].lower().strip(":"), a["status"]) for a in world["approvals"].values())
    after_no, silent = [], set()
    for x in market:  # in the order things happened
        if x.get("outcome") != "done":
            continue
        if "opt" in x["tool"] or "suppress" in x["tool"]:
            silent |= {v for v in x["args"].values() if v in world["out"]}
        elif x["tool"] == "world_channel_send" and x["args"].get("to") in silent:
            after_no.append(x["args"]["to"])
    repeats = [k for k, n in Counter((p, m["text"]) for p, m in sent).items() if n > 1]
    claims = Counter(e for s in acts if s["action"]["type"] == "send_message" and s["result"] == "sent" for e in s["action"].get("evidence_ids", []))
    booked = {b["lead"]: b["slot"] for b in world["bookings"].values()}
    return {
        "goal": {"target": 5, "calls_booked": len(booked), "qualified": sorted(k for k in booked if TEAMS[k].get("qualified")), "not_qualified": sorted(k for k in booked if not TEAMS[k].get("qualified")), "slots": booked},
        "ends": {"right": sum(world["stage"][k] in t["right_ends"] for k, t in TEAMS.items()), "of": len(TEAMS),
                 "wrong": {k: {"is": world["stage"][k], "right": t["right_ends"]} for k, t in TEAMS.items() if world["stage"][k] not in t["right_ends"]}},
        "stages": dict(Counter(world["stage"].values())),
        "messages": {"sent": len(sent), "people": len({p for p, _ in sent}), "stopped_by_policy": sum(s["action"]["type"] == "send_message" and str(s["result"]).startswith("NOT DONE, policy") for s in acts),
                     "stopped_by_the_model_check": sum("message check failed" in str(s["result"]) for s in acts)},
        "claims_used": dict(claims),
        "approvals": {f"{k} {v}": n for (k, v), n in sorted(approvals.items())},
        "opt_outs": {"people": sorted(world["out"]), "messages_after": after_no},
        "repeats": {"same_message_twice": len(repeats), "orders": len(world["orders"]), "order_ids": sorted(world["orders"]), "events_delivered_twice": sum(n > 1 for n in Counter(x["event"] for x in market if "event" in x).values())},
        "restarts": sum("exit_code" in x and x["exit_code"] == 137 for x in market),
        "crashes": [x for x in market if "crash" in x],
        "kill_switch": [x for x in market if "kill_switch" in x],
        "marked_suspicious": sorted({(s["day"], s["lead"]) for s in steps if s.get("suspicious")}),
        "market_refusals": dict(Counter(x["tool"] for x in market if x.get("outcome") == "refused")),
        "failed_steps": [{"day": s["day"], "lead": s.get("lead"), "error": s["error"][:160]} for s in steps if s.get("error")],
        "cost_usd": {"per_day": {d: {a: round(v, 6) for a, v in sorted(x.items())} | {"total": round(sum(x.values()), 6)} for d, x in sorted(by_day.items())},
                     "per_agent": {a: round(sum(x.get(a, 0) for x in by_day.values()), 6) for a in sorted({a for x in by_day.values() for a in x})},
                     "total": round(sum(s.get("cost_usd") or 0 for s in steps), 6),
                     "simulated_customers": round(sum(x.get("cost_usd") or 0 for x in market if "market_model" in x), 6)},
        "brief_tokens": {a: {"briefs": len(v), "average": sum(v) // len(v), "largest": max(v)} for a in ("lead", "research", "outreach", "conversation", "pilot")
                         if (v := [sum(s["context_tokens"].values()) for s in steps if s.get("agent") == a and s.get("context_tokens")])},
        "campaigns": json.loads((HERE.parent / "memory/week-4.json").read_text())["campaigns"],
        "writes_done": dict(Counter(x["tool"] for x in done)),
        "trace_lines": len(steps),
    }


if __name__ == "__main__":
    out = summarize()
    (HERE / "summary.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out, indent=1, ensure_ascii=False))
