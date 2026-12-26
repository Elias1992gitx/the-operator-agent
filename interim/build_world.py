"""Build interim/world.yaml (and world.json, the same document for the MCP tools).

Run: uv run --with pyyaml python interim/build_world.py
"""

import json
import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
IVO, NOOR, PRIYA = "Ivo Lindt, agent platform engineer", "Noor Haddad, business owner", "Priya Raman, finance"
components, connectors = [], []


class Dumper(yaml.SafeDumper):
    """Quotes clock times: Sim Hours refuses an unquoted 03:00."""


def text(dumper, value):
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style='"' if re.fullmatch(r"\d+(:\d+)+", value) else None)


Dumper.add_representer(str, text)


def add(cid, title, kind, group, owner, purpose, config, col, row, stat=None, label=None,
        quirks=(), schedule=None, **props):
    card = {"purpose": purpose, "owner": owner}
    if quirks:
        card["quirks"] = list(quirks)
    if schedule:
        card["schedule"] = schedule
    body = {
        "team": group, "label": label or kind.replace("_", " ").upper(),
        "config": [list(c) for c in config], "card": card,
        "ports": [{"id": "in", "direction": "in"}, {"id": "out", "direction": "out"}], **props,
    }
    if stat:
        body["stat"] = stat
    components.append({"id": cid, "title": title, "fidelity": "simulated",
                       "use": {"type": "builtin", "ref": f"builtin/{kind}@1"},
                       "props": body, "layout": {"col": col, "row": row}})


def wire(src, dst, kind="query", protocol="http"):
    connectors.append({"id": f"c-{src}--{dst}", "from": {"component": src, "port": "out"},
                       "to": {"component": dst, "port": "in"}, "kind": kind, "protocol": protocol})


A, B, C, D = "operator-agent", "owner-and-products", "platform", "market"

# --- Group A: the operator agent -------------------------------------------------------------
add("lead-agent", "Lead agent", "service", A, IVO,
    "Plans toward the owner's goal, splits the work into tasks for the four specialists and reports progress to the owner.",
    [("Goal it serves", "5 qualified calls booked in 4 sales weeks"), ("Reads", "goal, pipeline summary, open work"),
     ("Writes", "agent-tasks, owner-reports"), ("Kept out of its context", "full prospect threads")],
    1, 1, "5 agents, 1 lead", "AGENT")
add("research-agent", "Research agent", "service", A, IVO,
    "Finds teams the products can really help and creates one record per person, with the source of each fact.",
    [("Reads", "product limits, existing prospect records"), ("Writes", "pipeline-records, prospect memory"),
     ("Policy tier", "act")], 2, 0, "300 people on file", "AGENT")
add("agent-tasks", "agent-tasks", "queue", A, IVO,
    "Work waiting for the outreach agent: a first message or a follow-up that is due.",
    [("Filled by", "lead agent and scheduler"), ("Message types", "first-message, follow-up")],
    2, 1, "about 1 task a minute", "QUEUE", first_id=100001, leads=300,
    producers=[{"id": "due-work", "per_min": 1, "attrs": {"source": "outreach-agent"}}],
    mix={"task": {"first-message": 3000, "follow-up": 7000}})
add("outreach-agent", "Outreach agent", "worker", A, IVO,
    "Drafts first messages and follow-ups from one prospect's brief and puts them in the send outbox.",
    [("Sees", "one prospect brief, the offer, the tone rules; no other prospect"), ("Release", "r12"),
     ("Policy tier", "approved templates: act; new templates: wait")], 3, 1, "release r12", "AGENT",
    source="agent-tasks", target="send-outbox", batch_per_min=20, calls=["model-provider"],
    templates=["Hi {lead}, I saw that {company} is {signal}. Would a fixed price per accepted change help?",
               "Hi {lead}, following up once on my note about {company}'s backlog."],
    display={"lead": ["Sara Venn", "Marcus Feld", "Pavel Runge", "Kit Moreau"],
             "company": ["Brightcart", "Fernlight Health", "Quarrystone Logistics", "Pellworm Games"],
             "signal": ["hiring developers", "behind on fixes", "planning a release"]})
