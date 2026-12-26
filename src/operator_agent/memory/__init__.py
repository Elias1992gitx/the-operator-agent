"""What one run knows, on disk: facts in three scopes, and the state of its work.

Every fact keeps its source and time. A newer fact replaces an older one without
deleting it; a person's facts can be forgotten.
"""

from typing import Any

from operator_agent.runtime.store import Store


class Memory:
    def __init__(self, store: Store, run: str) -> None:
        self.store, self.run = store, run

    # --- plain state: people, leads, orders...
    def get(self, name: str, default: Any = None) -> Any:
        value = self.store.get("state", f"{self.run}/{name}")
        return default if value is None else value

    def put(self, name: str, value: Any) -> None:
        self.store.put("state", f"{self.run}/{name}", value)

    def update(self, name: str, **changes: Any) -> dict[str, Any]:
        value = {**self.get(name, {}), **changes}
        self.put(name, value)
        return value

    def append(self, name: str, item: Any) -> None:
        self.put(name, [*self.get(name, []), item])

    # --- facts
    def _facts(self) -> list[dict[str, Any]]:
        return self.get("facts", [])

    def remember(self, scope: str, subject: str, text: str, source: str, at: str,
                 kind: str = "fact", replaces: str | None = None) -> str:
        """subject: a person, a company or a product. Saying the same thing twice changes nothing."""
        facts = self._facts()
        for f in facts:
            if (f["scope"], f["subject"], f["text"], f["status"]) == (scope, subject, text, "active"):
                return f["id"]
        new = {"id": f"f{len(facts) + 1}", "scope": scope, "subject": subject, "text": text, "source": source,
               "time": at, "kind": kind, "status": "active", "replaced_by": None}
        for f in facts:
            if replaces and f["id"] == replaces and f["scope"] == scope and f["subject"] == subject:
                f.update(status="replaced", replaced_by=new["id"])
        self.put("facts", [*facts, new])
        return new["id"]

    def recall(self, scope: str, subjects: set[str] | None = None, kind: str | None = None) -> list[dict[str, Any]]:
        return [f for f in self._facts() if f["scope"] == scope and f["status"] == "active"
                and (subjects is None or f["subject"] in subjects) and (kind is None or f["kind"] == kind)]

    def close(self, fact_id: str) -> None:
        self.put("facts", [{**f, "status": "closed"} if f["id"] == fact_id else f for f in self._facts()])

    def forget(self, subject: str) -> int:
        """Delete what a person said. The opt-out itself is kept elsewhere, so nobody contacts them again."""
        gone = [f for f in self._facts() if f["scope"] == "prospect" and f["subject"] == subject]
        self.put("facts", [{**f, "text": "", "status": "forgotten"} if f in gone else f for f in self._facts()])
        return len(gone)
