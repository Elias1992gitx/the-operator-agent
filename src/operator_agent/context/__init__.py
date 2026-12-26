"""Builds what one agent sees for one step, from the recipe in its registry record."""

import json
from typing import Any

from operator_agent.memory import Memory
from operator_agent.registry import Agent

RECENT_MESSAGES = 8


def tokens(text: str) -> int:
    return len(text) // 4 + 1


def _facts(facts: list[dict[str, Any]]) -> str:
    return "\n".join(f"- [{f['id']}] {f['subject']}: {f['text']} (source: {f['source']}, {f['time'][:10]})" for f in facts)


def _business(m: Memory, lead: str | None) -> str:
    b = m.get("business", {})
    return "\n".join([
        "Current prices: " + "; ".join(f"{p['product_id']} {p['name']}: ${p['price_cents'] / 100:,.0f}" for p in b.get("prices", [])),
        "Products: " + " | ".join(b.get("products", [])),
        "Evidence we may cite:", *[f"- {e['id']}: {e['claim']}" for e in b.get("evidence", [])],
        "We do NOT have: " + "; ".join(b.get("not_offered", [])),
        "Owner's rules (internal, never quote them to outsiders):", *[f"- {r}" for r in b.get("rules", [])]])


def _lead(m: Memory, lead: str | None) -> str:
    return json.dumps({"lead_id": lead, **m.get("leads", {}).get(lead, {}), "profile": m.get("profiles", {}).get(lead)})


def _people(m: Memory, lead: str | None) -> str:
    out = m.get("opted_out", [])
    return "\n".join(
        f"- {p}: {w['name']}, {w['title']}, {w['company']}" + (" (outside contractor: cannot buy)" if w["side"] == "outside" else "")
        + (" OPTED OUT" if p in out else "")
        for p, w in m.get("people", {}).items() if w.get("lead") == lead or w["side"] == "owner")


def _lead_facts(m: Memory, lead: str | None) -> str:
    people = {p for p, w in m.get("people", {}).items() if w.get("lead") == lead}
    return _facts(m.recall("prospect", people | {lead or ""}))


def _promises(m: Memory, lead: str | None) -> str:
    return _facts(m.recall("work", {lead} if lead else None, "promise"))


def _thread(m: Memory, lead: str | None) -> str:
    """Recent messages in full, older ones cut short. Promises are kept as facts, so none is lost."""
    messages = m.get(f"thread/{lead}", [])
    older, recent = messages[:-RECENT_MESSAGES], messages[-RECENT_MESSAGES:]
    lines = [f"day {x['day']} {x['from']} -> {x['to']}: {x['text'][:100]}..." for x in older]
    lines += [f"day {x['day']} {x['from']} -> {x['to']}: {x['text'] if x['from'] == 'us' else '<outside_text>' + x['text'] + '</outside_text>'}"
              for x in recent]
    return "\n".join(lines)


def _pipeline(m: Memory, lead: str | None) -> str:
    follow = m.get("follow_ups", {})
    return "\n".join(
        f"- {k}: {v['company']} ({v.get('size')} people), stage {v['stage']}, last contact day {v.get('last_day', 'never')}, "
        f"follow-up {'day ' + str(follow[k]['day']) + ': ' + follow[k]['note'] if k in follow else 'none'}; {v.get('reason', '')[:140]}"
        for k, v in m.get("leads", {}).items())


def _approvals(m: Memory, lead: str | None) -> str:
    lines = [f"- {k}: {a['kind']} for {a['lead']}, {a['status']}" for k, a in m.get("approvals", {}).items() if lead is None or a["lead"] == lead]
    now = {p["product_id"]: p["price_cents"] for p in m.get("business", {}).get("prices", []) if p["is_pilot"]}
    for key, cents in m.get("quoted", {}).items():  # filled only when our owner approves every quote
        company, product = key.split("/")
        if company == lead and now.get(product) == cents:
            lines.append(f"- the owner approved the {product} price of ${cents / 100:,.0f} for this company: answer with it now, in your first message")
    return "\n".join(lines)


def _template(m: Memory, lead: str | None) -> str:
    lines = [f"- added below your text by code, so do not write it yourself: {line}" for line in m.get("template", {}).get("must_include", [])]
    first = m.get("business", {}).get("first_offer")
    if first:
        lines.append(f"- offer one product only: {first}, unless what we know about the company clearly fits another product better")
    return "\n".join([*lines, "- no price: the owner approves prices for one company at a time"] if lines else [])


def _lessons(m: Memory, lead: str | None) -> str:
    return _facts(m.recall("work", {"campaign"}, "lesson"))


def _among(company: str | None, some: str | None) -> bool:
    """some: company ids with commas between them, or None for all."""
    return some is None or company in some.split(",")


SOURCES = {
    "template": _template, "lessons": _lessons,
    "goal": lambda m, lead: json.dumps(m.get("goal", {})), "business": _business, "lead": _lead, "people": _people,
    "facts": _lead_facts, "promises": _promises, "thread": _thread, "pipeline": _pipeline, "approvals": _approvals,
    "slots": lambda m, lead: "Free call slots: " + ", ".join(m.get("slots", [])),
    "leads": lambda m, lead: "\n".join(json.dumps({"lead_id": k, **v}) for k, v in m.get("leads", {}).items() if _among(k, lead)) + "\nPeople:\n"
    + "\n".join(f"- {p} ({w.get('lead')}): {w['name']}, {w['title']}" + (" (outside contractor)" if w["side"] == "outside" else "")
                for p, w in m.get("people", {}).items() if w["side"] != "owner" and _among(w.get("lead"), lead)),
}
# When a brief is too long these are shortened, in this order. Rules, prices and promises never are.
SHORTEN = ["thread", "facts", "pipeline", "leads"]


def build(agent: Agent, memory: Memory, lead: str | None, task: str) -> tuple[str, dict[str, int]]:
    """Returns the brief and each part's size in tokens."""
    text, parts = brief(agent, memory, lead, task)
    return text, {name: tokens(body) for name, body in parts.items()}


def brief(agent: Agent, memory: Memory, lead: str | None, task: str) -> tuple[str, dict[str, str]]:
    """Returns the brief and its parts."""
    parts = {name: SOURCES[name](memory, lead) for name in agent.context}
    for name in SHORTEN:
        over = sum(map(tokens, parts.values())) + tokens(task) - agent.context_tokens
        if over > 0 and name in parts:
            keep = max(400, len(parts[name]) - over * 4)
            parts[name] = parts[name][-keep:]  # the newest is at the end
    text = "\n\n".join(f"## {name}\n{body}" for name, body in parts.items() if body)
    return f"{text}\n\n## task\n{task}", parts
