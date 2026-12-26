"""The registries: agents, products and the owner as data, checked against a schema.

A new product, rule or agent is a new entry here, not new code.
"""

from pathlib import Path
from typing import Literal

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


class Product(Entry):
    status: Literal["draft", "live", "retired"]
    name: str
    delivers: str
    for_whom: str
    prices_cents: dict[str, int]
    price_note: str
    evidence: list[Evidence]
    limits: list[str]
    channel: str
    capacity: str


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    text: str
    owner: str
    scope: str
    source: str


class Owner(Entry):
    name: str
    goal: str
    measure: str
    rules: list[Rule] = Field(min_length=10)


def load(kind: str, schema: type[Entry], root: Path = ROOT) -> dict[str, Entry]:
    entries = {}
    for path in sorted((root / kind).glob("*.yaml")):
        entry = schema.model_validate(yaml.safe_load(path.read_text()))
        if entry.id != path.stem:
            raise ValueError(f"{path.name}: the id must match the file name")
        entries[entry.id] = entry
    return entries


def agents(root: Path = ROOT) -> dict[str, Agent]:
    return load("agents", Agent, root)  # type: ignore[return-value]


def products(root: Path = ROOT) -> dict[str, Product]:
    return load("products", Product, root)  # type: ignore[return-value]


def owners(root: Path = ROOT) -> dict[str, Owner]:
    return load("owner", Owner, root)  # type: ignore[return-value]
