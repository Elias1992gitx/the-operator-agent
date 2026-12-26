"""Delivery channels, chosen by name in a product's registry entry.

FactoryContract has the two calls of the Week 2 harness's front door, `submit_order` and `order_status`.
It is a stand-in: no order reaches the real harness.
"""

from typing import Any


class FactoryContract:
    """accepted -> building -> live. One pilot starts each week."""

    per_week = 1
    states = ((0, "accepted"), (2, "building"), (4, "live"))

    def submit_order(self, world: Any, order: dict[str, Any]) -> dict[str, Any]:
        orders, week = world.s["orders"], int(order["start_week"].split("-")[1])
        if order["order_id"] in orders:  # the same order id twice is one order
            return self._answer(orders[order["order_id"]])
        this_week = world.s["day"] // 7 + 1
        counts = {w: sum(o["channel"] == order["channel"] and o["start_week"] == f"week-{w}" for o in orders.values()) for w in range(1, 5)}
        free = [w for w in range(this_week, 5) if counts[w] < self.per_week]
        if week not in free:
            return {"error": "week_not_free", "detail": f"Weeks that are free: {', '.join(f'week-{w}' for w in free) or 'none this month'}."}
        orders[order["order_id"]] = {**order, "placed_day": world.s["day"]}
        return self._answer(orders[order["order_id"]])

    def order_status(self, world: Any, order_id: str) -> dict[str, Any]:
        o = world.s["orders"][order_id]
        begins = max(o["placed_day"], (int(o["start_week"].split("-")[1]) - 1) * 7)
        failed = world.script.get("failing_orders", {}).get(order_id)
        state = "accepted"
        for after, name in self.states:
            if after and world.s["day"] >= begins + after:
                state = name
        if failed and world.s["day"] >= begins + 2:
            return {"order_id": order_id, "status": "failed", "start_week": o["start_week"], "reason": failed}
        return {"order_id": order_id, "status": state, "start_week": o["start_week"]}

    def _answer(self, o: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "order_id": o["order_id"], "status": "accepted", "start_week": o["start_week"]}


class ByHand(FactoryContract):
    """A person makes and sends it: two a week."""

    per_week = 2
    states = ((0, "accepted"), (2, "in_progress"), (4, "delivered"))


CHANNELS = {"factory-contract-v1": FactoryContract(), "by-hand": ByHand()}
