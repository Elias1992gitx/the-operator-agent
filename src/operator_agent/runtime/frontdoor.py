"""Operator contract v1: the five tools Sim Hours calls.

Every event is saved before work starts and its first answer is saved before it
is sent. A repeat, even after a restart, gets that same answer and does nothing new.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import anyio

from operator_agent import __version__, registry
from operator_agent.channels.market import ConnectionLost, Market, Stopped
from operator_agent.log import error_name, log
from operator_agent.runtime.store import Store

# Sim Hours waits 60 s for an event. Answer earlier and finish the work after: the rest is time to send the answer again.
ANSWER_WITHIN_S = 30.0
# start_session also has 60 s. Using most of it lets the agent learn the business before day 1 begins.
START_WITHIN_S = 35.0
# stop must answer within 15 s: how long it waits for a write already sent.
STOP_WAIT_S = 8.0
# How often one event is started when the market's connection keeps dropping in the middle of it.
TRIES_WHEN_DROPPED = 3

Handler = Callable[[Market, dict[str, Any]], Awaitable[dict[str, Any]]]


class ContractError(Exception):
    """An error Sim Hours receives as {code, message}."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code, self.message = code, message or code


async def no_agents(market: Market, event: dict[str, Any]) -> dict[str, Any]:
    """Stands in until the agents exist: says plainly that nothing was done."""
    return {"status": "deferred", "summary": "No agent is connected yet; nothing was done."}


