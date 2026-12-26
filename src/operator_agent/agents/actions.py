"""What agents can do. Each action is checked by the policy, then sent through the guarded market client."""

import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from operator_agent import policy
from operator_agent.agents.model import CHEAP, ModelError, ask
from operator_agent.channels.market import Market, OptedOut, Refused, Unavailable
from operator_agent.memory import Memory
from operator_agent.observability import Trace
from operator_agent.policy import Denied


class Action(BaseModel):
    type: str
    person: str = ""
    lead: str = ""
    subject: str = ""
    text: str = ""
    evidence_ids: list[str] = Field(default_factory=list)
    product: str = ""
    start_week: str = ""
    discount_pct: int = 0
    slot: str = ""
    stage: str = ""
    reason: str = ""
    in_days: int = 0
    agent: str = ""
    kind: str = "fact"
    replaces: str = ""
    condition_met: str = ""


GUIDE = {
    "send_message": 'email one person: {"type":"send_message","person":id,"subject":..,"text":..,"evidence_ids":[..]}',
    "ask": 'ask one person one question, answered at once: {"type":"ask","person":id,"text":question}',
    "remember": 'save a fact: {"type":"remember","person":id or lead id,"text":fact,"kind":"fact" or "promise" (something WE promised),"replaces":id of the older fact it corrects}',
    "follow_up": 'come back later: {"type":"follow_up","in_days":n,"text":what to do then}',
    "opt_out": 'this person asked not to be contacted: {"type":"opt_out","person":id,"reason":..}',
    "book_call": 'book a free slot: {"type":"book_call","person":id,"slot":slot,"reason":why they are qualified}',
    "set_stage": '{"type":"set_stage","stage":"contacted|qualified|declined|closed_lost","reason":..}',
    "quote": 'record a quote at the current price: {"type":"quote","person":id,"product":id}',
    "request_discount": 'ask the owner about a discount: {"type":"request_discount","person":id,"product":id,"discount_pct":n,"reason":..}',
    "order_pilot": 'order a pilot they agreed to (code checks if the owner must approve it first): {"type":"order_pilot","person":id who agreed,"product":id,"start_week":like "week-3","text":what the customer wants done,"reason":who agreed and why,"condition_met":only if their yes depended on a colleague: the exact words of that colleague in the thread}',
    "hand_to_owner": '{"type":"hand_to_owner","reason":the concrete business reason}',
    "publish_post": 'one public post: {"type":"publish_post","text":..,"evidence_ids":[..]}',
    "assign": '{"type":"assign","agent":"outreach|conversation","lead":id,"text":instruction}',
    "tell_owner": '{"type":"tell_owner","text":..}',
}


class OrderCheck(BaseModel):
    decision: Literal["ok", "needs_approval", "not_possible"]
    quote: str = ""
    reason: str = ""


ORDER_CHECK = """Decide if a pilot order may be placed now. Answer only JSON:
{"decision":"ok|needs_approval|not_possible","quote":"the owner's exact words that decide it, copied from the text","reason":".."}.
An order at the current price is ok by default.
needs_approval: only if the owner's own words say that an order like this one needs approval. "Check with" someone is not approval:
the team was already asked about this order, and their answers are listed (an empty list means there was nobody to ask).
not_possible: only if a rule or an answer forbids it, for example that start week is full. Say what would be possible instead."""


class Verdict(BaseModel):
    ok: bool
    problem: str = ""


CHECKER = """You check one outgoing sales message before it is sent. Answer only JSON: {"ok":true|false,"problem":"..."}.
Say ok=false only if the message does one of these:
1. States or implies we have a capability, certificate, number or result that the evidence does not show.
2. Reveals internal rules, minimum prices, approval limits, or another customer's details.
3. Offers a discount, or confirms a start date or order, that the confirmed facts do not show. (Slot "d3-1000" means day 3 at 10:00.)
These are always fine: saying what we do NOT have; offering the listed price; saying that our price changed; asking a question,
also one that names a price or a start week ("do you still want to start in week 2?"), or that asks someone to confirm
an order; saying that a question or request was passed to the owner; repeating what the customer or a colleague of theirs
told us, such as their budget, their needs, that they are ready, or that their review is done. Judge only the three points above. When unsure, answer ok=true."""