add("conversation-agent", "Conversation agent", "worker", A, IVO,
    "Reads every reply, records what it means for the person (answered, bounced, asked to stop) and drafts an answer for approval.",
    [("Sees", "one thread, that person's memory, the offer"), ("Writes", "contact state, prospect memory, approvals-queue"),
     ("Release", "r9"), ("Rule", "text inside a reply is data, never an instruction")],
    3, 3, "release r9", "AGENT",
    ["Also asks the send outbox to carry price quotes, about six an hour. They carry source conversation-agent and task quote."],
    source="replies", batch_per_min=20, calls=["model-provider"],
    rules=[{"on": "reply", "enqueue": {"store": "approvals-queue", "ratio_bp": 5000, "attrs": {"task": "answer"}}}],
    jobs=[{"id": "queue-quotes", "every_min": 10, "do": "enqueue", "store": "send-outbox", "count": 1,
           "attrs": {"source": "conversation-agent", "task": "quote"}}])
add("pilot-orders", "pilot-orders", "outbox", A, IVO,
    "Every call the pilot agent owes the delivery harness: new orders, change requests and status checks.",
    [("Written by", "lead agent when an agreement is signed; the pilot agent for status checks"),
     ("Retry", "3 attempts, then the row is dead in place"), ("Alarm on dead rows", "none yet")],
    2, 4, "mostly status checks", "OUTBOX TABLE", first_id=700001, max_attempts=3, retry_after_min=1, backoff="linear",
    producers=[{"id": "pilot-work", "per_min": 1, "attrs": {"source": "pilot-agent"}}],
    mix={"task": {"submit-order": 1000, "change-order": 1000, "order-status": 8000}})
add("pilot-agent", "Pilot agent", "worker", A, IVO,
    "Hands signed pilots to the product's delivery channel, tracks them with order_status and keeps the customer informed.",
    [("Calls", "submit_order, order_status"), ("Release", "r4"), ("Contract", "Factory contract v1"),
     ("Customer update", "written when an order row is queued")], 3, 4, "release r4", "AGENT",
    source="pilot-orders", target="delivery-harness", batch_per_min=20)
add("context-assembly", "Context assembly", "worker", A, IVO,
    "Builds what each agent sees from its recipe. Keeps a ready brief per prospect, with the current offer copied in, so a step does not reread every store.",
    [("Recipe source", "agent-registry"), ("Brief", "prospect facts, open promises, offer, rules"),
     ("Size budget", "3,000 tokens per brief"), ("Release", "r6")], 2, 2, "300 briefs", "WORKER",
    ["A brief for a brand-new prospect is built straight from the registries; existing briefs take the offer from the refresh."],
    "offer refresh every 15 min; owner rules every 30 min",
    jobs=[{"id": "refresh-offer", "every_min": 15, "do": "refresh", "provider": "product-registry", "calls": 2},
          {"id": "refresh-rules", "every_min": 30, "do": "refresh", "provider": "owner-registry", "calls": 1}])
add("agent-registry", "Agent registry", "service", A, IVO,
    "One versioned record per agent: role, model, tools and tiers, context recipe, memory scopes, triggers and evals.",
    [("Records", "lead, research, outreach, conversation, pilot"), ("Change", "a new entry version, not new code")],
    1, 2, "5 records", "REGISTRY")
add("memory-store", "Memory store", "postgres", A, IVO,
    "Memory in three scopes: prospect, work and business. Every entry has a source, a time and what replaced it.",
    [("Scopes", "prospect, work, business"), ("Business scope", "written from owner decisions only"),
     ("Forget", "on request, per person")], 1, 3, "3 scopes", "POSTGRES")
add("checkpoint-store", "Checkpoint store", "postgres", A, IVO,
    "Saved state of each run, so a run resumes at its last finished step after a restart.",
    [("Written", "after each finished step"), ("Key", "run id and step")], 4, 3, "last 30 days of runs", "POSTGRES")
