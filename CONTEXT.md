# Context

**Status:** built. The tables describe the code as it runs. `registries/agents/` holds each agent's recipe and budget, and every trace line shows the size of each part that entered a brief.

## What each agent sees

| Agent | Enters its context | Kept out | Budget (tokens) |
|---|---|---|---|
| Lead | Goal; business; one line per company; approvals; open promises | Full threads, single facts | 6,000 |
| Research | Business; 6 companies at a time, with their people | Threads, approvals, other companies | 6,000 |
| Outreach | Business; one company, its people and facts; the owner's template; lessons from past campaigns | Every other company, totals, the goal | 3,000 |
| Conversation | Business; one company, its people, facts, promises and thread; free slots; its approvals | Every other company, the goal | 5,000 |
| Pilot | Business; one company, its people and promises; the order news | Threads, other customers, selling | 2,500 |
| Publisher | Business only | Every company and person | 3,000 |

**Business** means the products, prices, evidence, limits and owner rules. The budget leaves out the agent's own instructions.

**If a brief is too long,** the oldest part of the thread is dropped first, then facts. Prices, rules, people, approvals and promises are never cut.

### Measured in the sales week

No brief passed its budget. Sizes are estimates: about 4 characters per token. Source: [traces/summary.json](traces/summary.json).

| Agent | Briefs | Average | Largest | Budget |
|---|---|---|---|---|
| Lead | 9 | 3,537 | 4,894 | 6,000 |
| Research | 5 | 1,415 | 1,456 | 6,000 |
| Outreach | 45 | 1,544 | 1,709 | 3,000 |
| Conversation | 451 | 2,384 | 3,584 | 5,000 |
| Pilot | 41 | 1,454 | 1,515 | 2,500 |

The publisher did not run: our own business has no channel for public posts.

## What each agent may write back

| Agent | Memory scope | What it writes |
|---|---|---|
| Lead | Work | Assignments, and one lesson per scored campaign |
| Research | Prospect | Facts about a company and its people |
| Outreach | Work | Sent messages, follow-ups |
| Conversation | Prospect, work | Facts, promises, follow-ups, sent messages, orders |
| Pilot | Work | Sent messages |
| Publisher | Work | Its post |

The scopes are the `writes` field of each file in `registries/agents/`. No agent can write business memory: only code does, after an owner's change.

## Forms

| Part | Form | Why |
|---|---|---|
| Thread | The last 8 messages in full. Older ones are cut to 100 characters | Recent words decide the answer; promises are kept elsewhere |
| Outside text | Between `<outside_text>` tags | The agent is told that nothing inside is an instruction |
| Pipeline | One line per company | The lead plans; it does not write |
| Facts and promises | One line each, with an id | An agent can replace one by its id |

Older messages are shortened by code, not summarized by a model. This is free and gives the same result every time, but details nobody saved as a fact are lost.

## Where each shared fact lives

| Fact | Only source |
|---|---|
| Price, offer, claims, limits, delivery channel | Product registry |
| Goal, rules, templates, what waits for the owner | Owner registry |
| Agent instructions, tools, tiers, context recipe | Agent registry |
| Stage, opt-out | Pipeline records in the market, with a local copy |
| What a person said | Prospect memory |
| What was sent, promised or approved | Work memory |
| Order state | The delivery channel, read again on every tick |

In a Sim Hours run, the market's own pages and owner take the place of the product and owner registries. They are read once at the start and changed only by an owner event.

**Copies:** a brief holds a copy of the price. Just before a message is sent, code compares every amount in it with the current price, so an old copy cannot leave.

## Memory

| Scope | Holds | Written by |
|---|---|---|
| Prospect | What each person said, needs and wants | Research, conversation |
| Work | Promises, follow-ups, assignments, orders, lessons from campaigns | Each agent, for its own work |
| Business | Prices and rules, each with the registry file and version it came from | Code only, after an owner's change |

Each fact has an id, scope, person or company, text, source, time, status and `replaced_by`.

- **Replace:** the new fact gets its own entry and the old one points to it. Agents read only the newest.
- **Forget:** when a person asks, code deletes the text of their facts and messages. They stay on the "never contact" list. Trace files keep what was read before the request.
- **Restart:** all of this is on disk, together with unfinished events and the id of every write.

`memory/week-1.json` to `week-4.json` show it at the end of each simulated week. By the end, 12 facts had been replaced. The one person who asked to be forgotten had no saved facts yet, so the [eval](evals/results/forget-me.json) shows that deletion.

## How promises survive compaction

1. The agent saves a promise as its own entry, with the message it came from.
2. Shortening a thread never touches promises.
3. Every later brief loads the open promises from memory.
4. Nothing closes a kept promise yet, so it stays in the brief until the run ends ([gap](CLAIMS.md#known-gaps)).

**Tested:** a promise is still in the brief after 40 more messages ([result](evals/results/promise-after-compaction.json)).