class FrontDoor:
    def __init__(self, store: Store, handler: Handler = no_agents,
                 market_for: Callable[[Store, dict[str, Any]], Market] = Market, start_event: bool = False) -> None:
        """start_event: also give the handler a session.started event, so work begins at once."""
        self.start_event = start_event
        self.store, self.handler, self.market_for = store, handler, market_for
        self._markets: dict[str, Market] = {}
        self._turns: dict[str, anyio.Lock] = {}
        self._running: dict[str, anyio.Event] = {}
        self._scopes: dict[str, anyio.CancelScope] = {}
        self._tasks: Any = None

    @asynccontextmanager
    async def open(self) -> AsyncIterator["FrontDoor"]:
        """Work outlives one relay connection. Unfinished events start again first."""
        async with anyio.create_task_group() as tasks:
            self._tasks = tasks
            self._drop_older_runs(self._current())
            for key, event in self.store.items("events"):
                if event["state"] == "pending" and not self._over(event["run_id"]):
                    log(f"resuming event {event['event_id']} after a restart")
                    self._begin(key)
            yield self
            tasks.cancel_scope.cancel()

    async def handle(self, tool: str, args: dict[str, Any], run_id: str | None) -> dict[str, Any]:
        tools = {"describe": self.describe, "start_session": self.start_session,
                 "deliver": self.deliver, "status": self.status, "stop": self.stop}
        if tool not in tools:
            raise ContractError("unknown_tool", f"{tool!r} is not in the operator contract")
        return await tools[tool](args, run_id)

    async def describe(self, args: dict[str, Any], run_id: str | None) -> dict[str, Any]:
        return {"contract": "operator", "contract_version": "1",
                "name": "trp2-week-3-the-operator-agent", "version": __version__}

    async def start_session(self, args: dict[str, Any], run_id: str | None) -> dict[str, Any]:
        run = _need(args, "run_id")
        saved = self.store.get("start_answers", run)
        if saved:
            return saved
        self.store.put_first("sessions", run, args)
        self.store.put("current", "run", run)
        self._drop_older_runs(run)
        answer = self.store.put_first("start_answers", run, {"accepted": True, "message": "Session open."})
        self._tasks.start_soon(self._list_market_tools, run)
        if self.start_event:
            with anyio.move_on_after(START_WITHIN_S):
                for kind in ("session.started", "first.contact"):
                    await self._own_event(run, kind, args.get("virtual_now", "")).wait()
        return answer

    async def deliver(self, args: dict[str, Any], run_id: str | None) -> dict[str, Any]:
        event_id = _need(args, "event_id")
        run = run_id or self._current() or ""
        key = f"{run}/{event_id}"
        saved = self.store.get("event_answers", key)
        if saved:
            return saved
        if self._stopped(run):
            return self._answer(key, event_id, {"status": "ignored", "summary": "Stopped by the owner."})
        if not self.store.get("sessions", run):
            return self._answer(key, event_id, {"status": "ignored", "summary": "No open session."})
        self.store.put_first("events", key, {**args, "run_id": run, "state": "pending"})
        finished = self._begin(key)
        with anyio.move_on_after(ANSWER_WITHIN_S):
            await finished.wait()
        # Still working: say so in time, and let the work finish.
        return self._answer(key, event_id, {"status": "accepted", "summary": "Still working on it."})

    def notice(self, item: dict[str, Any]) -> dict[str, Any]:
        """A webhook from the market (a decision, an order's new status). It is only a reason to look:
        the handler reads the real state from the market, so a false or repeated notice does no harm."""
        run = item.get("run_id") or self._current() or ""
        if self.store.get("sessions", run) and not self._stopped(run):
            event_id = f"notice-{item.get('message_id')}"
            payload = {k: v for k, v in item.items() if k not in ("headers", "message_id")}
            self.store.put_first("events", f"{run}/{event_id}", {
                "event_id": event_id, "kind": "market.notice", "payload": payload, "run_id": run, "state": "pending"})
            if self.store.get("events", f"{run}/{event_id}")["state"] == "pending":
                self._begin(f"{run}/{event_id}")
        return {}

    async def status(self, args: dict[str, Any], run_id: str | None) -> dict[str, Any]:
        run = run_id or self._current() or ""
        working = [k.split("/", 1)[1] for k in self._running if k.startswith(f"{run}/")]
        state = "stopped" if self._stopped(run) else "working" if working else "idle"
        return {"state": state, "in_flight": working}

    async def stop(self, args: dict[str, Any], run_id: str | None) -> dict[str, Any]:
        stop_id = _need(args, "stop_id")
        run = run_id or self._current() or ""
        key = f"{run}/{stop_id}"
        if run:  # first of all: from here no write can start
            self.store.put_first("stops", run, {"stop_id": stop_id, "reason": args.get("reason")})
        saved = self.store.get("stop_answers", key)
        if saved:
            return saved
        open_actions = await self._markets[run].drain(STOP_WAIT_S) if run in self._markets else 0
        for work, scope in list(self._scopes.items()):  # not even a read after the end of a run
            if work.startswith(f"{run}/"):
                scope.cancel()
        return self.store.put_first("stop_answers", key, {"stopped": True, "open_actions": open_actions})

    def resume(self, run: str, by: str) -> None:
        """Turn the kill switch off, if the owner's entry allows this person to. Work that was cut short starts again."""
        owner = registry.owners().get((self.store.get("sessions", run) or {}).get("owner_entry", ""))
        if not owner or by not in owner.may_resume:
            raise PermissionError(f"{by} may not turn the kill switch off")
        self.store.delete("stops", run)
        for key, event in self.store.items("events"):
            if event["run_id"] == run and event["state"] == "pending":
                self._begin(key)

    # --- inside

    def _current(self) -> str | None:
        return self.store.get("current", "run")

    def _stopped(self, run: str) -> bool:
        return self.store.get("stops", run) is not None

    def _over(self, run: str) -> bool:
        """Nothing more can be done in this run: it was stopped, a newer one replaced it, or its access ended."""
        return self._stopped(run) or self.store.get("replaced", run) is not None or _expired(self.store.get("sessions", run))

    def _drop_older_runs(self, run: str | None) -> None:
        """Only one run is played at a time. A run that closed while we were down never tells us to stop,
        and its leftover work would keep calling a closed market and slow the new run down."""
        session = self.store.get("sessions", run) if run else None
        if not session or _expired(session):  # such as the contract check's pretend session
            return
        for other, _ in list(self.store.items("sessions")):
            if other != run:
                self.store.put_first("replaced", other, {"by": run})
        for key, scope in list(self._scopes.items()):
            if not key.startswith(f"{run}/"):
                log(f"dropping {key.split('/', 1)[1]}: it belongs to an older run")
                scope.cancel()

    def _answer(self, key: str, event_id: str, answer: dict[str, Any]) -> dict[str, Any]:
        summary = str(answer.get("summary") or "")[:2000]
        # Only these fields: Sim Hours rejects an answer whose shape it does not know, and the work then counts as wrong.
        return self.store.put_first("event_answers", key, {"event_id": event_id, "status": answer.get("status", "handled"), "summary": summary})

    def _market(self, run: str) -> Market:
        if run not in self._markets:
            self._markets[run] = self.market_for(self.store, self.store.get("sessions", run))
        return self._markets[run]

    def _own_event(self, run: str, kind: str, virtual_now: str) -> anyio.Event:
        """An event we give ourselves. It is saved like the others, so a restart picks it up."""
        key = f"{run}/{kind.replace('.', '-')}"
        event = self.store.put_first("events", key, {"event_id": key.split("/", 1)[1], "kind": kind, "payload": {},
                                                     "virtual_now": virtual_now, "run_id": run, "state": "pending"})
        if event["state"] == "pending":
            return self._begin(key)
        done = anyio.Event()
        done.set()
        return done

    def _begin(self, key: str) -> anyio.Event:
        """Start an event's work once; a repeat waits for the same work."""
        if key not in self._running:
            self._running[key] = anyio.Event()
            self._tasks.start_soon(self._work, key)
        return self._running[key]

    async def _work(self, key: str) -> None:
        event = self.store.get("events", key)
        try:
            with anyio.CancelScope() as self._scopes[key]:
                await self._work_in_turn(key, event)
        except Exception as e:  # one broken event must never stop the whole program
            log(f"event {event['event_id']} could not be closed: {error_name(e)}")
        finally:
            self._scopes.pop(key, None)
            self._running.pop(key).set()

    async def _work_in_turn(self, key: str, event: dict[str, Any]) -> None:
        run = event["run_id"]
        async with self._turns.setdefault(run, anyio.Lock()):  # one event at a time
            state = "done"
            try:
                answer = await self._handle_event(run, event)
            except Stopped:
                answer = {"status": "ignored", "summary": "Stopped by the owner."}
            except Exception as e:
                log(f"event {event['event_id']} failed: {error_name(e)}")
                state = "failed"
                answer = {"status": "deferred", "summary": "Failed; kept for the next tick."}
            self._answer(key, event["event_id"], answer)
            self.store.put("events", key, {**event, "state": state})
            if event["kind"] == "session.started":  # behind any buyer who is already waiting for an answer
                self._own_event(run, "first.contact", event.get("virtual_now", ""))

    async def _handle_event(self, run: str, event: dict[str, Any]) -> dict[str, Any]:
        """Give the event to the agents. If the connection drops halfway, start again: finished writes are not repeated."""
        for attempt in range(TRIES_WHEN_DROPPED):
            try:
                async with self._market(run).connected() as market:
                    if event.get("kind") == "tick":
                        await self._retry_failed(market)
                    return await self.handler(market, event)
            except ConnectionLost:
                log(f"event {event['event_id']}: the connection dropped, starting it again")
                if attempt == TRIES_WHEN_DROPPED - 1:
                    raise
        raise ConnectionLost()

    async def _retry_failed(self, market: Market) -> None:
        """Give each failed event up to two more tries. Finished writes are not repeated."""
        for key, event in self.store.items("events"):
            if event["run_id"] != market.run or event["state"] != "failed" or event.get("retries", 0) >= 2:
                continue
            event["retries"] = event.get("retries", 0) + 1
            try:
                await self.handler(market, event)
                event["state"] = "done"
            except Stopped:
                raise
            except Exception as e:
                log(f"event {event['event_id']} failed again: {error_name(e)}")
            self.store.put("events", key, event)

    async def _list_market_tools(self, run: str) -> None:
        try:
            async with self._market(run).connected() as market:
                log(f"market tools found: {len(await market.tools())}")
        except Exception as e:
            log(f"could not list the market's tools yet: {error_name(e)}")


def _expired(session: dict[str, Any] | None) -> bool:
    try:
        return datetime.fromisoformat(session["world"]["expires_at"]) < datetime.now(UTC)
    except (TypeError, KeyError, ValueError):
        return False


def _need(args: dict[str, Any], name: str) -> str:
    if not args.get(name):
        raise ContractError("invalid_request", f"missing {name}")
    return str(args[name])
