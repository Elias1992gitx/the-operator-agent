# Architecture

**Status:** built, and used in the Sim Hours practice runs in [RESULTS.md](RESULTS.md). The [interactive map](docs/architecture.html) shows the earlier interim design; where they differ, this file is right.

## Goal

The market's owner sets the goal at the start of each run. For our own business, the goal is 5 qualified calls in 4 simulated weeks.

## Agents

| Agent | Role | Model |
|---|---|---|
| Lead | Plans the day's work and assigns it. Runs on a daily tick, and only if a company is still open | Sonnet 5.6 |
| Research | Finds the facts that matter about each company | Haiku 5.5 |
| Outreach | Writes the first email to a company | Haiku 5.5 |
| Conversation | Handles everything a buyer says: answers, calls, orders, hand-offs | Haiku 5.5 |
| Pilot | Tells the customer when an order changes state | Haiku 5.5 |
| Publisher | Writes at most one post a week | Haiku 5.5 |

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

We have not compared this team with a single agent, so we do not claim it is better.

## Persistence and recovery

- Every event is saved before work starts. A repeat gets the first answer.
- Every write has a fixed id, saved before it is sent. A finished write is never sent again.
- A hanging call is tried again early, but only when it carries that id or only reads.
- Connecting to the market is tried up to 4 times.
- An event that fails is tried again on the next tick, up to twice. Finished steps are skipped.
- After `stop`, no new write starts.

## Policy tiers

Each agent's file gives every action a tier. Code checks it; a model cannot change it.

| Tier | Examples |
|---|---|
| Act | Messages, calls, and orders at the price in force |
| Wait for the owner | Discounts, and any order one of the owner's rules holds back |
| Not available | Any action missing from that agent's file |

Some things are blocked for every agent, such as writing to someone who opted out. [AUTONOMY.md](AUTONOMY.md) has the list.

## Adding something new

| New | What changes |
|---|---|
| Product | One file in `registries/products/`: offer, price, evidence, limits, delivery channel |
| Owner rule | One new version in `registries/owner/` |
| Agent | One file in `registries/agents/`: role, model, tools, tiers, context recipe, memory scopes, triggers |

Each entry is checked against its schema before use. One shared executor runs every agent from its record. New code is needed only for a new kind of tool or delivery channel.

## Observability

Each step records its trigger, agent and version, the size of each part of its brief, model, tokens, cost, reason, action and result, in one file per run.

## Main trade-offs

- **Speed over review:** orders at the current price do not wait for the owner, so a wrong order is possible. The order check and the price check limit this.
- **One event at a time:** simpler and safer, but a slow event delays the next one.
- **Small briefs over full history:** cheaper and more focused, but a fact nobody saved is lost.
