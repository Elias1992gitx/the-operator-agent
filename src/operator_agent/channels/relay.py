"""The relay: our app connects out to Sim Hours, takes each call and answers it.

Adapted from the Week 2 harness (frontdoor/relay.py).
"""

import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import anyio
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

from operator_agent import config
from operator_agent.log import error_name, log
from operator_agent.runtime.frontdoor import ContractError, FrontDoor

POLLERS = 2  # Sim Hours allows 4 at once; a restart briefly holds 2 old ones
POLL_WAIT_S = 20
CONNECT_TIMEOUT_S = 10
CALL_TIMEOUT_S = 8
REPLY_WITHIN_S = 58  # Sim Hours waits 60 s for an answer
FAILED_POLLS_BEFORE_RECONNECT = 2
FAST = {"describe", "status", "stop"}  # answered at once, so no acknowledgement is needed


@asynccontextmanager
async def connect() -> AsyncIterator[ClientSession]:
    http = create_mcp_http_client(headers={"Authorization": f"Bearer {config.RELAY_KEY}"})
    async with http, streamable_http_client(config.RELAY_URL, http_client=http) as (read, write):
        async with ClientSession(read, write) as session:
            with anyio.fail_after(CONNECT_TIMEOUT_S):
                await session.initialize()
            yield session


class Line:
    """The connection in use now. An answer outlives a dropped connection: it is sent over the next one.
    In graded run 3 the work was done, but three answers were lost together with the connection."""

    def __init__(self) -> None:
        self.session: Any = None

    async def call_tool(self, name: str, args: dict[str, Any]) -> Any:
        if self.session is None:
            raise ConnectionError("not connected")
        with anyio.fail_after(CALL_TIMEOUT_S):
            return await self.session.call_tool(name, args)


def _json(result: Any) -> Any:
    text = " ".join(c.text for c in result.content or [] if getattr(c, "text", None))
    if result.is_error:
        raise RuntimeError(text[:200])
    return result.structured_content if result.structured_content is not None else json.loads(text or "null")


async def answer_item(session: Any, door: FrontDoor, item: dict[str, Any]) -> None:
    """Answer one item. Never raises, so one bad item cannot end the connection."""
    message_id, kind = item.get("message_id", "?"), item.get("kind")
    until = time.monotonic() + REPLY_WITHIN_S
    tool = item.get("tool") or ("describe" if kind == "health" else "")
    try:
        async with anyio.create_task_group() as tasks:
            if tool not in FAST:
                tasks.start_soon(_acknowledge, session, message_id)
            reply: dict[str, Any] = {"message_id": message_id}
            try:
                if kind in ("call", "health"):
                    reply["output"] = await door.handle(tool, item.get("args") or {}, item.get("run_id"))
                elif kind == "webhook":
                    reply["output"] = door.notice(item)
                elif kind == "probe":
                    reply["output"] = {"status": 200, "body": {}}
                else:
                    raise ContractError("unknown_kind", f"unknown item kind {kind!r}")
            except ContractError as e:
                reply["error"] = {"code": e.code, "message": e.message[:500]}
            except Exception as e:
                reply["error"] = {"code": "internal_error", "message": error_name(e)}
            await _reply(session, reply, until)
            log(f"{kind} {tool}: {'error ' + reply['error']['code'] if 'error' in reply else 'answered'}")
    except Exception as e:
        log(f"item {message_id} was not answered: {error_name(e)}")


async def _acknowledge(session: Any, message_id: str) -> None:
    try:
        await session.call_tool("endpoint_inbox_ack", {"message_id": message_id})
    except Exception as e:  # harmless: the item is offered again, and repeats are safe
        log(f"could not acknowledge an item: {error_name(e)}")


async def _reply(session: Any, reply: dict[str, Any], until: float) -> None:
    """Send the answer, and try again until Sim Hours stops waiting for it."""
    refused = 0
    while True:
        try:
            _json(await session.call_tool("endpoint_reply", reply))
            return
        except Exception as e:
            refused += isinstance(e, RuntimeError)  # Sim Hours itself said no
            if refused >= 2 or time.monotonic() + 1 > until:
                raise
            await anyio.sleep(0.5)


async def _poll(session: Any, line: Any, door: FrontDoor, tasks: Any) -> None:
    failures = 0
    while True:
        try:
            with anyio.fail_after(POLL_WAIT_S + 8):
                data = _json(await session.call_tool(
                    "endpoint_inbox_next", {"wait_s": POLL_WAIT_S}, read_timeout_seconds=POLL_WAIT_S + 20))
            failures = 0
        except Exception as e:
            if "relay_too_many_polls" in str(e):
                await anyio.sleep(POLL_WAIT_S)
                continue
            failures += 1
            if failures >= FAILED_POLLS_BEFORE_RECONNECT or isinstance(e, TimeoutError):  # silence means the connection is dead
                raise
            await anyio.sleep(1)
            continue
        item = data.get("item") if isinstance(data, dict) else None
        if item:
            tasks.start_soon(answer_item, line, door, item)


async def serve(door: FrontDoor) -> None:
    """Take calls until stopped, and reconnect whenever the connection drops."""
    line = Line()
    async with door.open(), anyio.create_task_group() as answers:  # answers outlive one connection
        wait = 1
        while True:
            try:
                async with connect() as session:
                    line.session = session
                    log("connected to Sim Hours; waiting for calls")
                    wait = 1
                    async with anyio.create_task_group() as tasks:
                        for _ in range(POLLERS):
                            tasks.start_soon(_poll, session, line, door, answers)
            except Exception as e:
                line.session = None
                log(f"connection lost ({error_name(e)}); trying again in {wait} s")
                await anyio.sleep(wait)
                wait = min(wait * 2, 5)