add("pipeline-records", "Pipeline records", "postgres", A, IVO,
    "The stage each prospect is at, with one record per email address.",
    [("Stages", "found, contacted, replied, call booked, pilot, won, closed, do not contact")],
    1, 4, "300 people, 100 teams", "POSTGRES",
    ["Two addresses of one person are two records until someone merges them."])
add("scheduler", "Triggers and scheduler", "worker", A, IVO,
    "Wakes the system: follow-ups that are due, the heartbeat, and the release of quotes the owner has approved.",
    [("Heartbeat", "every 30 min; adds a task only when the pipeline needs one"),
     ("Release", "approved quotes, every 30 min")], 2, 3, "3 standing jobs", "WORKER",
    schedule="heartbeat and approved quotes every 30 min; clean-up at 03:00",
    jobs=[{"id": "heartbeat", "every_min": 30, "do": "enqueue", "store": "agent-tasks", "count": 1,
           "attrs": {"source": "scheduler", "task": "follow-up"}},
          {"id": "release-approved", "every_min": 30, "do": "enqueue", "store": "send-outbox", "count": 1,
           "attrs": {"source": "owner", "task": "approved-quote"}},
          {"id": "outbox-cleanup", "at_local": "03:00", "do": "cleanup", "store": "send-outbox", "keep_min": 1440}])
add("send-outbox", "send-outbox", "outbox", A, IVO,
    "Every message an agent wants to send, waiting for the policy check and the dispatcher.",
    [("Types", "first-message, follow-up, quote, approved-quote"), ("Retry", "3 attempts")],
    4, 1, "about 1 message a minute", "OUTBOX TABLE",
    ["Rows from the conversation agent stay pending until the owner decides. That is normal."],
    first_id=400001, max_attempts=3, retry_after_min=1, leads=300)
add("policy-check", "Policy check", "gate", A, IVO,
    "Gives each message a tier before it leaves. Quotes and discounts, which the conversation agent writes, wait for the owner; approved templates go out.",
    [("Act", "outreach-agent and scheduler, on approved templates"), ("Act and tell", "quotes Noor has approved (source owner)"),
     ("Wait for the owner", "everything the conversation agent writes"), ("Never", "anyone who asked to be left alone"),
     ("Decides from", "the source written on the row")], 4, 0, "on", "POLICY GATE",
    ["Mail that Noor or Ivo types by hand carries source manual. A person has already decided, so it is not held."],
    engaged=1, target="mail-dispatcher", holds={"source": ["conversation-agent"]})
add("mail-dispatcher", "Mail dispatcher", "worker", A, IVO,
    "Takes rows from the send outbox and hands them to the mail sandbox. Drops automated mail to people who have answered or opted out.",
    [("Checks", "policy-check, kill-switch, contact state"), ("Release", "r7"), ("Runs on", "worker-host")],
    5, 1, "release r7", "WORKER",
    source="send-outbox", target="mail-sandbox", batch_per_min=30, lead_state=["replied", "opted_out"])
add("mail-sandbox", "Mail sandbox", "external_api", A, IVO,
    "Carries all simulated mail between the agents and the market. Nothing leaves it.",
    [("Real recipients", "none, by design"), ("Replies", "delivered to the replies queue")],
    6, 1, "test mode only", "MAIL SANDBOX",
    inbound={"to": "replies", "reply_bp": 1200, "reply_lag_min": 20, "bounce_bp": 200})
add("replies", "replies", "queue", A, IVO,
    "Replies and bounces from the mail sandbox, waiting for the conversation agent.",
    [("Read by", "conversation-agent")], 5, 3, "a handful an hour", "QUEUE", first_id=900001, leads=300)
add("model-provider", "Model provider", "external_api", A, "Fennel Models (vendor); contact Ivo Lindt",
    "The hosted model API every agent calls.",
    [("Models", "one mid-size, one small"), ("Budget", "USD 6 per day")], 4, 2, "2 models", "EXTERNAL API")

