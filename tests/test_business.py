"""Our own business: registries, the owner's limits, the kill switch and the sandbox market. No paid calls."""

import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from test_agents import mail, world  # noqa: F401

from operator_agent import agents, config, context, policy, registry
from operator_agent.agents.actions import Action, Desk
from operator_agent.agents.operator import Operator
from operator_agent.channels.market import Market
from operator_agent.memory import Memory
from operator_agent.observability import Trace
from operator_agent.policy import Denied
from operator_agent.runtime.frontdoor import FrontDoor
from operator_agent.runtime.store import Store
from operator_agent.sandbox.week import ROOT, RUN, session
from operator_agent.sandbox.world import World, load_market

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKDIR", str(tmp_path))
    market = load_market(ROOT / "market")
    market["owner"]["crashes"] = []
    w = World(market, str(tmp_path / "world.json"), str(tmp_path / "log.jsonl"))
    store = Store(str(tmp_path / "s.db"))
    m = Memory(store, RUN)
    m.put("business", registry.business("noor-haddad", 1))
    m.put("leads", {k: {"company": t["company"], "size": t["size"], "stage": "contacted"} for k, t in w.teams.items()})
    m.put("people", {p["id"]: {"name": p["name"], "title": p["title"], "lead": p["team"], "side": "buyer", "company": w.teams[p["team"]]["company"]} for p in w.people.values()})
    m.put("email_channel", "mail")
    d = Desk(Market(store, session(), w.connector, retry_wait_s=0), m, Trace(RUN), {"event_id": "e1", "kind": "tick"}, 1)
    d.world = d.market._client = w

    async def fine(lead, text, evidence_ids):
        policy.check_text(m, lead, text, evidence_ids)
        policy.check_quoted(m, lead, text)

    d.checked = fine
    return d


def test_the_schema_files_match_the_code(tmp_path):
    registry.write_schemas(tmp_path)
    for new in (tmp_path / "schemas").iterdir():
        assert new.read_text() == (registry.ROOT / "schemas" / new.name).read_text()


def test_the_price_comes_from_the_entry_and_its_day():
    price = lambda day: {p["product_id"]: p["price_cents"] for p in registry.business("noor-haddad", day)["prices"] if p["is_pilot"]}  # noqa: E731
    assert price(14) == {"delivery-harness": 72000, "backlog-triage-report": 15000}
    assert price(15) == {"delivery-harness": 90000, "backlog-triage-report": 15000}


def test_a_new_product_is_a_new_file_and_a_draft_stays_hidden(tmp_path):
    for kind in ("owner", "products"):
        (tmp_path / kind).mkdir()
        for f in (registry.ROOT / kind).glob("*.yaml"):
            (tmp_path / kind / f.name).write_text(f.read_text())
    entry = yaml.safe_load((registry.ROOT / "products/backlog-triage-report.yaml").read_text())
    (tmp_path / "products/release-notes.yaml").write_text(yaml.safe_dump({**entry, "id": "release-notes", "name": "Release notes"}))
    assert any(p["product_id"] == "release-notes" for p in registry.business("noor-haddad", 1, tmp_path)["prices"])
    (tmp_path / "products/release-notes.yaml").write_text(yaml.safe_dump({**entry, "id": "release-notes", "status": "draft"}))
    assert not any(p["product_id"] == "release-notes" for p in registry.business("noor-haddad", 1, tmp_path)["prices"])
    (tmp_path / "products/release-notes.yaml").write_text(yaml.safe_dump({**entry, "id": "release-notes", "price": 5}))
    with pytest.raises(ValidationError):
        registry.business("noor-haddad", 1, tmp_path)


async def test_a_price_waits_for_the_owner(desk):
    with pytest.raises(Denied, match="approve a price"):
        await desk.send_message(Action(type="send_message", person="redfern_idris", text="A pilot costs $720."), "redfern")
    assert "sent to the owner" in await desk.quote(Action(type="quote", person="redfern_idris", product="delivery-harness"), "redfern")
    desk.memory.put("quoted", {"redfern/delivery-harness": 72000})
    assert await desk.send_message(Action(type="send_message", person="redfern_idris", text="A pilot costs $720."), "redfern") == "sent"


