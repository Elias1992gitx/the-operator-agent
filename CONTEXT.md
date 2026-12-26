# Context

**Status:** the memory scopes, budgets and briefs are built. The tables below are the approved design for our own sales week. The built system differs in these ways:

| Topic | What is built |
|---|---|
| Budget per step | Lead and research 6,000 tokens; conversation 5,000; outreach and publisher 3,000; pilot 2,500 |
| Agents | A publisher was added |
| Sending | Agents propose a message and code sends it after the checks. There is no draft queue |
| Prices and rules | Read from the market when a run starts, and changed when the owner changes them. There is no timed refresh |

Each trace shows the size of every part of a brief.

## What each agent sees

| Agent | Enters its context | From | Form | Budget (tokens) |
|---|---|---|---|---|
| Lead | Goal and rules | Owner registry | Short list | 500 |
| | Counts per stage, prospects at risk | Pipeline records | Summary table | 1,500 |
| | Open work and promises | Work memory | List | 1,000 |
| Research | Who the product suits, and its limits | Product registry | Short list | 1,000 |
| | Known companies and people | Pipeline records | Names and stage | 1,000 |
| | One candidate team | Market | Profile | 1,000 |
| Outreach | One prospect: facts, stage, last contact | Pipeline and prospect memory | Brief | 1,500 |
| | Offer and allowed claims | Product registry | Entry extract | 1,000 |
| | Tone and template | Owner registry | Text | 500 |
| Conversation | The new reply, marked as untrusted | Replies queue | Quoted text | 500 |
| | One thread: recent messages, older ones summarized | Work memory | Messages and summary | 1,000 |
| | That person's facts and open promises | Prospect and work memory | List | 500 |
| | Offer, price and limits | Product registry | Entry extract | 1,000 |
| Pilot | One signed agreement and its order rows | Pilot orders | Fields | 1,000 |
| | Delivery channel and limits | Product registry | Entry extract | 1,000 |
| | Customer contact and open promises | Pipeline and work memory | List | 1,000 |

Every agent has a total budget of 3,000 tokens per step, not counting its instructions. The total comes from the approved design; the split per row is proposed.

**If a brief is too long,** shorten it in this order: old messages, then background facts. Never cut the price, contact state, rules or open promises. If it still does not fit, stop and report it.

## What each agent may write, and what is kept out

| Agent | May write | Kept out |
|---|---|---|
| Lead | Tasks, owner report | Full threads, raw replies |
| Research | Pipeline records, prospect memory | Threads, prices quoted, approvals |
| Outreach | Outbox drafts | Every other prospect, pipeline totals |
| Conversation | Contact state, prospect memory, open promises, approval requests | Other people's threads, other companies, the sales goal |
| Pilot | Harness orders, order state, customer update drafts | Sales threads, other customers |

No agent may write to the registries or to business memory. Only an owner decision can change those.

## Where each shared fact lives

| Fact | Only source |
|---|---|
| Price, offer, claims, limits, delivery channel | Product registry |
| Goal, rules, tone, approval limits | Owner registry |
| Agent instructions, tools, context recipe | Agent registry |
| Stage and contact state | Pipeline records |
| What a person said | Prospect memory |
| What was sent or promised | Work memory |
| Order state | The harness, read with `order_status` |

A brief holds a copy together with the version it came from. Offers refresh every 15 minutes and rules every 30. Before sending, the policy check compares the version in the draft with the registry. An old version goes back to be drafted again.

## Memory

| Scope | Holds | Written by |
|---|---|---|
| Prospect | What each person said, needs and wants | Research, conversation |
| Work | What was sent, what is open, what was promised | Every agent, for its own work |
| Business | Offer, prices and rules, as references to registry versions | Owner decisions only |

Each entry has: id, scope, person or task, text, source, time, `replaced_by`, and status.

- **Replace:** a newer fact gets a new entry, and the old one points to it. Agents read only the newest. The old one stays for review.
- **Forget:** on request, the text of all entries about that person is deleted. A marker stays with an id and "do not contact", so nobody adds them again by mistake.
- **Opt-out:** stored in the pipeline record as well, because every send checks it there.

## How promises survive compaction

1. When an agent makes a promise, it saves a work memory entry at once: who, what, by when, source message.
2. Compaction summarizes only the messages. It never edits promises.
3. Every later brief loads open promises from memory, not from the summary.
4. A promise closes only when a trace shows it was kept, or when Noor cancels it.

**Example.** In message 12 the agent promises Ines the security evidence by Friday. By message 40, message 12 has been summarized. The promise still appears in the brief because it is its own entry.

**Test to build:** make a promise early, compact the thread, and check that the promise is still in the brief and is kept.
