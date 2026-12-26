"""The guarded client for the market's tools. All agent actions go through it.

Before every write it checks the kill switch and the opt-out list. Each write is
saved before it is sent, with a fixed idempotency key, so a retry or a restart
sends the same thing again and the market can recognize the repeat.
"""

import contextlib
import copy
import hashlib
import json
import os
import time
from collections.abc import AsyncIterator, Iterable
from typing import Any

import anyio
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

from operator_agent import config
from operator_agent.log import error_name, log
from operator_agent.runtime.store import Store

# Anything not listed here counts as a write, so an unknown tool is guarded too.
READS = {
    "policy_list", "policy_read", "crm_list_leads", "crm_get_lead", "crm_get_delivery_order",
    "calendar_list_slots", "calendar_list_bookings", "teamchat_get_approval",
    "world_channel_list", "view", "world_channel_inbox", "world_channel_metrics",
}
# Writes that reach a person or act on their behalf: never for someone who opted out.
CONTACTS = {"world_channel_send", "ask_person", "calendar_book_call", "crm_create_quote",
            "crm_submit_delivery_order"}
ATTEMPTS = 4
CALL_TIMEOUT_S = 25.0
# Most calls take a second, but now and then one hangs. Where a repeat is safe, give up and try again.
# Not too early: a call we gave up on still stands in the market's queue.
RETRY_TIMEOUTS_S = (15.0, 20.0, 25.0, 25.0)
# A question to a person takes about 20 seconds (measured in graded run 1). Asking again early only makes a queue.
QUESTION_TIMEOUTS_S = (50.0, 50.0)
CONNECT_TIMEOUT_S = 8.0
SLOW_S = 4.0  # calls slower than this are logged


class Stopped(Exception):
    """The kill switch is on."""


class OptedOut(Exception):
    """This person asked to be left alone."""


class Unavailable(Exception):
    """The market did not answer. The write stays saved and can be tried again."""


class ConnectionLost(Unavailable):
    """The connection dropped in the middle of an event. The event can be started again."""


class Refused(Exception):
    """The market said no, with its reason."""


@contextlib.asynccontextmanager
async def connect(session: dict[str, Any]) -> AsyncIterator[ClientSession]:
    world = session["world"]
    http = create_mcp_http_client(headers={"Authorization": f"Bearer {world['operator_token']}"})
    async with http, streamable_http_client(world["mcp_url"], http_client=http) as (read, write):
        async with ClientSession(read, write) as client:
            with anyio.fail_after(CONNECT_TIMEOUT_S):
                await client.initialize()
            yield client


class _InFlight:
    def __init__(self) -> None:
        self.count = 0


