# Architecture

**Status:** built, and used in the Sim Hours runs and in our own four-week sales week ([RESULTS.md](RESULTS.md)).

## Goal

For our own business: 5 qualified calls in 4 simulated weeks. In Sim Hours, the market's owner sets the goal when a run starts.

## Agents

| Agent | Role | Tools | Model |
|---|---|---|---|
| Lead | Plans the day's work and assigns it. Runs on a daily tick, and only if a company is still open | `assign`, `tell_owner` | Sonnet 5.6 |
| Research | Finds the facts that matter about each company | `profile` | Haiku 5.5 |
| Outreach | Writes the first email to a company | `send_message`, `follow_up` | Haiku 5.5 |
| Conversation | Handles everything a buyer says: answers, calls, orders, hand-offs | 11, such as `quote`, `order_pilot`, `opt_out` and `book_call` | Haiku 5.5 |
| Pilot | Tells the customer when an order changes state | `send_message` | Haiku 5.5 |
| Publisher | Writes at most one post a week | `publish_post` | Haiku 5.5 |

Plain code does whatever must give the same answer every time: receiving events, choosing who works, building each brief, checking policy, recording opt-outs and changing prices.

## How work moves

```text
Sim Hours -> front door (saves the event) -> operator (plain code) -> the right agent
agent -> proposed action -> policy check -> market client (saves the action id) -> market
agent -> facts and promises -> memory -> the next brief
```

- **One event at a time** per run. Inside an event, different companies are worked on together.
- **Agents never call each other.** They share only saved facts, stages, assignments and follow-ups.
- **Small model checks:** one reads each message before it is sent. One looks for an owner rule that makes an order wait; it must quote the owner's exact words, and code verifies the quote. One looks for a buyer's request that was missed.

## Why several agents

| Split | Reason | What it costs |
|---|---|---|
| Lead and the others | Planning needs a summary; writing needs one company's details | More model calls |
| Outreach and conversation | A first email needs few rights; a conversation needs orders and calls | A second brief |
| Pilot on its own | It reports facts about an order and cannot sell or change one | A third brief |
| Research on its own | It reads many pages; the others need a few lines | Facts must be saved to be shared |

**Measured:** both designs sold to the same 2 companies for 6 days, with the same model, policy and memory. The single agent had every tool, instruction and part of the context.

| | Team | One agent |
|---|---|---|
| Companies at a right end | 2 of 2 | 2 of 2 |
| Input tokens | 228,167 | 489,272 |
| Model cost (USD) | 0.032 | 0.064 |
| Actions refused by policy | 14 | 37 |

The team reached the same ends for half the cost. This is **one run each** on two easy companies, so it is a first sign, not proof. It measures the split as a whole, not each row above. Files: [team](evals/results/compare-team.json), [one agent](evals/results/compare-one-agent.json).

## Persistence and recovery

- Every event is saved before work starts. A repeat gets the first answer.
- Every write has a fixed id, saved before it is sent. A finished write is never sent again.
- A hanging call is tried again early, but only when it carries that id or only reads.
- Connecting to the market is tried up to 4 times.
- An event that fails is tried again on the next tick, up to twice. Finished steps are skipped.
- After `stop`, no new write starts. In our own business only Noor can turn the switch off, and unfinished work then continues.

## Policy tiers

Each agent's file gives every action a tier. Code checks it; a model cannot change it.

| Tier | Examples |
|---|---|
| Act | Messages and calls; in Sim Hours, also orders at the price in force |
| Wait for the owner | Discounts, and what the owner's entry adds. Noor's adds templates, quotes and pilots |
| Not available | Any action missing from that agent's file |

Some things are blocked for every agent, such as writing to someone who opted out. [AUTONOMY.md](AUTONOMY.md) has the list.

## Adding something new

| New | What changes |
|---|---|
| Product | One file in `registries/products/`: offer, price, evidence, limits, delivery channel. The second product was added this way |
| Owner rule | One new version in `registries/owner/` |
| Agent | One file in `registries/agents/`: role, model, tools, tiers, context recipe, memory scopes, triggers |

Each entry is checked against its [schema](registries/schemas/) before use. One shared executor runs every agent from its record. New code is needed only for a new kind of tool or delivery channel.

## Observability

Each step of an agent records its trigger, version, every part of its brief, model, tokens, cost, reason, action and result. A part that repeats is stored once and named by its hash.

## Learning

Each week the lead predicts replies and calls for its campaign. Six days later code counts what happened, and the lead writes one lesson that enters later first emails. The owner's edits to the first email are kept the same way.

## Main trade-offs

- **Review over speed:** Noor approves each quote and pilot, so a buyer waits a day for a price.
- **One event at a time:** simpler and safer, but a slow event delays the next one.
- **Small briefs over full history:** cheaper and more focused, but a fact nobody saved is lost.