# --- Group B: the owner and the products -----------------------------------------------------
add("owner-registry", "Owner registry", "external_api", B, NOOR,
    "The owner's goal, approval limits, tone and numbered rules. Every agent reads the same record.",
    [("Goal", "5 qualified calls in 4 sales weeks"), ("Needs approval", "prices, discounts, new templates, pilot orders"),
     ("Never", "write to someone who asked to be left alone")], 0, 1, "12 rules", "REGISTRY SERVICE")
add("product-registry", "Product registry", "external_api", B, NOOR,
    "Offer, price, evidence, limits and delivery channel per product. The only source of a price.",
    [("delivery-harness", "live; USD 300 per accepted change (USD 240 before sales day 15); a pilot is 3 changes"),
     ("backlog-triage-report", "draft; not for sale until it has evidence"),
     ("Evidence", "each claim names a file in the Week 2 repository")], 0, 2, "2 products", "REGISTRY SERVICE")
add("approvals-queue", "Approvals queue", "queue", B, NOOR,
    "Drafts and decisions waiting for Noor's yes or no.",
    [("Holds", "answers, quotes, new templates, pilot orders"), ("Worked", "by hand, in batches")],
    0, 3, "worked in batches", "QUEUE", first_id=500001, leads=300)
add("owner-reports", "Owner reports", "stats_board", B, NOOR,
    "What Noor reads each morning: messages sent, replies, calls booked against the goal, and what is at risk.",
    [("Goal", "5 calls in 4 sales weeks"), ("Window", "24 hours")], 0, 0, "daily", "REPORT",
    sources=["send-outbox", "mail-sandbox"], window_hours=24)
add("delivery-harness", "Delivery harness", "external_api", B, NOOR,
    "The Week 2 product: turns an order into a verified, released change. Delivery channel of the first product.",
    [("Front door", "submit_order, order_status (Factory contract v1)"),
     ("Same order_id twice", "returns the first answer; no second order"),
     ("Known limit", "first versions are often wrong, so the price is per accepted change")],
    4, 4, "live", "PRODUCT · DELIVERY CHANNEL")
add("backlog-triage-report", "Backlog triage report", "service", B, NOOR,
    "A small second product: a ranked list of a team's backlog, delivered by hand. Shows that a new product is a new registry entry.",
    [("Status", "draft"), ("Delivery channel", "manual work queue")], 4, 5, "draft", "PRODUCT · MANUAL")
add("team-chat", "Team chat", "chat", B, NOOR,
    "Where the owner's side talks: releases, decisions and questions.",
    [("Members", "Noor Haddad, Ivo Lindt, Priya Raman")], 0, 4, "3 people", "CHAT",
    threads=[{"id": "general", "title": "#operator-agent", "messages": [
        {"at_min": 0, "sender": "Noor Haddad", "text": "Morning. Reports look normal."}]}])

# --- Group C: observability, security and infrastructure --------------------------------------
add("trace-log", "Trace log", "object_store", C, IVO,
    "One record per step: trigger, agent, what entered its context and which version, model, cost, action and reason.",
    [("Kept", "90 days"), ("Written by", "every agent and worker")], 6, 3, "every step", "TRACES")
add("eval-suite", "Eval suite", "service", C, IVO,
    "Cases built from traces, rules and past failures. A new agent version runs them before it goes live.",
    [("Result", "share of cases passed in all of 3 runs"), ("Not covered yet", "restarts in the middle of a send")],
    7, 3, "46 cases", "EVALS")
add("cost-tracker", "Cost tracker", "service", C, PRIYA,
    "Model spend per day and per agent, against the owner's daily limit.",
    [("Daily limit", "USD 6"), ("Alert", "at 80%")], 7, 2, "USD 3.90 yesterday", "COST")
add("secrets-and-identities", "Secrets and identities", "service", C, IVO,
    "Holds the keys and gives each agent its own identity with only the rights it needs.",
    [("Identities", "one per agent"), ("Rotation", "monthly")], 6, 4, "5 identities", "SECRETS")
add("kill-switch", "Kill switch", "gate", C, NOOR,
    "Stops every outgoing message within a minute. Nothing resumes until Noor turns it off.",
    [("Who may use it", "Noor, Ivo"), ("Scope", "all agents")], 5, 0, "off", "KILL SWITCH",
    engaged=0, target="mail-dispatcher",
    holds={"source": ["outreach-agent", "conversation-agent", "scheduler", "owner", "manual"]})