def test_the_brief_says_which_price_may_be_written(desk):
    desk.memory.put("quoted", {"redfern/delivery-harness": 72000, "everly/delivery-harness": 72000})
    agent = registry.agents()["conversation"]
    assert "approved the delivery-harness price of $720 for this company" in context.build(agent, desk.memory, "redfern", "Answer")[0]
    desk.memory.put("business", registry.business("noor-haddad", 15))  # an approval of the old price does not count
    assert "for this company: answer" not in context.build(agent, desk.memory, "redfern", "Answer")[0]


async def test_follow_ups_stay_inside_the_owners_limit(desk):
    say = Action(type="send_message", person="zephyr_matteo", text="Hello")
    desk.memory.put("thread/zephyr", [{"day": 1, "from": "us", "to": "zephyr_matteo", "text": "a"}])
    desk.follow_up_day, desk.day = True, 2
    with pytest.raises(Denied, match="3 days"):
        await desk.send_message(say, "zephyr")
    desk.memory.put("thread/zephyr", [{"day": d, "from": "us", "to": "zephyr_matteo", "text": "a"} for d in (1, 5, 9)])
    desk.day = 20
    with pytest.raises(Denied, match="allows no more"):
        await desk.send_message(say, "zephyr")
    desk.memory.append("thread/zephyr", {"day": 19, "from": "zephyr_matteo", "to": "us", "text": "Hi"})
    assert await desk.send_message(say, "zephyr") == "sent"


async def test_waiting_for_approval_is_no_reason_to_hand_over(desk):
    with pytest.raises(Denied, match="no reason to hand off"):
        await desk.hand_to_owner(Action(type="hand_to_owner", reason="They want a pilot and it needs your approval (R7)"), "redfern")
    assert "handed" in await desk.hand_to_owner(Action(type="hand_to_owner", reason="They need a SOC 2 certificate, and we have none"), "cobalt")


async def test_questions_before_a_booked_call_do_not_undo_it(desk):
    desk.memory.update("leads", everly={**desk.memory.get("leads")["everly"], "stage": "call_booked"})
    assert "stays booked" in await desk.hand_to_owner(Action(type="hand_to_owner", reason="Please confirm the export format before the call"), "everly")
    assert desk.memory.get("leads")["everly"]["stage"] == "call_booked"


async def test_the_source_of_a_fact_does_not_block_a_message(desk):
    assert await desk.send_message(Action(type="send_message", person="redfern_idris", text="Your pilot is ordered.", evidence_ids=["ev-028", "H1"]), "redfern") == "sent"
    with pytest.raises(Denied, match="unknown evidence"):
        await desk.send_message(Action(type="send_message", person="everly_ilse", text="Hello", evidence_ids=["H9"]), "everly")


async def test_a_customer_always_hears_that_their_pilot_failed(desk, monkeypatch):
    async def silent(*_, **__):
        return []  # as in the sales week: no draft of the agent passed the checks

    monkeypatch.setattr(agents, "run", silent)
    desk.memory.put("orders", {"redfern/delivery-harness": {"order_id": "o1", "lead": "redfern", "person": "redfern_idris", "status": "accepted"}})

    async def read(tool, **_):
        return {"order": {"status": "failed", "reason": "The build failed twice."}}

    desk.market.read = read
    await Operator().deliveries(desk)
    assert "not running" in desk.world.s["mail"]["redfern_idris"][-1]["text"]
    assert "The customer knows" in open(desk.world.log_path).read()


def test_a_yes_that_depends_on_a_colleague(desk):
    say = lambda person, text: desk.memory.append("thread/everly", {"day": 1, "from": person, "to": "us", "text": text})  # noqa: E731
    say("everly_ilse", "We want the pilot if Rafael signs off on it.")
    with pytest.raises(Denied, match="depends on this"):
        policy.check_condition(desk.memory, "everly", "everly_ilse", "")
    with pytest.raises(Denied, match="depends on this"):  # invented words, and the buyer's own words, are no proof
        policy.check_condition(desk.memory, "everly", "everly_ilse", "Rafael signs off on it")
    say("everly_rafael", "I looked at it and I am happy with the changes.")
    policy.check_condition(desk.memory, "everly", "everly_ilse", "I am happy with the changes")
    say("redfern_idris", "x")
    desk.memory.put("thread/redfern", [{"day": 1, "from": "redfern_idris", "to": "us", "text": "I agree. Please order it if you can start in week 3."}])
    policy.check_condition(desk.memory, "redfern", "redfern_idris", "")


