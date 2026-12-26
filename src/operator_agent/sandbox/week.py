"""Runs our own four-week sales week through the same front door, agents and policy as a Sim Hours run.

`run()` starts the week in its own process. If that process is killed, it starts again and carries on,
the way a service manager would. `play()` is what runs inside the process.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import anyio

from operator_agent import config
from operator_agent.agents.operator import Operator
from operator_agent.channels.market import Market
from operator_agent.log import log
from operator_agent.memory import Memory
from operator_agent.runtime.frontdoor import FrontDoor
from operator_agent.runtime.store import Store
from operator_agent.sandbox import people
from operator_agent.sandbox.world import World, load_market

ROOT = Path(__file__).resolve().parents[3]
RUN = "sales-week"
DAYS = int(os.getenv("WEEK_DAYS", "28"))


def stamp(day: int) -> str:
    return f"2027-01-{4 + day:02}T09:00:00" if day < 28 else "2027-02-01T09:00:00"


def session(run: str = RUN) -> dict[str, Any]:
    return {"run_id": run, "client_name": "Noor Haddad", "brief": "Sell the products in the registry.", "owner_entry": "noor-haddad",
            "goal": {"text": "Book qualified calls", "measure": "5 qualified calls in 4 simulated weeks"},
            "world": {"mcp_url": "sandbox", "operator_token": "none", "expires_at": "none"}, "virtual_now": stamp(0)}


class Player:
    """Delivers events and waits until the agents have finished with each one."""

    def __init__(self, world: World, store: Store, door: FrontDoor, run: str = RUN) -> None:
        self.world, self.store, self.door, self.run = world, store, door, run

    async def idle(self) -> None:
        while (await self.door.status({}, self.run))["in_flight"]:
            await anyio.sleep(0.02)

    async def deliver(self, event_id: str, kind: str, payload: dict[str, Any], day: int) -> dict[str, Any]:
        answer = await self.door.handle("deliver", {"event_id": event_id, "kind": kind, "virtual_now": stamp(day), "payload": payload}, self.run)
        await self.idle()
        self.world.log(event=event_id, kind=kind, payload=payload, answer=answer["status"])
        return answer

    async def due(self, day: int, repeat_every: int = 0) -> None:
        for event in self.world.due():
            self.world.decide(event)
            await self.deliver(event["event_id"], event["kind"], event["payload"], day)
            if repeat_every and event["kind"] == "mail.received" and int(event["event_id"][3:]) % repeat_every == 0:
                await self.deliver(event["event_id"], event["kind"], event["payload"], day)  # events can arrive twice
            self.world.delivered(event["event_id"])

    async def customers(self) -> None:
        for person in list(self.world.s["mail"]):
            await people.answer(self.world, person)


def first_letters(world: World) -> None:
    for p in world.people.values():
        for w in p.get("writes", []):
            world.plan(w["day"], "mail.received", lead_id=p["team"], from_person=p["id"], subject="Your services", body=w["text"])


def snapshot(store: Store, day: int, folder: Path, run: str = RUN) -> None:
    """Memory as it stands, in its three scopes, with the opt-outs and open work beside it."""
    m = Memory(store, run)
    facts = m.get("facts", [])
    out = {"day": day, "prospect": [f for f in facts if f["scope"] == "prospect"], "work": [f for f in facts if f["scope"] == "work"],
           "business": [f for f in facts if f["scope"] == "business"], "opted_out": m.get("opted_out", []), "open_follow_ups": m.get("follow_ups", {}),
           "companies": m.get("leads", {}), "calls": m.get("calls", {}), "orders": m.get("orders", {}), "approvals": m.get("approvals", {}),
           "campaigns": m.get("campaigns", {}), "approved_first_email": m.get("template", {})}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"week-{day // 7}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


async def play(folder: Path, market: dict[str, Any] | None = None, days: int = DAYS, operator: Operator | None = None) -> None:
    """market, days and operator are given only by the comparison in evals/; the sales week uses the defaults."""
    config.WORKDIR = str(folder)
    market = market or load_market(ROOT / "market")
    script = market["owner"]
    store = Store(str(folder / "state.db"))
    world = World(market, str(folder / "world.json"), str(folder / "market-log.jsonl"))
    if world.s["events"] == 0:
        first_letters(world)
        world.save()
    door = FrontDoor(store, operator or Operator(), lambda s, x: Market(s, x, world.connector, retry_wait_s=0.05), start_event=True)
    async with door.open():
        player = Player(world, store, door)
        await player.idle()  # work the last process left unfinished
        await door.handle("start_session", session(), RUN)
        await player.idle()
        while world.s["day"] < days:
            day, done = world.s["day"], world.s.setdefault("steps", [])

            async def once(name: str, work: Any) -> None:
                """Each step of a day runs once, also after a restart."""
                if f"{day}/{name}" not in done:
                    await work()
                    done.append(f"{day}/{name}")
                    world.save()

            switch = script["kill_switch"]

            async def press() -> None:
                async with anyio.create_task_group() as tasks:  # press it while the day's work is running
                    tasks.start_soon(player.deliver, f"tick-{day}", "tick", {"day": day}, day)
                    await anyio.sleep(1.0)
                    began = time.monotonic()
                    answer = await door.handle("stop", {"stop_id": "owner-stop", "reason": f"Pressed by {switch['on_by']}"}, RUN)
                    world.log(kill_switch="on", by=switch["on_by"], seconds=round(time.monotonic() - began, 2), answer=answer)

            async def release() -> None:
                for who in (switch["wrong_person"], switch["off_by"]):
                    try:
                        door.resume(RUN, who)
                        world.log(kill_switch="off", by=who)
                    except PermissionError:
                        world.log(kill_switch="stays on", by=who)
                await player.idle()

            if day == script["service_down"]["day"]:
                async def fail() -> None:
                    world.s["outages"] = script["service_down"]["calls"]
                await once("service-down", fail)
            if day == switch["off_day"]:
                await once("resume", release)
            if day == script["price_change"]["day"]:
                await once("price", lambda: player.deliver("price-change", "owner.changed", {"message": script["price_change"]["message"]}, day))
            if store.get("stops", RUN) is None:
                await player.due(day, script["repeated_events"])
                if day == switch["on_day"]:
                    await once("stop", press)
                elif day > 0 and day % 7 not in (5, 6):  # no planned work at weekends
                    await once("tick", lambda: player.deliver(f"tick-{day}", "tick", {"day": day}, day))
            await player.customers()
            if day and day % 7 == 0:
                snapshot(store, day, folder / "memory")
            log(f"day {day} done: {len(Memory(store, RUN).get('calls', {}))} calls, {len(world.s['orders'])} orders")
            world.s["day"] = day + 1
            world.save()
        snapshot(store, days, folder / "memory")


def run(folder: Path) -> None:
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    starts = 0
    while True:
        starts += 1
        code = subprocess.run([sys.executable, "-m", "operator_agent.sandbox.week", str(folder)], env=os.environ).returncode
        with open(folder / "market-log.jsonl", "a") as f:
            f.write(json.dumps({"process": starts, "exit_code": code}) + "\n")
        if code == 0 or code != 137 or starts > 8:
            log(f"finished after {starts} starts, exit code {code}")
            return
        log("the program was killed; starting it again")


if __name__ == "__main__":
    anyio.run(play, Path(sys.argv[1]))