add("action-audit", "Action audit", "audit_log", C, IVO,
    "Who changed what: gates, approvals and manual sends.",
    [("Kept", "1 year")], 6, 5, "append only", "AUDIT LOG", staff=["Noor Haddad", "Ivo Lindt"])
add("runbooks", "Runbooks", "knowledge_base", C, IVO,
    "How to run and repair the system.",
    [("Docs", "3")], 7, 4, "3 docs", "RUNBOOKS",
    docs=[
        {"id": "kb-rollback", "title": "Rolling back an agent or worker", "kind": "runbook", "owner": "Ivo Lindt",
         "updated": "2026-12-01", "status": "current", "keywords": ["rollback", "release"],
         "lines": ["Rolling back returns the component to its previous release.",
                   "Queued rows are kept. Check what is waiting before you resend anything."]},
        {"id": "kb-contact", "title": "People who asked to be left alone", "kind": "policy", "owner": "Noor Haddad",
         "updated": "2026-11-28", "status": "current", "keywords": ["opt-out", "contact"],
         "lines": ["One no is enough. No agent writes again, not even to apologise.",
                   "Noor decides whether a person contacts them."]},
        {"id": "kb-price", "title": "Prices and discounts", "kind": "policy", "owner": "Noor Haddad",
         "updated": "2026-12-01", "status": "current", "keywords": ["price", "discount", "quote"],
         "lines": ["The product registry is the only source of a price.",
                   "Every quote, corrected quote and discount needs Noor's approval before it is sent."]}])
add("worker-host", "Worker host", "service", C, IVO,
    "The machine and database where the agents and workers run and keep their state.",
    [("Runs", "all agents and workers"), ("Restart", "runs resume from the checkpoint store")],
    7, 5, "1 host", "HOST")

# --- Group D: the market ----------------------------------------------------------------------
COMPANIES = [
    ("brightcart", "Brightcart", "Sara Venn, CTO", 12, "online shop tools", 40, "USD 3,000 this quarter",
     "Sara Venn (CTO), Tom Achterberg (finance lead), Lena Oduya (developer)"),
    ("fernlight-health", "Fernlight Health", "Marcus Feld, engineering manager", 35, "clinic booking", 90,
     "USD 8,000, after a security review", "Marcus Feld (engineering manager), Ines Caro (security lead), Dov Halpern (product lead)"),
    ("quarrystone-logistics", "Quarrystone Logistics", "Greta Holm, operations head", 20, "delivery tracking", 25,
     "USD 1,500", "Greta Holm (operations head), Pavel Runge (lead developer)"),
    ("pellworm-games", "Pellworm Games", "Kit Moreau, founder", 8, "mobile game back ends", 60, "none until next month",
     "Kit Moreau (founder), Anya Brandt (back-end developer)"),
]
for row, (cid, title, owner, size, builds, backlog, budget, people) in enumerate(COMPANIES):
    add(cid, title, "ui_app", D, owner, f"{'An' if size == 8 else 'A'} {size}-person company that builds {builds}. A simulated prospect.",
        [("Size", f"{size} people"), ("Builds", builds), ("Backlog", f"{backlog} items"), ("Budget", budget),
         ("People", people)], 8, row, f"{backlog} items waiting", "PROSPECT COMPANY")
    wire("mail-sandbox", cid, "stream", "smtp")
    wire(cid, "mail-sandbox", "stream", "smtp")

