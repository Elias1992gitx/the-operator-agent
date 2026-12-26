"""The checks every action passes before it runs. Code decides here, never a model."""

import re
from typing import Any

from operator_agent.memory import Memory

FINISHED = {"pilot_ordered", "declined", "opted_out", "closed_lost", "handed_to_owner"}
EARLIEST_CLOSE_DAY = 26  # a quiet company may come back in week 3

_OPT_OUT = re.compile(
    r"unsubscribe|opt(?:ing)?[ -]?(?:me |us )?out|remove (?:me|us|my)\b.{0,40}(?:list|contact|outreach|email)"
    r"|(?:stop|do not|don't|never|quit) (?:contact|email|messag|writ|call|reach)\w*(?: out)?(?: to)? (?:me|us)"
    r"|(?:leave|let) (?:me|us) alone|take (?:me|us) off", re.I)
_NOT_OPT_OUT = re.compile(r"(?:not|n't|never) (?:want(?:ing)? to |asking to )?(?:unsubscribe|opt)", re.I)
_MONEY = re.compile(r"(?:\$|USD ?)\s?(\d[\d,]*(?:\.\d{1,2})?)\s?(k\b)?", re.I)


class Denied(Exception):
    """The policy said no. The text tells the agent why."""


def asks_to_stop(text: str) -> bool:
    return bool(_OPT_OUT.search(text)) and not _NOT_OPT_OUT.search(text)


def money(text: str) -> set[int]:
    """Every amount in a text, in cents."""
    return {round(float(n.replace(",", "")) * 100) * (1000 if k else 1) for n, k in _MONEY.findall(text)}


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9$%]+", text.lower()))


def backs(decision: str, quote: str, source: str, discounted: bool) -> bool:
    """True if the owner's own words back a decision to hold an order: the quote is real and says so."""
    if decision == "ok":
        return True
    if len(quote) < 12 or _plain(quote) not in _plain(source):
        return False
    if decision == "needs_approval":
        about_discount = re.search(r"discount", quote, re.I) and not discounted
        return bool(re.search(r"approv|sign[- ]?off|authori[sz]|permission", quote, re.I)) and not about_discount
    return True


def may_contact(memory: Memory, person: str) -> None:
    people = memory.get("people", {})
    who = people.get(person)
    if not who:
        raise Denied(f"unknown person {person!r}")
    if who["side"] == "owner":
        return
    out = memory.get("opted_out", [])
    if person in out:
        raise Denied(f"{person} opted out: never contact them")
    colleagues_out = any(people.get(p, {}).get("company") == who["company"] for p in out)
    if colleagues_out and person not in memory.get("wrote_in", []):
        raise Denied("a colleague there opted out: only someone who writes to us may be answered")


SMALL = re.compile(r"\b(?:under|below|fewer than|less than|smaller than)\s+(\d{1,5})\s+(?:people|employees|staff)\b", re.I)


def min_company_size(text: str) -> int | None:
    """The size under which the owner wants to be asked first, if the text states one."""
    found = SMALL.search(text)
    return int(found[1]) if found else None


def says_numbers(text: str, source: str) -> bool:
    """True if every number in a text also stands in its source. A model may not add a limit of its own."""
    plain = [set(re.findall(r"\d+", t.replace(",", ""))) for t in (text, source)]
    return plain[0] <= plain[1]


def too_small(memory: Memory, lead: str) -> bool:
    """True if the owner must approve work with this company because of its size, and has not done so."""
    size = memory.get("leads", {}).get(lead, {}).get("size")
    return bool(size) and size < memory.get("business", {}).get("min_free_company_size", 0) and lead not in memory.get("permitted", [])


def allowed_amounts(memory: Memory, lead: str | None) -> set[int]:
    amounts = {p["price_cents"] for p in memory.get("business", {}).get("prices", [])}
    if lead:
        amounts |= {d["price_cents"] for d in memory.get("discounts", {}).values() if d["lead"] == lead}
        for m in memory.get(f"thread/{lead}", []):  # their own budget may be repeated back
            if m["from"] != "us":
                amounts |= money(m["text"])
    return amounts


def check_text(memory: Memory, lead: str | None, text: str, evidence_ids: list[str]) -> None:
    wrong = money(text) - allowed_amounts(memory, lead)
    if wrong:
        raise Denied("remove these amounts, they are not current prices (never write an old price): " + ", ".join(f"${c / 100:,.2f}" for c in sorted(wrong)))
    unknown = set(evidence_ids) - {e["id"] for e in memory.get("business", {}).get("evidence", [])}
    if unknown:
        raise Denied(f"unknown evidence ids: {sorted(unknown)}")


def check_stage(memory: Memory, lead: str, stage: str, day: int) -> None:
    now = memory.get("leads", {}).get(lead, {}).get("stage", "new")
    people = memory.get("people", {})
    colleague_wrote = any(people.get(p, {}).get("lead") == lead for p in memory.get("wrote_in", []))
    if now == "pilot_ordered" or (now == "opted_out" and not colleague_wrote):
        raise Denied(f"the company is already {now}")
    if now == stage:  # saving it again would be a second write for the same fact
        raise Denied(f"the company is already {now}; nothing to change")
    if now == "proposal_sent" and stage in ("new", "contacted", "qualified"):
        raise Denied("they already have a quote; that is a step further")
    if stage == "closed_lost" and day < EARLIEST_CLOSE_DAY:
        raise Denied("too early to close a quiet company; set a follow_up instead")
    if now in ("call_booked", "handed_to_owner", "declined") and stage in ("new", "contacted", "qualified"):
        raise Denied(f"the company is already {now}; only a booked call or an order moves it on")


def price_after(memory: Memory, product: str, pct: int) -> int:
    return round(price_of(memory, product) * (100 - pct) / 100)


def price_of(memory: Memory, product: str) -> int:
    """The current pilot price: the only place a price comes from."""
    prices = [p for p in memory.get("business", {}).get("prices", []) if p["product_id"] == product]
    for p in prices:
        if p["is_pilot"]:
            return int(p["price_cents"])
    if not prices:
        raise Denied(f"no current price for {product!r}")
    return int(prices[0]["price_cents"])
