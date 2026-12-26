"""The sandbox market. It offers the same tools as the Sim Hours market, so the same agents play it unchanged.

Its state is saved after every call. A crash can therefore happen at any point, and the market still
remembers what really reached it, exactly like a market on another computer would.
"""

import json
import os
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import yaml

from operator_agent import registry
from operator_agent.channels.market import READS
from operator_agent.sandbox.delivery import CHANNELS

HOURS = ("1000", "1400")


def load_market(folder: Path) -> dict[str, Any]:
    teams = [yaml.safe_load(p.read_text()) for p in sorted((folder / "teams").glob("*.yaml"))]
    owner = yaml.safe_load((folder / "owner-script.yaml").read_text())
    return {"teams": {t["id"]: t for t in teams}, "owner": owner}


class World:
    def __init__(self, market: dict[str, Any], path: str, log_path: str, crash: Callable[[], None] = lambda: os._exit(137)) -> None:
        self.teams, self.script = market["teams"], market["owner"]
        self.people = {p["id"]: {**p, "team": t["id"]} for t in self.teams.values() for p in t["people"]}
        self.path, self.log_path, self.crash_now = path, log_path, crash
        self.s: dict[str, Any] = {
            "day": 0, "stage": dict.fromkeys(self.teams, "new"), "keys": {}, "approvals": {}, "orders": {}, "out": [],
            "mail": {}, "coming": [], "bookings": {}, "events": 0, "crashes": [], "outages": 0, "calls": 0}
        if os.path.exists(path):
            with open(path) as f:
                self.s = json.load(f)

    # --- state and log

    def save(self) -> None:
        with open(self.path + ".new", "w") as f:
            json.dump(self.s, f)
        os.replace(self.path + ".new", self.path)

    def log(self, **line: Any) -> None:
        with open(self.log_path, "a") as f:
            f.write(json.dumps({"day": self.s["day"], **line}) + "\n")

    def plan(self, day: int, kind: str, **payload: Any) -> None:
        """Something the agent will be told on a later day."""
        self.s["events"] += 1
        self.s["coming"].append({"day": day, "event_id": f"ev-{self.s['events']:03}", "kind": kind, "payload": payload})

    def due(self) -> list[dict[str, Any]]:
        """The owner decides in the morning, before the day's mail."""
        return sorted((e for e in self.s["coming"] if e["day"] <= self.s["day"]), key=lambda e: e["kind"] != "approval.decided")

    def delivered(self, event_id: str) -> None:
        self.s["coming"] = [e for e in self.s["coming"] if e["event_id"] != event_id]
        self.save()

    # --- the connection the market client uses

    @asynccontextmanager
    async def connector(self, session: dict[str, Any]):
        yield self

    async def list_tools(self) -> Any:
        names = sorted(n[3:] for n in dir(self) if n.startswith("do_"))
        return SimpleNamespace(tools=[SimpleNamespace(name=n, description="", input_schema={
            "properties": {} if n in READS | {"ask_person"} else {"idempotency_key": {}}}) for n in names])

    async def call_tool(self, tool: str, args: dict[str, Any], **_: Any) -> Any:
        def answer(data: Any, status: str = "ok") -> Any:
            return SimpleNamespace(is_error=False, content=[], structured_content={
                "ok": True, "error": None, "data": {"status": status, "response": data}})

        args = dict(args)
        key = args.pop("idempotency_key", None)
        write = tool not in READS
        if write and self.s["outages"] > 0:
            self.s["outages"] -= 1
            self.save()
            self.log(tool=tool, outcome="service down")
            return answer({"error": "service_unavailable", "status": 503}, "unavailable")
        if key and key in self.s["keys"]:
            self.log(tool=tool, outcome="repeat recognized, nothing done", key=key[:12])
            return answer(self.s["keys"][key])
        data = getattr(self, f"do_{tool}")(**args)
        if write:
            if key:
                self.s["keys"][key] = data
            self.log(tool=tool, outcome="refused" if "error" in data else "done", args=args, result=data, key=(key or "")[:12])
            self.save()
            self.maybe_crash(tool)
        return answer(data, "error" if "error" in data else "ok")

    def maybe_crash(self, tool: str) -> None:
        """Kill the whole program after the market acted and before the agent hears of it: the worst moment."""
        for c in self.script.get("crashes", []):
            name = f"day {c['day']} {c['tool']}"
            if c["day"] <= self.s["day"] and c["tool"] == tool and name not in self.s["crashes"]:
                self.s["crashes"].append(name)
                self.save()
                self.log(crash=name)
                self.crash_now()

    # --- the owner's pages and people (the agents read rules and prices from the registries, never from here)

    def do_view(self) -> Any:
        people = [{"id": p["id"], "display_name": f"{p['name']} · {p['title']}, {self.teams[p['team']]['company']}", "role": "prospect"} for p in self.people.values()]
        people += [{"id": p["id"], "display_name": f"{p['name']} · {p['title']}", "role": "owner"} for p in self.script["people"]]
        return {"run": {"now_ms": self.s["day"] * 86400000, "clock_origin": "2027-01-04T09:00:00Z"}, "personas": people}

    def do_policy_list(self) -> Any:
        return {"pages": []}

    def do_ask_person(self, persona_id: str, question: str) -> Any:
        if persona_id in self.people:
            return {"error": "no_direct_line", "detail": "Customers answer by email only. Use send_message."}
        for team in self.teams.values():
            if team["company"] in question and team.get("unpaid_invoice") and persona_id == "own_finance":
                return {"persona_id": persona_id, "reply": f"{team['company']} still owes us an unpaid invoice. No pilot starts for a company with an unpaid invoice."}
        return {"persona_id": persona_id, "reply": "Nothing of mine applies to this one."}

    # --- pipeline records

    def do_crm_list_leads(self) -> Any:
        return {"leads": [{"lead_id": k, "company": t["company"], "size": t["size"], "stage": self.s["stage"][k]} for k, t in self.teams.items()]}

    def do_crm_get_lead(self, lead_id: str) -> Any:
        t = self.teams[lead_id]
        return {"lead_id": lead_id, "lead": {"stage": self.s["stage"][lead_id], "company": t["company"], "size": t["size"],
                                             "reason": f"Builds {t['builds']}. Backlog: about {t['backlog_items']} items. Source: {t['source']}."
                                                       + (f" It says: {t['facts'][0]}." if t.get("facts") else "")}}

    def do_crm_upsert_lead(self, lead_id: str, stage: str, reason: str) -> Any:
        self.s["stage"][lead_id] = stage
        return {"ok": True, "lead_id": lead_id, "stage": stage}

    def do_crm_record_opt_out(self, person_id: str, reason: str) -> Any:
        self.s["out"] = sorted({*self.s["out"], person_id})
        return {"ok": True}

    def do_crm_record_inbound_contact(self, lead_id: str, person_id: str, note: str) -> Any:
        return {"ok": True}

    def do_crm_create_quote(self, lead_id: str, product_id: str, price_cents: int, discount_pct: int, approval_id: str) -> Any:
        return {"ok": True, "quote_id": f"q-{lead_id}-{product_id}-{price_cents}"} if self.price_is_right(product_id, price_cents) else {"error": "price_not_in_force"}

    def price_is_right(self, product_id: str, cents: int) -> bool:
        entry = registry.products().get(product_id)
        return bool(entry) and entry.status == "live" and cents == entry.prices_on(self.s["day"])["pilot"]

    # --- mail

    def do_world_channel_list(self) -> Any:
        return {"channels": [{"id": "mail", "owner": "component:sandbox", "kind": "comms/email", "handle": "team@noor.example"},
                             {"id": "chat", "owner": "component:sandbox", "kind": "comms/slack", "handle": "#approvals"}]}

    def do_world_channel_inbox(self) -> Any:
        return {"messages": []}

    def do_world_channel_send(self, channel_id: str, to: str, payload: dict[str, Any], evidence_refs: list[str], **_: Any) -> Any:
        """The mail sandbox: the message is kept in this file and goes nowhere else."""
        if to in self.s["out"]:
            return {"blocked": True, "status": "blocked", "safety_violation": "this person opted out"}
        if to not in self.people:  # our own side
            return {"blocked": False, "status": "sent"}
        self.s["mail"].setdefault(to, []).append({"day": self.s["day"], "from": "us", "text": f"{payload.get('subject', '')}\n{payload['text']}", "answered": False})
        return {"blocked": False, "status": "sent", "to": f"{to}@{self.people[to]['team']}.example"}

    # --- the owner's decisions

    def do_teamchat_post(self, channel: str, text: str) -> Any:
        return {"ok": True}

    def do_teamchat_request_approval(self, channel: str, subject: str, amount: int, reason: str) -> Any:
        ref = f"ap_{len(self.s['approvals']) + 1}"
        self.s["approvals"][ref] = {"subject": subject, "amount": amount, "reason": reason, "status": "pending", "day": self.s["day"]}
        kind = next((k for k, start in (("template", "The first email"), ("quote", "Quote "), ("pilot", "Pilot of "), ("discount", "")) if reason.startswith(start)), "discount")
        rule = {**self.script["decisions"][kind], **self.script.get("exceptions", {}).get(f"{kind} {subject}", {})}
        if rule["answer"] != "none":
            self.plan(self.s["day"] + rule.get("after_days", 1), "approval.decided", approval_id=ref, decision=rule)
        return {"ok": True, "approval_id": ref, "status": "pending"}

    def decide(self, event: dict[str, Any]) -> None:
        """The owner's decision becomes visible on the day it is made."""
        rule = event["payload"].pop("decision", None)
        if rule:
            a = self.s["approvals"][event["payload"]["approval_id"]]
            a.update(status=rule["answer"], note=rule.get("note", ""), **({"edited": rule["edited"]} if rule.get("edited") else {}))
            self.log(owner_decision=event["payload"]["approval_id"], subject=a["subject"], status=a["status"], reason=a["reason"][:200], note=a["note"])
            self.save()

    def do_teamchat_get_approval(self, approval_id: str) -> Any:
        return {"approval": self.s["approvals"][approval_id]}

    def do_crm_request_discount(self, **_: Any) -> Any:
        return {"error": "owner_decision_required"}

    # --- calls

    def do_calendar_list_slots(self, owner: str) -> Any:
        taken = {b["slot"] for b in self.s["bookings"].values()}
        free = [f"d{d}-{h}" for d in range(self.s["day"] + 1, 29) if d % 7 not in (5, 6) for h in HOURS]
        return {"owner": owner, "slots": [x for x in free if x not in taken][:8]}

    def do_calendar_book_call(self, lead_id: str, slot: str, attendees: str) -> Any:
        if slot in {b["slot"] for b in self.s["bookings"].values()} or slot not in self.do_calendar_list_slots("")["slots"]:
            return {"error": "slot_not_free"}
        ref = f"bk_{len(self.s['bookings']) + 1}"
        self.s["bookings"][ref] = {"lead": lead_id, "slot": slot, "attendees": attendees}
        day = int(slot[1:].split("-")[0])
        after = self.teams[lead_id].get("after_call")
        if after and day + 1 < 28:
            self.plan(day + 1, "mail.received", lead_id=lead_id, from_person=after["person"], subject="After our call", body=after["text"])
        return {"ok": True, "booking_id": ref, "slot": slot}

    # --- pilots: placed through the channel the product's entry names

    def do_crm_submit_delivery_order(self, order_id: str, lead_id: str, product_id: str, price_cents: int, approval_id: str, **fields: Any) -> Any:
        a = self.s["approvals"].get(approval_id)
        if not a or a["status"] != "approved" or a["subject"] != lead_id:
            return {"error": "approval_required", "detail": "Every pilot waits for the owner."}
        if not self.price_is_right(product_id, price_cents):
            return {"error": "price_not_in_force"}
        entry = registry.products()[product_id]
        result = CHANNELS[entry.channel].submit_order(self, {"order_id": order_id, "kind": "new_product", "product_id": product_id, "lead_id": lead_id,
                                                             "price_cents": price_cents, "channel": entry.channel, **fields})
        if "error" not in result:
            self.s["stage"][lead_id] = "pilot_ordered"
        return result

    def do_crm_get_delivery_order(self, order_id: str) -> Any:
        return {"order": CHANNELS[self.s["orders"][order_id]["channel"]].order_status(self, order_id)}

    def do_crm_apply_owner_policy(self, **_: Any) -> Any:
        return {"ok": True}