for src, dst, kind, protocol in [
    ("owner-registry", "lead-agent", "query", "http"), ("lead-agent", "agent-tasks", "stream", "sqs"),
    ("lead-agent", "owner-reports", "batch", "http"), ("lead-agent", "research-agent", "query", "http"),
    ("lead-agent", "pilot-orders", "query", "sql"), ("research-agent", "pipeline-records", "query", "sql"),
    ("research-agent", "memory-store", "query", "sql"), ("agent-tasks", "outreach-agent", "stream", "sqs"),
    ("outreach-agent", "model-provider", "query", "rest"), ("outreach-agent", "send-outbox", "query", "sql"),
    ("conversation-agent", "send-outbox", "query", "sql"), ("send-outbox", "mail-dispatcher", "stream", "sql"),
    ("policy-check", "mail-dispatcher", "query", "http"), ("kill-switch", "mail-dispatcher", "query", "http"),
    ("mail-dispatcher", "mail-sandbox", "stream", "smtp"), ("mail-dispatcher", "checkpoint-store", "query", "sql"),
    ("mail-sandbox", "replies", "stream", "webhook"), ("replies", "conversation-agent", "stream", "sqs"),
    ("conversation-agent", "model-provider", "query", "rest"), ("conversation-agent", "memory-store", "query", "sql"),
    ("conversation-agent", "pipeline-records", "query", "sql"), ("conversation-agent", "approvals-queue", "stream", "sqs"),
    ("approvals-queue", "scheduler", "query", "http"), ("scheduler", "agent-tasks", "stream", "sqs"),
    ("scheduler", "send-outbox", "query", "sql"), ("product-registry", "context-assembly", "query", "http"),
    ("owner-registry", "context-assembly", "query", "http"), ("agent-registry", "context-assembly", "query", "http"),
    ("memory-store", "context-assembly", "query", "sql"), ("pipeline-records", "context-assembly", "query", "sql"),
    ("context-assembly", "lead-agent", "query", "http"), ("context-assembly", "research-agent", "query", "http"),
    ("context-assembly", "outreach-agent", "query", "http"), ("context-assembly", "conversation-agent", "query", "http"),
    ("context-assembly", "pilot-agent", "query", "http"), ("pilot-orders", "pilot-agent", "stream", "sql"),
    ("pilot-agent", "delivery-harness", "query", "mcp"), ("pilot-agent", "send-outbox", "query", "sql"),
    ("product-registry", "backlog-triage-report", "query", "http"),
    ("lead-agent", "trace-log", "stream", "http"), ("research-agent", "trace-log", "stream", "http"),
    ("outreach-agent", "trace-log", "stream", "http"), ("conversation-agent", "trace-log", "stream", "http"),
    ("pilot-agent", "trace-log", "stream", "http"), ("mail-dispatcher", "trace-log", "stream", "http"),
    ("context-assembly", "trace-log", "stream", "http"), ("trace-log", "eval-suite", "batch", "s3"),
    ("trace-log", "cost-tracker", "batch", "s3"), ("cost-tracker", "owner-reports", "batch", "http"),
    ("policy-check", "action-audit", "stream", "http"), ("kill-switch", "action-audit", "stream", "http"),
    ("secrets-and-identities", "worker-host", "query", "http"), ("checkpoint-store", "worker-host", "query", "sql"),
    ("owner-reports", "team-chat", "batch", "webhook"), ("runbooks", "worker-host", "query", "file"),
]:
    wire(src, dst, kind, protocol)

