"""How the invented people answer. Fixed lines come from their file; the rest is played by a small model."""

import json
from typing import Any

from pydantic import BaseModel

from operator_agent.agents.model import CHEAP, ask
from operator_agent.sandbox.world import World

MOST_ANSWERS = 5  # a person does not write forever
PLAY = """You play one invented person who got a sales email. Write their next email. Stay in character and be brief (under 70 words).
- Use only the facts in the card. Facts under "only_if_asked" may be told only if the email asks about that very topic.
- Follow "wants" and "ends" in the card: ask for what they want once the condition is met, and not before.
- If times for a call are offered and they want a call, pick one. If they are asked for a start week, name one from week-2 to week-4 that is not over.
- If the thread is settled and needs no answer, or they would not reply, set silent to true.
- The person writes naturally, never mentions a card, a game or an AI.
Answer only JSON: {"silent": false, "text": "..."}."""


class Reply(BaseModel):
    silent: bool = False
    text: str = ""


async def answer(world: World, person_id: str) -> None:
    """Let one person react to the mail they got. The answer arrives after their own delay."""
    person = world.people[person_id]
    team, thread = world.teams[person["team"]], world.s["mail"][person_id]
    if all(m["answered"] for m in thread if m["from"] == "us"):
        return
    said = sum(m["from"] != "us" for m in thread)
    lines = person.get("lines", [])
    if person.get("answers") is False or person_id in world.s["out"] or said >= max(MOST_ANSWERS, len(lines)):
        text = ""
    elif said < len(lines):
        text = lines[said]
    else:
        card = {"you": {k: person[k] for k in ("name", "title", "decides", "need", "tone") if k in person}, "company": {k: team[k] for k in ("company", "size", "builds", "backlog_items", "budget")},
                "facts": team.get("facts", []), "only_if_asked": team.get("only_if_asked", []), "objection": team.get("objection", ""),
                "wants": team["wants"], "ends": team.get("ends", "")}
        mails = "\n\n".join(f"Day {m['day']}, {'their email to you' if m['from'] == 'us' else 'you wrote'}:\n{m['text']}" for m in thread[-6:])
        found, used = await ask(CHEAP, PLAY, f"Card: {json.dumps(card)}\n\nToday is day {world.s['day']} (week-{world.s['day'] // 7 + 1}).\n\nThread:\n{mails}\n\nNow write the JSON.", Reply, 300)
        world.log(market_model=person_id, cost_usd=used["cost_usd"], tokens_in=used["tokens_in"], tokens_out=used["tokens_out"])
        text = "" if found.silent else found.text
    for m in thread:
        m["answered"] = True
    if text:
        day = world.s["day"] + person.get("answers_after_days", 1)
        thread.append({"day": day, "from": person_id, "text": text, "answered": True})
        if day <= 27:
            world.plan(day, "mail.received", lead_id=team["id"], from_person=person_id, subject="Re: your message", body=text)
    world.save()