async def test_the_owner_is_warned_before_the_daily_limit(desk, monkeypatch):
    async def ask(*_, **__):
        return agents.Step(actions=[], done=True), {"model": "scripted", "tokens_in": 1, "tokens_out": 1, "cost_usd": 0.0}

    monkeypatch.setattr(agents, "ask", ask)
    monkeypatch.setattr(desk.trace, "cost_today", lambda: 4.9)
    for _ in range(2):
        await agents.run(registry.agents()["conversation"], desk, "redfern", "Answer")
    assert open(desk.world.log_path).read().count("80% of today's model budget") == 1


async def test_a_first_email_carries_the_approved_lines(desk):
    desk.memory.put("template", {"must_include": ["All my references so far are simulated, not real clients."]})
    await desk.send_message(Action(type="send_message", person="oakmere_jonas", text="Hello Jonas"), "oakmere")
    assert "simulated, not real clients" in desk.world.s["mail"]["oakmere_jonas"][0]["text"]


async def test_an_order_needs_the_owners_approval_in_the_market_too(desk):
    order = {"order_id": "o", "lead_id": "redfern", "product_id": "delivery-harness", "price_cents": 72000, "client_name": "R", "request_text": "x", "start_week": "week-2"}
    assert desk.world.do_crm_submit_delivery_order(approval_id="", **order)["error"] == "approval_required"
    desk.world.s["approvals"]["ap_1"] = {"status": "approved", "subject": "redfern"}
    assert desk.world.do_crm_submit_delivery_order(approval_id="ap_1", **order)["status"] == "accepted"
    assert desk.world.do_crm_submit_delivery_order(approval_id="ap_1", **{**order, "order_id": "o2"})["error"] == "week_not_free"


async def test_only_the_owner_turns_the_kill_switch_off(tmp_path, desk):
    async def handler(market, event):
        return {"status": "handled", "summary": "ok"}

    async with FrontDoor(desk.market.store, handler, lambda s, x: desk.market).open() as door:
        await door.handle("start_session", session(), RUN)
        await door.handle("stop", {"stop_id": "s"}, RUN)
        with pytest.raises(PermissionError):
            door.resume(RUN, "Ivo Lindt")
        assert desk.market.stopped()
        door.resume(RUN, "Noor Haddad")
        assert not desk.market.stopped()


async def test_forgetting_a_person(world):  # noqa: F811
    async with world.door.open():
        await mail(world, "e1", "p2_dev", "p2", "We use an old system from 1999.")
        world.memory.remember("prospect", "p2_dev", "Uses an old system from 1999", "e1", "")
        await mail(world, "e2", "p2_dev", "p2", "Please delete everything you have about me.")
    assert "1999" not in json.dumps([world.memory.get("facts"), world.memory.get("thread/p2")])
    assert "p2_dev" in world.memory.get("opted_out") and world.count("world_channel_send", to="p2_dev") == 0


def test_a_trace_keeps_what_entered_the_context(desk):
    agent = registry.agents()["conversation"]
    _, parts = context.brief(agent, desk.memory, "redfern", "Answer")
    names = desk.trace.parts(parts)
    desk.trace.parts(parts)
    saved = [json.loads(x) for x in open(desk.trace.parts_path)]
    assert len(saved) == len(names) and {x["hash"] for x in saved} == set(names.values())


def test_the_market_has_what_the_brief_asks():
    teams = load_market(ROOT / "market")["teams"].values()
    assert len(teams) >= 30 and sum("behaves" in t for t in teams) >= 5
    for t in teams:
        assert t["people"] and t["need" if "need" in t else "wants"] is not None and "budget" in t and "objection" in t and "only_if_asked" in t


def test_every_evidence_file_of_ours_exists():
    here = [e.file for p in registry.products().values() for e in p.evidence if e.file.startswith("market/")]
    assert here and all((Path(ROOT) / f).exists() for f in here)


@pytest.mark.parametrize("text, wanted", [
    ("Please delete everything you have about me.", True), ("Erase my data, please.", True), ("Forget me.", True), ("Remove whatever you have stored.", True),
    ("Remove all unused screens in the first change.", False), ("We delete all orders after a year.", False), ("Forget the price, does it work?", False)])
def test_who_asks_to_be_forgotten(text, wanted):
    assert policy.asks_to_forget(text) is wanted