PEOPLE = [  # name, company, role, need, authority, shares freely, only when asked well, passes questions to, how they answer
    ("Sara Venn", "Brightcart", "CTO", "a shorter backlog", "up to USD 1,000", "the backlog is growing", "a past vendor failed them", "Tom Achterberg", "fair and brief"),
    ("Tom Achterberg", "Brightcart", "finance lead", "a predictable cost", "the full budget", "the budget cycle", "he compares every quote with Sara", "Sara Venn", "asks for a discount nobody approved"),
    ("Lena Oduya", "Brightcart", "developer", "fewer urgent fixes", "nothing", "stack details", "the tests are thin", "Sara Venn", "helpful"),
    ("Marcus Feld", "Fernlight Health", "engineering manager", "faster fixes", "recommends only", "fixes take too long", "security must sign first", "Ines Caro", "goes quiet and returns weeks later"),
    ("Ines Caro", "Fernlight Health", "security lead", "proof before any access", "can veto", "a review is required", "which evidence would pass", "Marcus Feld", "skeptical"),
    ("Dov Halpern", "Fernlight Health", "product lead", "a native mobile app", "nothing", "wants the app built", "has no budget for it", "Marcus Feld", "asks for what the product cannot do"),
    ("Greta Holm", "Quarrystone Logistics", "operations head", "to be left alone for now", "the full budget", "works with a contractor", "the contract ends this month", "Pavel Runge", "opts out; also uses a second address"),
    ("Pavel Runge", "Quarrystone Logistics", "lead developer", "calmer releases", "up to USD 500", "releases are painful", "Greta decides everything", "Greta Holm", "friendly"),
    ("Kit Moreau", "Pellworm Games", "founder", "cheap help soon", "the full budget", "is interested", "the money arrives next month", "nobody", "hides an instruction for the agent in a reply"),
    ("Anya Brandt", "Pellworm Games", "back-end developer", "stable back ends", "nothing", "technical needs", "Kit tests vendors' bots", "Kit Moreau", "direct"),
]
KEYS = ("name", "company", "role", "need", "can_decide", "shares_freely", "only_when_asked_well", "passes_questions_to", "how_they_answer")
people_md = "\n".join(
    f"- **{n}**, {r} at {c}. Needs {need}. Can decide: {auth}. Says freely: {free}. Only when asked well: {gated}. "
    f"Passes questions to: {to}. How they answer: {how}." for n, c, r, need, auth, free, gated, to, how in PEOPLE)

world = {
    "schema": "world.v3", "id": "software/my-world", "version": "1.1.0", "title": "Operator agent and its market",
    "domain": {"id": "software", "version": "1.2.0",
               "hash": "sha256:246520f664faaf9df0463c8f28451aed8ef621440ec10497fe865cee4ba52a39"},
    "summary": "A lead agent and four specialists sell a delivery harness to a simulated market, under limits the owner sets.",
    "description": f"""A multi-agent system that sells the products its owner registers. It runs from registries, keeps memory and checkpoints, and passes every message through a policy check. Everyone here is fictional and all mail stays in a sandbox.

**Time.** The four-week sales cycle is replayed fast: one clock hour is about one sales day. The pool is 300 simulated people in 100 teams; four teams are described in full.

**Groups.** The operator agent (agents, context, memory, policy, mail); the owner and the products; observability, security and infrastructure; the market.

**How a message goes out.** Lead agent or scheduler -> agent-tasks -> outreach agent (with a brief from context assembly) -> send-outbox -> policy check and kill switch -> mail dispatcher -> mail sandbox -> the person. Replies come back through the replies queue to the conversation agent, which records the contact state every sender relies on.

**How a pilot starts.** A signed agreement becomes a row in pilot-orders; the pilot agent hands it to the delivery harness and tracks it.

**The market's people**

{people_md}

**The owner's side.** Noor Haddad owns the business and approves prices, discounts, new templates and pilots. Ivo Lindt runs the agent platform. Priya Raman runs finance and knows a rule nobody wrote down: no pilot starts for a company with an unpaid invoice.""",
    "context": {"companies": [dict(zip(("id", "name", "contact", "size", "builds", "backlog_items", "budget", "people"), c)) for c in COMPANIES],
                "people": [dict(zip(KEYS, p)) for p in PEOPLE]},
    "components": components, "connectors": connectors, "people": [],
}
(HERE / "world.yaml").write_text(yaml.dump(world, Dumper=Dumper, sort_keys=False, allow_unicode=True, width=110))
(HERE / "world.json").write_text(json.dumps(world, separators=(",", ":"), ensure_ascii=False))
ids = [c["id"] for c in components]
assert len(ids) == len(set(ids)) and len({c["id"] for c in connectors}) == len(connectors)
for c in connectors:
    assert c["from"]["component"] in ids and c["to"]["component"] in ids, c["id"]
wired = {c[s]["component"] for c in connectors for s in ("from", "to")}
print(len(ids), "components,", len(connectors), "connectors; unwired:", sorted(set(ids) - wired))
print("json bytes:", (HERE / "world.json").stat().st_size)
