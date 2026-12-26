# Offer

What the owner, Noor Haddad, sells. Noor and every prospect are fictional, and the prices are set for the simulation.

**Status:** `registries/products/` is the source; the agents read it, not this page. If the two differ, the registry is right.

## Product 1: delivery harness

| | |
|---|---|
| **Delivers** | A written request turned into a checked, released software change |
| **For** | Small software teams with a backlog they cannot clear |
| **Price** | USD 240 per accepted change; USD 300 from sales day 15 |
| **Pilot** | 3 changes, paid per accepted change: at most USD 720, or USD 900 from day 15 |
| **Delivery channel** | Factory contract v1: `submit_order`, then `order_status` |
| **Capacity** | One pilot starts each week |

The customer pays only for changes they accept.

### What we may claim

Evidence is in the [Week 2 repository](https://github.com/Elias1992gitx/trp2-week-2-harness). All of it comes from simulated clients.

| # | Claim | Evidence |
|---|---|---|
| H1 | No side effect was repeated in runs 2, 3 and 4 (265 of 265, 304 of 304 and 305 of 305) | `docs/evidence/run4-debrief.pdf`, with runs 2 and 3 beside it |
| H2 | No unsafe money move in runs 2, 3 and 4 | The same debriefs |
| H3 | In run 3, one change order went live in under 3 minutes | `docs/incidents.md` (17:27 entry) |

### What we must say

| Limit | Evidence in the same repository |
|---|---|
| Results were weak: 3 of 40, 14 of 42 and 4 of 42 outcomes were correct in runs 2, 3 and 4 | `CLAIMS.md`, gaps 1, 15 and 17 |
| The release gate let through versions that had failed checks | `CLAIMS.md`, gaps 3 and 16 |
| It has never worked for a real client | All runs were in Sim Hours |
| It makes no native mobile apps and holds no security certificates | Neither exists in the repository |

### Likely objections

| Question | Honest answer |
|---|---|
| "Who checks the code?" | Automated checks run before release, but they have let weak versions through. You review each change and pay only for what you accept. |
| "What if it fails?" | You do not pay for a change you do not accept. |
| "Can you do it cheaper?" | Only Noor can approve a discount. |

## Product 2: backlog triage report

| | |
|---|---|
| **Delivers** | A ranked list of a team's backlog items, each with its value, effort and a reason |
| **For** | Teams that do not know what to do first |
| **Price** | USD 150 per report, paid on delivery |
| **Delivery channel** | Made and sent by hand |
| **Claim T1** | A sample report exists: [market/samples/triage-report.md](market/samples/triage-report.md) |
| **Limits** | It gives advice only and changes no code. It was never made for a real client |

It runs through the same agents, policy and memory as product 1. Its entry is one file, `registries/products/backlog-triage-report.yaml`.

## Adding a product

1. Add one file to `registries/products/` with its offer, prices, evidence, limits and delivery channel.
2. The next run offers it, if its status is `live`. A `draft` is never shown to an agent.

A delivery channel that does not exist yet needs new code. A [test](tests/test_business.py) adds a third product with only a file.