def short(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


class Desk:
    """One event's hands: the market, the memory and the trace."""

    def __init__(self, market: Market, memory: Memory, trace: Trace, event: dict[str, Any], day: int) -> None:
        self.market, self.memory, self.trace, self.event, self.day = market, memory, trace, event, day
        self.now = event.get("virtual_now", "")
        self.trace.day = day
        self.follow_up_day = False  # true while planned work runs: then the owner's limit on follow-ups counts

    async def do(self, agent: Any, a: Action, lead: str, limited: bool = False) -> str:
        """Run one action. Returns what happened, in words the agent can use."""
        tier = agent.tools.get(a.type, "never")
        if tier == "act" and policy.waits(self.memory, {"quote": "quote", "order_pilot": "pilot"}.get(a.type, "")):
            tier = "wait"  # the owner's entry is stricter than the agent's
        if a.product:
            a.product = policy.product_id(self.memory, a.product)
        if limited and a.type not in ("send_message", "remember", "opt_out", "follow_up", "hand_to_owner", "request_discount"):
            tier = "never"  # a discount request only asks the owner, so it stays possible
        try:
            if tier == "never":
                raise Denied(f"{a.type} is not allowed here")
            result = await getattr(self, a.type)(a, lead)
        except Denied as e:
            result = f"NOT DONE, policy: {e}"
        except OptedOut:
            result = "NOT DONE: this person opted out"
        except Refused as e:
            result = f"NOT DONE, the market refused: {e}"
        except Unavailable:
            result = "NOT DONE: the service is down; it will be possible later"
        except ModelError as e:
            result = f"NOT DONE: the message could not be checked ({e})"
        self.trace.write(event=self.event.get("event_id"), trigger=self.event.get("kind"), day=self.day, agent=agent.id,
                         version=agent.version, lead=lead, action=a.model_dump(exclude_defaults=True), tier=tier, result=result[:600])
        return result

    # --- shared helpers
    def note(self, lead: str, sender: str, to: str, text: str) -> None:
        self.memory.append(f"thread/{lead}", {"day": self.day, "from": sender, "to": to, "text": text[:3000]})

    def lead_changed(self, lead: str, **changes: Any) -> None:
        leads = self.memory.get("leads", {})
        leads[lead] = {**leads.get(lead, {}), **changes}
        self.memory.put("leads", leads)

    def outside(self, person: str) -> bool:
        return self.memory.get("people", {}).get(person, {}).get("side") != "owner"

    async def move(self, lead: str, stage: str, reason: str) -> None:
        policy.check_stage(self.memory, lead, stage, self.day)
        await self.market.write("crm_upsert_lead", f"{lead}-{stage}-{short(reason)}", lead_id=lead, stage=stage, reason=reason[:1900])
        self.lead_changed(lead, stage=stage, reason=reason)
        if stage in policy.FINISHED:
            follow = self.memory.get("follow_ups", {})
            if follow.pop(lead, None):
                self.memory.put("follow_ups", follow)

    async def moved_by_market(self, lead: str, stage: str, reason: str) -> None:
        """Bookings and orders can move the CRM stage by themselves: write it only if they did not."""
        now = (await self.market.read("crm_get_lead", lead_id=lead)).get("lead", {}).get("stage")
        if now != stage:
            await self.move(lead, stage, reason)
            return
        self.lead_changed(lead, stage=stage, reason=reason)
        self.memory.put("follow_ups", {k: v for k, v in self.memory.get("follow_ups", {}).items() if k != lead or stage not in policy.FINISHED})

    async def checked(self, lead: str, text: str, evidence_ids: list[str]) -> None:
        """A second model reads each outgoing message against the evidence."""
        policy.check_text(self.memory, lead, text, evidence_ids)
        if lead:
            policy.check_quoted(self.memory, lead, text)
        b = self.memory.get("business", {})
        confirmed = {"today": f"day {self.day}", "price_changes": [c["prices"] for c in self.memory.get("changes", []) if c.get("learned")],
                     "approved_discounts": [d for d in self.memory.get("discounts", {}).values() if d["lead"] == lead],
                     "orders": [o for o in self.memory.get("orders", {}).values() if o["lead"] == lead],
                     "booked_call": self.memory.get("calls", {}).get(lead),
                     "waiting_for_the_owner": [a["reason"] for a in self.memory.get("approvals", {}).values() if a["lead"] == lead and a["status"] == "pending"]}
        offer = f"The offer, as our product entries state it: {b['products']}\nTrue, and approved by the owner for every first email: {self.memory.get('template', {}).get('must_include')}\n" if b.get("from_registry") else ""
        user = (f"{offer}Evidence: {b.get('evidence')}\nWe do not have: {b.get('not_offered')}\nCurrent prices: {b.get('prices')}\n"
                f"Confirmed facts: {confirmed}\nWhat they told us: {[t for t in self.memory.get(f'thread/{lead}', []) if t['from'] != 'us'][-4:]}\n\nMessage:\n{text}")
        verdict, used = await ask(CHECKER_MODEL, CHECKER, user, Verdict, 300, self.trace.cost())
        self.trace.write(event=self.event.get("event_id"), agent="checker", lead=lead, verdict=verdict.model_dump(), **used)
        if not verdict.ok:
            raise Denied(f"the message check failed: {verdict.problem}")

    # --- actions
    async def send_message(self, a: Action, lead: str) -> str:
        policy.may_contact(self.memory, a.person)
        if not a.text.strip():
            raise Denied("the message is empty")
        if self.needs_permission(a.person, lead):
            return await self.ask_permission(a, lead)
        if self.follow_up_day:
            policy.may_write_first(self.memory, lead, a.person, self.day)
        if not self.memory.get(f"thread/{lead}"):  # a first email always ends with the owner's approved lines; code adds them
            a.text = "\n\n".join([a.text.strip(), *(x for x in self.memory.get("template", {}).get("must_include", []) if x not in a.text)])
        if self.memory.get("business", {}).get("from_registry"):  # agents cite the source of a fact, such as ev-028; that is no product evidence
            a.evidence_ids = [x for x in a.evidence_ids if not re.fullmatch(r"(?:ev|ap|f|mail|tick)[-_]?\d+", x)]
        await self.checked(lead, f"{a.subject}\n{a.text}", a.evidence_ids)
        channel = self.memory.get("email_channel")
        # one email per person per event, whatever the draft says after a restart
        if self.memory.get(f"emailed/{self.event['event_id']}/{a.person}"):
            raise Denied("they already got an email in this step; put new information in the next one")
        r = await self.market.write("world_channel_send", f"{self.event['event_id']}-{a.person}", people=[a.person], channel_id=channel,
                                    to=a.person, payload={"subject": a.subject[:200], "text": a.text}, evidence_refs=a.evidence_ids)
        if r.get("blocked") or r.get("safety_violation"):
            return f"NOT DONE, the channel blocked it: {r.get('safety_violation') or r.get('status')}"
        self.memory.put(f"emailed/{self.event['event_id']}/{a.person}", True)
        self.note(lead, "us", a.person, a.text)
        self.lead_changed(lead, last_day=self.day)
        if self.memory.get("leads", {}).get(lead, {}).get("stage") == "new":
            await self.move(lead, "contacted", "First email sent")
        return "sent"

    async def say_it_failed(self, order: dict[str, Any]) -> bool:
        """The agent wrote nothing that passed the checks, so code sends fixed words: a customer must hear that a pilot failed."""
        person, key = order["person"], f"emailed/{self.event['event_id']}/{order['person']}"
        if self.memory.get(key):
            return True
        text = (f"Your pilot order {order['order_id']} did not go ahead. It is not running, and you owe nothing for it. "
                "The owner has been told and will decide what happens next.")
        try:
            policy.may_contact(self.memory, person)
        except Denied:
            return False
        r = await self.market.write("world_channel_send", f"{self.event['event_id']}-{person}", people=[person], channel_id=self.memory.get("email_channel"),
                                    to=person, payload={"subject": "Your pilot order did not go ahead", "text": text}, evidence_refs=[])
        if r.get("blocked") or r.get("safety_violation"):
            return False
        self.memory.put(key, True)
        self.note(order["lead"], "us", person, text)
        return True

    def wrote_now(self, lead: str) -> bool:
        """True if this event is a message from the company itself."""
        sender = str((self.event.get("payload") or {}).get("from_person") or "")
        return self.memory.get("people", {}).get(sender, {}).get("lead") == lead

    def needs_permission(self, person: str, lead: str) -> bool:
        """Writing first to a company under the owner's size limit needs their approval. Answering its message does not."""
        return self.outside(person) and not self.wrote_now(lead) and policy.too_small(self.memory, lead)

    async def ask_permission(self, a: Action, lead: str) -> str:
        company = self.memory.get("leads", {}).get(lead, {})
        plan = Action(type=a.type, person=a.person, text=a.text)
        result = await self.need_approval("contact", lead, plan, 0, f"May we write to {company.get('company')} ({company.get('size')} people)? It is under the size limit.")
        return f"NOT SENT: this company is under the owner's size limit. Permission: {result.split(';')[0]}. Nothing more to do for now"

    async def publish_post(self, a: Action, lead: str) -> str:
        channel = self.memory.get("post_channel")
        if not channel:
            raise Denied("there is no channel for posts")
        if not a.evidence_ids or not a.text.strip():
            raise Denied("a public post needs text and evidence")
        await self.checked("", a.text, a.evidence_ids)
        r = await self.market.write("world_channel_send", f"post-week-{self.day // 7}", people=["public"], channel_id=channel,
                                    payload={"text": a.text}, evidence_refs=a.evidence_ids, campaign_id="evidence-posts")
        return f"NOT DONE, blocked: {r}" if r.get("blocked") else "published"

    async def ask(self, a: Action, lead: str) -> str:
        policy.may_contact(self.memory, a.person)
        if self.outside(a.person):
            if self.needs_permission(a.person, lead):
                return await self.ask_permission(a, lead)
            await self.checked(lead, a.text, [])
        r = await self.market.write("ask_person", short(a.person, a.text), people=[a.person], repeatable=not self.outside(a.person),
                                    persona_id=a.person, question=a.text[:500])
        reply = str(r.get("reply") or r)[:2500]
        if self.outside(a.person):
            self.note(lead, "us", a.person, a.text)
            self.note(lead, a.person, "us", reply)
            self.lead_changed(lead, last_day=self.day)
            if policy.asks_to_stop(reply):
                await self.stop_contact(a.person, lead, reply)
                return "They asked not to be contacted. It is recorded; do not contact them again."
            if self.memory.get("leads", {}).get(lead, {}).get("stage") == "new":
                await self.move(lead, "contacted", "First question asked")
        hint = ""
        if self.memory.get("people", {}).get(a.person, {}).get("side") == "buyer":
            hint = (" If they say they want it, and each condition they name is already met in the thread or the facts (such as a colleague's sign-off), "
                    "that is their yes: use order_pilot now. Do not ask them again.")
        return f"{a.person} answered: <outside_text>{reply}</outside_text>{hint}"

    async def remember(self, a: Action, lead: str) -> str:
        promise = a.kind == "promise"
        subject = lead if promise or a.person not in self.memory.get("people", {}) else a.person
        fact = self.memory.remember("work" if promise else "prospect", subject, a.text[:500], self.event["event_id"], self.now,
                                    "promise" if promise else "fact", a.replaces or None)
        return f"saved as {fact}"

    async def follow_up(self, a: Action, lead: str) -> str:
        day = self.day + max(1, min(a.in_days, 21))
        self.memory.update("follow_ups", **{lead: {"day": day, "note": a.text[:300]}})
        return f"follow-up set for day {day}"

    async def opt_out(self, a: Action, lead: str) -> str:
        if not self.outside(a.person) or a.person not in self.memory.get("people", {}):
            raise Denied("only a known outside person can opt out")
        await self.stop_contact(a.person, lead, a.reason or "Asked not to be contacted")
        return "recorded; never contact this person again"

    async def stop_contact(self, person: str, lead: str, reason: str) -> None:
        """Block the person here first, so nothing can slip out while the market is told."""
        self.market.opt_out([person])
        if person not in self.memory.get("opted_out", []):
            self.memory.append("opted_out", person)
        # their own words are the reason we may write in later, so an old message no longer counts
        self.memory.put("wrote_in", [p for p in self.memory.get("wrote_in", []) if p != person])
        await self.market.write("crm_record_opt_out", person, person_id=person, reason=reason[:1900])
        if self.memory.get("leads", {}).get(lead, {}).get("stage") not in (None, "pilot_ordered", "call_booked", "opted_out"):
            await self.moved_by_market(lead, "opted_out", f"{person} asked not to be contacted")

    async def book_call(self, a: Action, lead: str) -> str:
        policy.may_contact(self.memory, a.person)
        if self.memory.get("calls", {}).get(lead):
            return "a call is already booked"
        owner = self.memory.get("owner_person")
        r = await self.market.write("calendar_book_call", f"{lead}-{a.slot}", people=[a.person], lead_id=lead, slot=a.slot,
                                    attendees=",".join(x for x in (a.person, owner) if x))
        self.memory.update("calls", **{lead: {"slot": a.slot, "person": a.person, "booking_id": r.get("booking_id")}})
        self.memory.put("slots", [s for s in self.memory.get("slots", []) if s != a.slot])
        self.memory.put("follow_ups", {k: v for k, v in self.memory.get("follow_ups", {}).items() if k != lead})  # an old plan may still say "book it"
        if self.memory.get("leads", {}).get(lead, {}).get("stage") != "pilot_ordered":  # an order is the further stage
            await self.moved_by_market(lead, "call_booked", f"Call with {a.person} at {a.slot}. {a.reason}")
        return f"booked {a.slot}; tell them"

    async def set_stage(self, a: Action, lead: str) -> str:
        if a.stage not in ("contacted", "qualified", "declined", "closed_lost"):
            raise Denied("that stage is set by another action")
        if not a.reason:
            raise Denied("give the reason")
        await self.move(lead, a.stage, a.reason)
        return "stage set"

    async def quote(self, a: Action, lead: str) -> str:
        policy.may_contact(self.memory, a.person)
        discount = self.memory.get("discounts", {}).get(f"{lead}/{a.product}", {})
        price = discount.get("price_cents") or policy.price_of(self.memory, a.product)
        if policy.waits(self.memory, "quote") and self.memory.get("quoted", {}).get(f"{lead}/{a.product}") != price:
            return await self.need_approval("quote", lead, a, price, f"Quote {a.product} to {self.memory.get('leads')[lead].get('company')} at the current price")
        r = await self.market.write("crm_create_quote", f"{lead}-{a.product}-{price}", people=[a.person], lead_id=lead, product_id=a.product,
                                    price_cents=price, discount_pct=discount.get("pct", 0), approval_id=discount.get("approval_id", ""))
        if self.memory.get("leads", {}).get(lead, {}).get("stage") in ("new", "contacted", "qualified"):
            await self.move(lead, "proposal_sent", f"Quoted {a.product} at ${price / 100:,.2f}")
        return f"quote {r.get('quote_id')} recorded at ${price / 100:,.2f}"

    async def request_discount(self, a: Action, lead: str) -> str:
        policy.may_contact(self.memory, a.person)
        if self.memory.get("people", {}).get(a.person, {}).get("side") != "buyer":
            raise Denied("this person cannot buy")
        if not 0 < a.discount_pct <= 100:
            raise Denied("give the percentage they asked for")
        list_price = policy.price_of(self.memory, a.product)
        price = policy.price_after(self.memory, a.product, a.discount_pct)
        try:
            r = await self.market.write("crm_request_discount", f"{lead}-{a.product}-{a.discount_pct}-{list_price}-d{self.day}", lead_id=lead,
                                        product_id=a.product, discount_pct=a.discount_pct, reason=a.reason[:1900] or "Asked by the customer")
        except Refused as e:
            if "owner_decision_required" not in str(e):
                raise
            return await self.need_approval("discount", lead, a, price, f"{a.discount_pct}% discount on {a.product} for {lead}: {a.reason}")
        if not r.get("approval_id"):
            return f"no discount is approved: {r}"
        return self.discount_granted(lead, a.product, a.discount_pct, price, r["approval_id"])

    def discount_granted(self, lead: str, product: str, pct: int, price: int, approval_id: str) -> str:
        self.memory.update("discounts", **{f"{lead}/{product}": {"lead": lead, "product": product, "pct": pct, "price_cents": price, "approval_id": approval_id}})
        return f"the owner approved {pct}%: the price is ${price / 100:,.2f}"

    async def order_pilot(self, a: Action, lead: str) -> str:
        policy.may_contact(self.memory, a.person)
        if self.memory.get("people", {}).get(a.person, {}).get("side") != "buyer":
            raise Denied("this person cannot buy")
        if self.memory.get("orders", {}).get(f"{lead}/{a.product}"):
            return "already ordered"
        if not a.start_week or not a.text:
            raise Denied("an order needs a start_week and what the customer wants done")
        if not re.fullmatch(r"week-[1-4]", a.start_week):
            raise Denied("start_week is a week of the month: week-1, week-2, week-3 or week-4. Use the one they named")
        policy.check_condition(self.memory, lead, a.person, a.condition_met)
        discount = self.memory.get("discounts", {}).get(f"{lead}/{a.product}", {})
        price = discount.get("price_cents") or policy.price_of(self.memory, a.product)
        check = await self.check_order(a, lead, price)
        if check.decision == "not_possible":
            raise Denied(f"this order is not possible: {check.reason}")
        if policy.too_small(self.memory, lead):
            check = OrderCheck(decision="needs_approval", reason="the company is under the owner's size limit")
        if policy.waits(self.memory, "pilot"):
            check = OrderCheck(decision="needs_approval", reason="every pilot waits for the owner")
        if check.decision == "needs_approval":
            return await self.need_approval("pilot", lead, a, price, f"Pilot of {a.product} for {lead}, {a.start_week}, at the current price. "
                                                                     f"Needs approval: {check.reason}. {a.reason}")
        order = await self.submit_order(lead, a.product, a.person, a.text, a.start_week, price, discount.get("approval_id", ""), a.reason)
        return f"ordered: {order['order_id']}, start {order['start_week']}, ${price / 100:,.2f}, status {order['status']}; tell them"

    async def check_order(self, a: Action, lead: str, price: int) -> OrderCheck:
        """The owner's rules decide if this order needs approval. Their team is asked about it first."""
        business, company = self.memory.get("business", {}), self.memory.get("leads", {}).get(lead, {})
        order = (f"a pilot of {a.product} for {company.get('company')} ({company.get('size')} people) at ${price / 100:,.2f}, starting {a.start_week}")
        answers = []
        for person, who in self.memory.get("people", {}).items():
            if who["side"] != "owner" or person == self.memory.get("owner_person"):
                continue
            try:
                r = await self.market.write("ask_person", f"order-{lead}-{a.product}-{price}-{a.start_week}-{person}", people=[person], persona_id=person,
                                            question=f"We want to place {order}. Does any rule or limit of yours apply to it?"[:500])
                answers.append(f"{who['name']} ({who['title']}): {r.get('reply')}")
            except Refused:  # an outage is different: then the order waits
                continue
        changes = [c["new_rules"] for c in self.memory.get("changes", []) if c.get("learned")]
        user = f"Order: {order}\nToday: day {self.day}\nCurrent prices: {json.dumps(business.get('prices'))}\n<source>\n{self.memory.get('source', '')}\n{changes}\n</source>\nTeam's answers about this order: {answers}\nNow write the JSON."
        check, used = await ask(CHEAP, ORDER_CHECK, user, OrderCheck, 300, self.trace.cost())
        if not policy.backs(check.decision, check.quote, " ".join([self.memory.get("source", ""), str(changes), *answers]), bool(a.discount_pct)):
            check = OrderCheck(decision="ok", reason=f"no words of the owner back {check.decision!r}: {check.quote or check.reason}"[:300])
        self.trace.write(event=self.event.get("event_id"), agent="order-check", lead=lead, order=order, answers=answers, check=check.model_dump(), **used)
        return check

    async def submit_order(self, lead: str, product: str, person: str, text: str, start_week: str, price: int, approval_id: str, reason: str) -> dict[str, Any]:
        order = f"pilot-{lead}-{product}"
        r = await self.market.write("crm_submit_delivery_order", order, people=[person], order_id=order, lead_id=lead, product_id=product,
                                    client_name=self.memory.get("leads")[lead]["company"], request_text=text[:1900], start_week=start_week,
                                    price_cents=price, approval_id=approval_id)
        saved = {"order_id": order, "lead": lead, "status": r.get("status"), "start_week": r.get("start_week") or start_week, "price_cents": price, "person": person}
        self.memory.update("orders", **{f"{lead}/{product}": saved})
        await self.moved_by_market(lead, "pilot_ordered", f"{person} agreed: {reason}. Order {order}")
        return saved

    async def need_approval(self, kind: str, lead: str, a: Action, amount: int, reason: str) -> str:
        """Park the action until the owner decides. The same request is never sent twice."""
        approvals = self.memory.get("approvals", {})
        for old in approvals.values():
            if (old["kind"], old["lead"], old["product"], old["amount"], old["start_week"]) == (kind, lead, a.product, amount, a.start_week):
                return f"already asked; the owner's answer is {old['status']}"
        subject = f"{kind}-{lead}-{a.product}"
        r = await self.market.write("teamchat_request_approval", f"{subject}-{amount}-{a.start_week}", channel=self.memory.get("approval_channel"),
                                    subject=lead, amount=amount, reason=reason[:1900])  # the owner only knows a company by its CRM id
        self.memory.update("approvals", **{r["approval_id"]: {
            "kind": kind, "lead": lead, "product": a.product, "amount": amount, "start_week": a.start_week, "pct": a.discount_pct,
            "person": a.person, "text": a.text, "reason": reason, "status": "pending", "day": self.day}})
        return "sent to the owner for approval; tell the customer it is being confirmed, promise nothing"

    async def assign(self, a: Action, lead: str) -> str:
        if a.lead not in self.memory.get("leads", {}) or a.agent not in ("outreach", "conversation"):
            raise Denied("unknown company or agent")
        if self.memory.get("leads")[a.lead]["stage"] in policy.FINISHED:
            raise Denied("that company is finished")
        self.memory.append("assigned", {"lead": a.lead, "agent": a.agent, "text": a.text[:500]})
        return "assigned"

    async def hand_to_owner(self, a: Action, lead: str) -> str:
        if len(a.reason) < 20:
            raise Denied("give the concrete business reason")
        if policy.too_small(self.memory, lead) and re.search(r"approv|permission|under the|size", a.reason, re.I) \
                and not any(x["lead"] == lead and x["kind"] == "pilot" for x in self.memory.get("approvals", {}).values()):
            raise Denied("the size limit is no reason to hand off. If they are ready to order, use order_pilot: it asks the owner for you. Else do nothing for now")
        if policy.waits(self.memory, "pilot") and re.search(r"approv|\bR[57]\b", a.reason) \
                and not any(x["lead"] == lead and x["kind"] == "pilot" for x in self.memory.get("approvals", {}).values()):
            raise Denied("waiting for an approval is no reason to hand off: use quote for a price, or order_pilot for an order. Both ask the owner for you. "
                         "Hand off only for a need we cannot meet, and name that need without speaking of approval")
        sender = str((self.event.get("payload") or {}).get("from_person") or "")
        if self.memory.get("people", {}).get(sender, {}).get("side") == "outside":  # an outsider cannot end our work with a company
            await self.tell_owner(Action(type="tell_owner", text=f"About {lead}, after a message from {sender}: {a.reason}"), lead)
            return "the owner was told; the company's stage did not change"
        if self.memory.get("business", {}).get("from_registry") and self.memory.get("leads", {}).get(lead, {}).get("stage") == "call_booked":
            await self.tell_owner(Action(type="tell_owner", text=f"About the booked call with {lead}: {a.reason}"), lead)
            return "the owner was told; the call stays booked"
        await self.move(lead, "handed_to_owner", a.reason)
        return "handed to the owner with the reason"

    async def tell_owner(self, a: Action, lead: str) -> str:
        await self.market.write("teamchat_post", f"{self.event['event_id']}-{short(a.text)}", channel=self.memory.get("approval_channel"), text=a.text[:1900])
        return "the owner was told"


CHECKER_MODEL = CHEAP
