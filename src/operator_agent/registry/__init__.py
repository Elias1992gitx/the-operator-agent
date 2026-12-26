"""The registries: agents, products and the owner as data, checked against a schema.

A new product, rule or agent is a new entry here, not new code.
"""

import json
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[3] / "registries"
Tier = Literal["act", "act_and_tell", "wait", "never"]


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    version: int = Field(ge=1)


class Agent(Entry):
    role: str
    instructions: str
    model: str
    max_tokens: int = Field(gt=0)
    context_tokens: int = Field(gt=0)
    context: list[str]  # the recipe: which sources it sees
    writes: list[Literal["prospect", "work"]]  # memory scopes; business is the owner's only
    triggers: list[str]
    tools: dict[str, Tier]
    lineage: str


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    claim: str
    file: str


class PriceChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_day: int = Field(ge=1)
    prices_cents: dict[str, int]
    reason: str


class Product(Entry):
    status: Literal["draft", "live", "paused", "retired"]
    owner: str
    name: str
    delivers: str
    for_whom: str
    prices_cents: dict[str, int]
    price_note: str
    evidence: list[Evidence]
    limits: list[str]
    objections: dict[str, str] = Field(default_factory=dict)
    channel: Literal["factory-contract-v1", "by-hand"]
    capacity: str
    price_changes: list[PriceChange] = Field(default_factory=list)
    lineage: str

    def prices_on(self, day: int) -> dict[str, int]:
        """The prices in force on one day. This is the only place they come from."""
        due = [c for c in self.price_changes if c.from_day <= day]
        return {**self.prices_cents, **(max(due, key=lambda c: c.from_day).prices_cents if due else {})}


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    text: str
    owner: str
    scope: str
    source: str


class Template(BaseModel):
    """Lines a first email must contain word for word. A new one waits for the owner."""

    model_config = ConfigDict(extra="forbid")
    id: str
    purpose: str
    must_include: list[str] = Field(min_length=1)


class FollowUps(BaseModel):
    model_config = ConfigDict(extra="forbid")
    most: int = Field(ge=0)
    days_apart: int = Field(ge=1)


class Owner(Entry):
    name: str
    goal: str
    measure: str
    calls_wanted: int = Field(gt=0)
    waits_for_owner: list[Literal["template", "quote", "discount", "pilot"]]
    follow_ups: FollowUps
    first_emails_per_week: int = Field(gt=0)
    model_usd_per_day: float = Field(gt=0)
    may_resume: list[str]  # who may turn the kill switch off
    first_offer: str  # the product to offer when nothing speaks for another one
    templates: list[Template]
    rules: list[Rule] = Field(min_length=10)
    lineage: str


def load(kind: str, schema: type[Entry], root: Path = ROOT) -> dict[str, Entry]:
    entries = {}
    for path in sorted((root / kind).glob("*.yaml")):
        entry = schema.model_validate(yaml.safe_load(path.read_text()))
        if entry.id != path.stem:
            raise ValueError(f"{path.name}: the id must match the file name")
        entries[entry.id] = entry
    return entries


def write_schemas(root: Path = ROOT) -> None:
    """The models above are the source; these files are a readable copy. A test fails if they differ."""
    (root / "schemas").mkdir(exist_ok=True)
    for name, model in (("agent", Agent), ("product", Product), ("owner", Owner)):
        (root / "schemas" / f"{name}.schema.json").write_text(json.dumps(model.model_json_schema(), indent=2) + "\n")


def agents(root: Path = ROOT) -> dict[str, Agent]:
    return load("agents", Agent, root)  # type: ignore[return-value]


def products(root: Path = ROOT) -> dict[str, Product]:
    return load("products", Product, root)  # type: ignore[return-value]


def owners(root: Path = ROOT) -> dict[str, Owner]:
    return load("owner", Owner, root)  # type: ignore[return-value]


def business(owner_id: str, day: int, root: Path = ROOT) -> dict[str, Any]:
    """What the agents may know about the business on one day, built only from the registry entries."""
    owner = owners(root)[owner_id]
    live = [p for p in products(root).values() if p.owner == owner_id and p.status == "live"]  # a draft is never offered
    live.sort(key=lambda p: p.id != owner.first_offer)
    prices = []
    for p in live:
        for unit, cents in p.prices_on(day).items():
            prices.append({"product_id": p.id, "name": f"{p.name}, {unit}", "price_cents": cents, "is_pilot": unit == "pilot"})
    return {
        "from_registry": owner_id,
        "versions": {owner_id: owner.version, **{p.id: p.version for p in live}},
        "prices": prices,
        "products": [f"{p.id}: {p.name}. {p.delivers}. For: {p.for_whom}. {p.price_note} Limits you must state when they matter: "
                     + "; ".join(p.limits) + "." + "".join(f" If asked \"{q}\": {a}" for q, a in p.objections.items()) for p in live],
        "evidence": [{"id": e.id, "claim": e.claim, "file": e.file, "product": p.id} for p in live for e in p.evidence],
        "not_offered": [x for p in live for x in p.limits],
        "rules": [f"{r.id}. {r.text}" for r in owner.rules] + (["How to get an approval: quote and order_pilot ask the owner by themselves and wait. "
                                                                "Never hand a company over because something waits for approval."] if owner.waits_for_owner else []),
        "first_offer": owner.first_offer,
        "waits_for_owner": list(owner.waits_for_owner),
        "follow_ups": owner.follow_ups.model_dump(),
        "first_emails_per_week": owner.first_emails_per_week,
        "calls_wanted": owner.calls_wanted,
        "model_usd_per_day": owner.model_usd_per_day,
        "templates": [t.model_dump() for t in owner.templates],
        "min_free_company_size": 0,
    }