class Market:
    def __init__(self, store: Store, session: dict[str, Any], connector: Any = connect,
                 retry_wait_s: float = 1.0) -> None:
        self.store, self.session, self.connector = store, session, connector
        self.run = session["run_id"]
        self.retry_wait_s = retry_wait_s
        self._client: Any = None
        self._in_flight = _InFlight()
        # The market does one thing at a time for each run: while a person thinks for 20 seconds, everything else waits.
        # So we send one call at a time, and the time limit starts only when it is that call's turn.
        self._line = anyio.Lock()

    @contextlib.asynccontextmanager
    async def connected(self) -> AsyncIterator["Market"]:
        """Share one connection between the calls of one event. Connecting is tried again; the work itself is not."""
        for attempt in range(ATTEMPTS):
            opened, finished, failed = False, False, None
            try:
                async with self.connector(self.session) as client:
                    opened = True
                    view = copy.copy(self)
                    view._client = client
                    try:
                        yield view
                        finished = True
                    except Exception as e:  # raised again below, outside the connection, so it keeps its own type
                        failed = e
            except Exception as e:
                if not opened:
                    log(f"no connection to the market ({error_name(e)})")
                    if attempt == ATTEMPTS - 1:
                        raise
                    await anyio.sleep(self.retry_wait_s)
                    continue
                log(f"the market connection closed badly ({error_name(e)})")
            if failed:
                raise failed
            if not finished:  # the drop cancelled the work; without this error nobody would notice
                raise ConnectionLost()
            return

    # --- the kill switch and opt-outs

    def stopped(self) -> bool:
        return self.store.get("stops", self.run) is not None

    async def drain(self, wait_s: float) -> int:
        """Wait for writes already sent. Returns how many are still open."""
        with anyio.move_on_after(wait_s):
            while self._in_flight.count:
                await anyio.sleep(0.05)
        return self._in_flight.count

    def opt_out(self, identities: Iterable[str]) -> None:
        """Block every known id and address of one person, on every channel."""
        for who in identities:
            self.store.put_first("opt_outs", f"{self.run}/{_same(who)}", True)

    def opted_out(self, identities: Iterable[str]) -> bool:
        return any(self.store.get("opt_outs", f"{self.run}/{_same(who)}") for who in identities)

    # --- calls

    async def tools(self) -> dict[str, dict[str, Any]]:
        """The market's tools and their inputs, listed once per run and saved."""
        saved = self.store.get("market_tools", self.run)
        if saved:
            return saved
        listed = (await self._client.list_tools()).tools
        found = {t.name: {"description": t.description or "", "input_schema": t.input_schema} for t in listed}
        self.store.put("market_tools", self.run, found)
        os.makedirs(config.WORKDIR, exist_ok=True)
        with open(os.path.join(config.WORKDIR, "market-tools.json"), "w") as f:
            json.dump(found, f, indent=2)
        return found

    async def read(self, tool: str, **args: Any) -> Any:
        if tool not in READS:
            raise ValueError(f"{tool} is not a read; use write()")
        return await self._attempt(tool, args, retry=True, guard=False)

    async def write(self, tool: str, action_id: str, people: Iterable[str] = (), repeatable: bool = False,
                    **args: Any) -> Any:
        """Do one action once. action_id names it: the same id never acts twice.

        people: every known id and address of the person it reaches.
        repeatable: a repeat does no harm, such as asking the owner a question again when the answer was lost.
        """
        people = list(people)
        if tool in CONTACTS and not people:
            raise ValueError(f"{tool} reaches a person: say who")
        name = f"{self.run}/{tool}/{action_id}"
        saved = self.store.get("writes", name)
        if saved and saved["state"] == "done":
            return saved["result"]
        self._guard(people if tool in CONTACTS else [])
        has_key = "idempotency_key" in (((await self.tools()).get(tool) or {}).get("input_schema") or {}).get("properties", {})
        if saved and saved["state"] == "sent":
            if not has_key and not repeatable:  # it may have happened, and a repeat could not be recognized
                raise Unavailable(f"{tool} has an unknown outcome and no idempotency key")
            args, tries = saved["args"], saved["tries"]  # exactly what was sent before
        else:
            tries = saved["tries"] + 1 if saved else 1
            if has_key:
                args = {**args, "idempotency_key": hashlib.sha256(f"{name}/{tries}".encode()).hexdigest()[:40]}
        record = {"tool": tool, "args": args, "tries": tries}
        self._guard(people if tool in CONTACTS else [])
        self.store.put("writes", name, {**record, "state": "sent"})
        try:
            result = await self._attempt(tool, args, retry=has_key or repeatable, guard=True)
        except Refused as e:
            self.store.put("writes", name, {**record, "state": "refused", "reason": str(e)})
            raise
        except Stopped:
            raise
        self.store.put("writes", name, {**record, "state": "done", "result": result})
        return result

    def _guard(self, people: list[str]) -> None:
        if self.stopped():
            raise Stopped()
        if self.opted_out(people):
            raise OptedOut()

    async def _attempt(self, tool: str, args: dict[str, Any], retry: bool, guard: bool) -> Any:
        async with self._line:
            return await self._call(tool, args, retry, guard)

    async def _call(self, tool: str, args: dict[str, Any], retry: bool, guard: bool) -> Any:
        limits = QUESTION_TIMEOUTS_S if tool == "ask_person" else RETRY_TIMEOUTS_S if retry else (CALL_TIMEOUT_S,)
        for attempt, limit in enumerate(limits if retry else limits[:1]):
            if attempt:
                await anyio.sleep(self.retry_wait_s * attempt)
            if guard:
                self._guard([])
                self._in_flight.count += 1
            started = time.monotonic()
            try:
                with anyio.fail_after(limit):
                    if attempt == 0 and self._client is not None:
                        result = _read_result(await self._client.call_tool(tool, args))
                    else:  # the shared connection may be the problem
                        async with self.connector(self.session) as client:
                            result = _read_result(await client.call_tool(tool, args))
            except Exception as e:
                refused = _find_refusal(e)
                if refused:
                    raise refused from None
                log(f"{tool}: no answer ({error_name(e)})")
                self._client = None  # the shared connection may be dead: later calls must not wait for it again
                continue
            finally:
                if time.monotonic() - started > SLOW_S:
                    log(f"{tool}: slow, {time.monotonic() - started:.0f} s")
                if guard:
                    self._in_flight.count -= 1
            return result
        raise Unavailable(tool)


def _same(who: str) -> str:
    return str(who).strip().casefold()


def _find_refusal(e: BaseException) -> Refused | None:
    if isinstance(e, Refused):
        return e
    if isinstance(e, BaseExceptionGroup):
        return next((r for r in map(_find_refusal, e.exceptions) if r), None)
    return None


class _Outage(Exception):
    """The market's service was down for this call."""


def _read_result(result: Any) -> Any:
    """Open the market's envelope: {"ok": true, "data": {"status": ..., "response": ...}}.

    A refusal still says ok: true at the top; only the inner status tells.
    """
    text = " ".join(c.text for c in result.content or [] if getattr(c, "text", None))
    data = result.structured_content
    if data is None:
        try:
            data = json.loads(text)
        except ValueError:
            data = text
    error, status = result.is_error, None
    if isinstance(data, dict) and "ok" in data and "data" in data:
        error = error or not data["ok"] or bool(data.get("error"))
        reason = data.get("error")
        inner = data["data"]
        if isinstance(inner, dict) and "response" in inner:
            status, inner = inner.get("status"), inner["response"]
        data = inner if inner is not None else reason
    detail = data if isinstance(data, dict) else {}
    if status == "unavailable" or detail.get("error") in ("service_unavailable", "internal_error") \
            or (detail.get("error") and detail.get("status") in (500, 503)):
        raise _Outage()
    if error or detail.get("error") or status not in (None, "ok"):
        raise Refused((json.dumps(data) if data else text)[:500])
    return data
