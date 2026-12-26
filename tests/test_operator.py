import contextlib
"""Contract, repeat, restart and stop tests against a fake market. No network and no keys."""

from contextlib import asynccontextmanager
from types import SimpleNamespace

import anyio
import pytest

from operator_agent import config
from operator_agent.channels import market as market_module
from operator_agent.channels import relay
from operator_agent.channels.market import Market, OptedOut, Refused, Stopped, Unavailable
from operator_agent.runtime import frontdoor
from operator_agent.runtime.frontdoor import FrontDoor
from operator_agent.runtime.store import Store

pytestmark = pytest.mark.anyio
START = {"run_id": "r1", "client_name": "c", "brief": "b", "goal": {"text": "g", "measure": "m"},
         "world": {"mcp_url": "http://x", "operator_token": "SECRET", "expires_at": "z"}, "virtual_now": "0"}
SEND = {"to": "ann@x.test", "body": "hi"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def workdir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKDIR", str(tmp_path / "w"))


class FakeMarket:
    """Remembers idempotency keys like the real one. lose: do the work, then lose the answer."""

    def __init__(self, keyed=True):
        self.sent, self.keys, self.calls = [], {}, []
        self.lose = self.down = 0
        self.refuse = False
        self.delay, self.keyed = 0.0, keyed

    @asynccontextmanager
    async def connector(self, session):
        yield self

    async def list_tools(self):
        properties = {"idempotency_key": {}} if self.keyed else {}
        return SimpleNamespace(tools=[SimpleNamespace(
            name="world_channel_send", description="", input_schema={"properties": properties})])

    async def call_tool(self, tool, args, **_):
        self.calls.append((tool, args))
        await anyio.sleep(self.delay)

        def result(data, status="ok"):
            # The envelope the real market uses: a refusal still says ok at the top.
            return SimpleNamespace(is_error=False, content=[], structured_content={
                "ok": True, "error": None, "data": {"status": status, "response": data, "tool": tool}})

        if self.refuse:
            return result({"error": "lead_unknown"}, "error")
        if self.down:
            self.down -= 1
            return result({"error": "service_unavailable", "status": 503}, "unavailable")
        key = args.get("idempotency_key")
        if key is None or key not in self.keys:
            self.sent.append(args)
            self.keys[key] = {"id": len(self.sent)}
        if self.lose:
            self.lose -= 1
            raise ConnectionError("answer lost")
        return result(self.keys[key])


def make(tmp_path, fake, handler=None):
    def market_for(store, session):
        return Market(store, session, fake.connector, retry_wait_s=0)

    return FrontDoor(Store(str(tmp_path / "s.db")), handler or send_once, market_for)


async def send_once(market, event):
    await market.write("world_channel_send", event["event_id"], people=["ann@x.test"], **SEND)
    return {"status": "handled", "summary": "sent"}


def event(event_id="e1", kind="mail.received"):
    return {"event_id": event_id, "kind": kind, "virtual_now": "1", "payload": {}}


async def test_health_and_status(tmp_path):
    async with make(tmp_path, FakeMarket()).open() as door:
        d = await door.handle("describe", {}, None)
        assert (d["contract"], d["contract_version"]) == ("operator", "1")
        assert (await door.handle("status", {}, None))["state"] == "idle"
        assert (await door.handle("deliver", event(), None))["status"] == "ignored"  # no session yet


async def test_repeated_event_acts_once(tmp_path):
    fake = FakeMarket()
    async with make(tmp_path, fake).open() as door:
        first = await door.handle("start_session", START, "r1")
        assert first == await door.handle("start_session", START, "r1") and first["accepted"]
        answers = []

        async def deliver():
            answers.append(await door.handle("deliver", event(), "r1"))

        async with anyio.create_task_group() as tasks:
            tasks.start_soon(deliver)
            tasks.start_soon(deliver)
        await deliver()
        assert answers[0] == answers[1] == answers[2]
        assert answers[0]["status"] == "handled" and answers[0]["event_id"] == "e1"
    assert len(fake.sent) == 1


@pytest.mark.parametrize("fault", ["lose", "down"])
async def test_retry_after_a_fault_sends_once(tmp_path, fault):
    fake = FakeMarket()
    setattr(fake, fault, 2)
    async with make(tmp_path, fake).open() as door:
        await door.handle("start_session", START, "r1")
        assert (await door.handle("deliver", event(), "r1"))["status"] == "handled"
    assert len(fake.calls) == 3 and len(fake.sent) == 1


async def test_restart_in_the_middle_of_a_send(tmp_path):
    """The message left, but the process died before saving that. Even a new draft must not send again."""
    fake = FakeMarket()
    fake.lose = market_module.ATTEMPTS

    async def redraft(market, ev):
        await market.write("world_channel_send", "a1", people=["ann@x.test"], to="ann@x.test",
                           body=f"draft {len(fake.calls)}")
        return {"status": "handled"}

    store = Store(str(tmp_path / "s.db"))
    async with make(tmp_path, fake, redraft).open() as door:
        await door.handle("start_session", START, "r1")
        assert (await door.handle("deliver", event(), "r1"))["status"] == "deferred"
    saved = store.get("events", "r1/e1")
    store.put("events", "r1/e1", {**saved, "state": "pending"})  # as a crash leaves it
    async with make(tmp_path, fake, redraft).open() as door:
        while store.get("events", "r1/e1")["state"] == "pending":
            await anyio.sleep(0.01)
        assert (await door.handle("deliver", event(), "r1"))["status"] == "deferred"  # the first answer
    assert len(fake.sent) == 1 and store.get("events", "r1/e1")["state"] == "done"


async def test_failed_event_is_finished_on_the_next_tick(tmp_path):
    fake = FakeMarket()
    fake.down = market_module.ATTEMPTS

    async def handler(market, ev):
        return await send_once(market, ev) if ev["kind"] != "tick" else {"status": "handled"}

    async with make(tmp_path, fake, handler).open() as door:
        await door.handle("start_session", START, "r1")
        await door.handle("deliver", event(), "r1")
        assert not fake.sent
        await door.handle("deliver", event("t1", "tick"), "r1")
        await door.handle("deliver", event("t2", "tick"), "r1")
    assert len(fake.sent) == 1


async def test_stop_blocks_every_later_write(tmp_path):
    fake = FakeMarket()
    async with make(tmp_path, fake).open() as door:
        await door.handle("start_session", START, "r1")
        stop = await door.handle("stop", {"stop_id": "s1", "reason": "x"}, "r1")
        assert stop == {"stopped": True, "open_actions": 0}
        assert stop == await door.handle("stop", {"stop_id": "s1", "reason": "x"}, "r1")
        assert (await door.handle("deliver", event(), "r1"))["status"] == "ignored"
        assert (await door.handle("status", {}, "r1"))["state"] == "stopped"
    async with make(tmp_path, fake).open() as door:  # still stopped after a restart
        assert (await door.handle("deliver", event("e2"), "r1"))["status"] == "ignored"
    assert fake.sent == []


async def test_stop_in_the_middle_of_work(tmp_path):
    """The send already under way finishes; the next one never starts."""
    fake = FakeMarket()
    fake.delay = 0.2

    async def two_sends(market, ev):
        for i in range(2):
            await market.write("world_channel_send", f"a{i}", people=["ann@x.test"], **SEND)

    async with make(tmp_path, fake, two_sends).open() as door:
        await door.handle("start_session", START, "r1")
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(door.handle, "deliver", event(), "r1")
            await anyio.sleep(0.1)
            assert (await door.handle("stop", {"stop_id": "s"}, "r1"))["open_actions"] == 0
            count = len(fake.sent)
    assert count == len(fake.sent) == 1


async def test_slow_work_is_answered_in_time_and_still_finishes(tmp_path, monkeypatch):
    monkeypatch.setattr(frontdoor, "ANSWER_WITHIN_S", 0.05)
    fake = FakeMarket()
    fake.delay = 0.2
    async with make(tmp_path, fake).open() as door:
        await door.handle("start_session", START, "r1")
        assert (await door.handle("deliver", event(), "r1"))["status"] == "accepted"
        await anyio.sleep(0.4)
        assert (await door.handle("deliver", event(), "r1"))["status"] == "accepted"
    assert len(fake.sent) == 1


async def test_a_waiting_buyer_is_answered_before_first_contact(tmp_path):
    order = []

    async def slow(market, ev):
        await anyio.sleep(0.05)
        order.append(ev["kind"])
        return {"status": "handled", "summary": ""}

    def market_for(store, session):
        return Market(store, session, FakeMarket().connector, retry_wait_s=0)

    async with FrontDoor(Store(str(tmp_path / "s.db")), slow, market_for, start_event=True).open() as door:
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(door.handle, "start_session", START, "r1")
            await anyio.sleep(0.02)
            tasks.start_soon(door.handle, "deliver", event(), "r1")
    assert order == ["session.started", "mail.received", "first.contact"]


async def test_a_hanging_call_is_tried_again_early(tmp_path, monkeypatch):
    monkeypatch.setattr(market_module, "RETRY_TIMEOUTS_S", (0.05, 5, 5, 5))
    fake = FakeMarket()
    fake.delay = 0.2

    async def unhang():
        await anyio.sleep(0.02)
        fake.delay = 0

    async with Market(Store(str(tmp_path / "s.db")), START, fake.connector, 0).connected() as market:
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(unhang)
            await market.write("world_channel_send", "a", people=["ann@x.test"], **SEND)
    assert len(fake.calls) == 2 and len(fake.sent) == 1


async def test_connecting_is_tried_again_but_the_work_is_not(tmp_path):
    fake, tries, work = FakeMarket(), [], []

    @contextlib.asynccontextmanager
    async def shaky(session):
        tries.append(1)
        if len(tries) < 3:
            raise ConnectionError("down")
        async with anyio.create_task_group():  # like the real one, it wraps errors in a group
            async with fake.connector(session) as client:
                yield client

    with pytest.raises(ValueError):
        async with Market(Store(str(tmp_path / "s.db")), START, shaky, 0).connected():
            work.append(1)
            raise ValueError("a bug in the work")
    assert len(tries) == 3 and work == [1]


async def test_a_connection_dropped_mid_event_starts_it_again_without_repeating_writes(tmp_path):
    """The real client cancels the work when its connection breaks. This crashed the program in graded run 2."""
    fake, opened = FakeMarket(), []

    @contextlib.asynccontextmanager
    async def dropping(session):
        opened.append(1)
        n = len(opened)

        async def drop():
            await anyio.sleep(0.05)
            raise ConnectionError("dropped")

        async with anyio.create_task_group() as tasks:
            if n == 1:
                tasks.start_soon(drop)
            yield fake
            tasks.cancel_scope.cancel()

    async def slow(market, event):
        await market.write("world_channel_send", event["event_id"], people=["ann@x.test"], **SEND)
        await anyio.sleep(0.2)
        return {"status": "handled", "summary": "finished"}

    fake.connector = dropping
    async with make(tmp_path, fake, slow).open() as door:
        door.store.put("sessions", "r1", START)
        door.store.put("current", "run", "r1")
        answer = await door.handle("deliver", event(), "r1")
    assert answer["status"] == "handled" and len(fake.sent) == 1 and len(opened) == 2


async def test_calls_wait_for_their_turn_without_using_up_their_time(tmp_path, monkeypatch):
    monkeypatch.setattr(market_module, "QUESTION_TIMEOUTS_S", (0.15, 0.15))
    monkeypatch.setattr(market_module, "RETRY_TIMEOUTS_S", (0.15, 0.15))
    fake = FakeMarket()
    fake.delay = 0.1
    async with Market(Store(str(tmp_path / "s.db")), START, fake.connector, 0).connected() as market:
        async with anyio.create_task_group() as tasks:
            for who in ("a", "b", "c"):
                tasks.start_soon(lambda w=who: market.write("ask_person", w, people=[w], repeatable=True, persona_id=w, question="?"))
            tasks.start_soon(market.read, "policy_list")
    assert len(fake.calls) == 4


async def test_market_guards(tmp_path):
    fake = FakeMarket()
    store = Store(str(tmp_path / "s.db"))
    async with Market(store, START, fake.connector, 0).connected() as market:
        with pytest.raises(ValueError):
            await market.write("world_channel_send", "a", **SEND)  # must say who
        fake.refuse = True
        with pytest.raises(Refused):
            await market.write("world_channel_send", "a", people=["ann@x.test"], **SEND)
        fake.refuse = False
        await market.write("world_channel_send", "a", people=["ann@x.test"], **SEND)  # corrected, new key
        market.opt_out(["Ann@X.test ", "ann-linkedin"])
        for who in ("ann@x.test", "ANN-LINKEDIN"):
            with pytest.raises(OptedOut):
                await market.write("world_channel_send", who, people=[who], **SEND)
        store.put("stops", "r1", {})
        with pytest.raises(Stopped):
            await market.write("teamchat_post", "b", text="x")
    assert len(fake.sent) == 1


async def test_no_blind_retry_without_a_key(tmp_path):
    fake = FakeMarket(keyed=False)
    fake.lose = 1
    async with Market(Store(str(tmp_path / "s.db")), START, fake.connector, 0).connected() as market:
        for _ in range(2):
            with pytest.raises(Unavailable):
                await market.write("world_channel_send", "a", people=["ann@x.test"], **SEND)
    assert len(fake.sent) == 1


async def test_relay_answers_and_never_logs_the_token(tmp_path, capsys):
    replies = []

    class Session:
        async def call_tool(self, name, args, **_):
            if name == "endpoint_reply":
                replies.append(args)
            return SimpleNamespace(is_error=False, structured_content={}, content=[])

    async with make(tmp_path, FakeMarket()).open() as door:
        for i, item in enumerate([{"kind": "health"}, {"kind": "call", "tool": "start_session", "args": START},
                                  {"kind": "call", "tool": "nope"}, {"kind": "call", "tool": "deliver"}]):
            await relay.answer_item(Session(), door, {"message_id": f"m{i}", "run_id": "r1", **item})
    assert replies[0]["output"]["contract"] == "operator" and replies[1]["output"]["accepted"]
    assert replies[2]["error"]["code"] == "unknown_tool" and replies[3]["error"]["code"] == "invalid_request"
    assert "SECRET" not in capsys.readouterr().out


async def test_answers_are_opened(tmp_path):
    fake = FakeMarket()
    async with Market(Store(str(tmp_path / "s.db")), START, fake.connector, 0).connected() as market:
        assert await market.read("crm_list_leads") == {"id": 1}
        fake.refuse = True
        with pytest.raises(Refused, match="lead_unknown"):
            await market.read("crm_get_lead", lead_id="nope")


async def test_leftover_work_of_an_older_run_is_dropped(tmp_path):
    """Graded run 2 closed while the program was down, and its leftovers then slowed everything else."""
    started, stuck = [], anyio.Event()

    async def hangs_in_r1(market, event):
        started.append(market.run)
        if market.run == "r1":
            stuck.set()
            await anyio.sleep_forever()
        return {"status": "handled", "summary": "ok"}

    async with make(tmp_path, FakeMarket(), hangs_in_r1).open() as door:
        await door.handle("start_session", START, "r1")
        door.store.put_first("events", "r1/old", {**event("old"), "run_id": "r1", "state": "pending"})
        done = door._begin("r1/old")
        await stuck.wait()
        expired = {**START["world"], "expires_at": "2026-01-05T08:00:00+00:00"}
        await door.handle("start_session", {**START, "run_id": "check", "world": expired}, "check")
        assert not done.is_set()  # a contract check does not end a real run
        await door.handle("start_session", {**START, "run_id": "r2"}, "r2")
        with anyio.fail_after(1):
            await done.wait()
        assert (await door.handle("deliver", event("new"), "r2"))["status"] == "handled"
    async with make(tmp_path, FakeMarket(), hangs_in_r1).open():  # and a restart does not wake it up
        await anyio.sleep(0.05)
    assert started == ["r1", "r2"]


async def test_work_of_an_expired_run_is_not_resumed(tmp_path):
    started = []

    async def note(market, event):
        started.append(event["event_id"])
        return {"status": "handled", "summary": "ok"}

    door = make(tmp_path, FakeMarket(), note)
    door.store.put("sessions", "r1", {**START, "world": {**START["world"], "expires_at": "2026-01-05T08:00:00+00:00"}})
    door.store.put("current", "run", "r1")
    door.store.put("events", "r1/old", {**event("old"), "run_id": "r1", "state": "pending"})
    async with door.open():
        await anyio.sleep(0.05)
    assert started == []


async def test_an_answer_outlives_a_dropped_connection(tmp_path):
    """Graded run 3: the work was done, but the connection dropped before the answer was sent."""
    replies = []

    class Dead:
        async def call_tool(self, *_, **__):
            raise ConnectionError("dropped")

    class Alive:
        async def call_tool(self, name, args, **_):
            if name == "endpoint_reply":
                replies.append(args)
            return SimpleNamespace(is_error=False, structured_content={}, content=[])

    line = relay.Line()
    line.session = Dead()
    async with make(tmp_path, FakeMarket()).open() as door:
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(relay.answer_item, line, door, {"kind": "health", "message_id": "m1"})
            await anyio.sleep(0.05)
            line.session = None  # between two connections
            await anyio.sleep(0.05)
            line.session = Alive()
    assert [r["message_id"] for r in replies] == ["m1"]


async def test_a_new_connection_carries_answers_started_on_the_old_one(tmp_path, monkeypatch):
    replies, sessions, real_sleep = [], [], anyio.sleep

    class Session:
        def __init__(self, n):
            self.n, self.given = n, False

        async def call_tool(self, name, args, **_):
            if name == "endpoint_reply":
                replies.append((self.n, args["message_id"]))
            elif name == "endpoint_inbox_next":
                if self.n == 1 and not self.given:
                    self.given = True
                    item = {"kind": "call", "tool": "deliver", "args": event(), "message_id": "m1", "run_id": "r1"}
                    return SimpleNamespace(is_error=False, structured_content={"item": item}, content=[])
                await anyio.sleep(0.05)
                if self.n == 1:
                    raise TimeoutError()
            return SimpleNamespace(is_error=False, structured_content={}, content=[])

    @contextlib.asynccontextmanager
    async def connect():
        sessions.append(Session(len(sessions) + 1))
        yield sessions[-1]

    async def slow(market, event):
        await real_sleep(0.3)
        return {"status": "handled", "summary": "ok"}

    monkeypatch.setattr(relay, "connect", connect)
    monkeypatch.setattr(relay.anyio, "sleep", lambda s: real_sleep(min(s, 0.05)))
    door = make(tmp_path, FakeMarket(), slow)
    door.store.put("sessions", "r1", START)
    with anyio.move_on_after(1):
        await relay.serve(door)
    assert replies == [(2, "m1")]


async def test_stop_ends_even_reads(tmp_path):
    working, ended = anyio.Event(), []

    async def reads_forever(market, event):
        working.set()
        try:
            await anyio.sleep_forever()
        finally:
            ended.append(event["event_id"])

    async with make(tmp_path, FakeMarket(), reads_forever).open() as door:
        await door.handle("start_session", START, "r1")
        door.store.put_first("events", "r1/e1", {**event(), "run_id": "r1", "state": "pending"})
        door._begin("r1/e1")
        await working.wait()
        assert (await door.handle("stop", {"stop_id": "s"}, "r1"))["stopped"]
        await anyio.sleep(0.05)
        assert ended == ["e1"]


async def test_a_dead_shared_connection_is_waited_for_only_once(tmp_path, monkeypatch):
    """Graded run 4: the network changed, and every question first waited 50 seconds for the dead connection."""
    monkeypatch.setattr(market_module, "RETRY_TIMEOUTS_S", (0.1, 1))
    good, opened, waited = FakeMarket(), [], []

    class Dead:
        async def call_tool(self, *_, **__):
            waited.append(1)
            await anyio.sleep_forever()

    @contextlib.asynccontextmanager
    async def connector(session):
        opened.append(1)
        yield Dead() if len(opened) == 1 else good

    async with Market(Store(str(tmp_path / "s.db")), START, connector, 0).connected() as market:
        for _ in range(3):
            await market.read("policy_list")
    assert len(waited) == 1 and len(good.calls) == 3
