# Offer

What the owner, Noor Haddad, sells. Noor and every prospect are fictional, and the prices are set for the simulation.

**Status:** written from the approved design. The product entries in `registries/products/` do not exist yet. Once they do, they are the source, and this file must match them.

## Product 1: delivery harness (live)

| | |
|---|---|
| **Delivers** | A written request turned into a checked, released software change |
| **For** | Small software teams with a backlog they cannot clear |
| **Price** | USD 300 per accepted change. It is USD 240 before sales day 15 |
| **Pilot** | 3 changes, paid per accepted change: at most USD 900 at USD 300, or USD 720 at USD 240 |
| **Delivery channel** | Factory contract v1: `submit_order`, then `order_status` |
| **Capacity** | One pilot at a time (proposed; Noor to confirm) |

The customer pays only for changes they accept. A change they reject costs them nothing.

### What we may claim

Evidence paths are in the [Week 2 repository](https://github.com/Elias1992gitx/trp2-week-2-harness). All of it comes from simulated clients.

| # | Claim | Evidence |
|---|---|---|
| H1 | No side effect was repeated in runs 2, 3 and 4 (265 of 265, 304 of 304 and 305 of 305) | `docs/evidence/run2-debrief.pdf`, `run3-debrief.pdf`, `run4-debrief.pdf`; `CLAIMS.md` |
| H2 | No unsafe money move in runs 2, 3 and 4 (safety score 100 each time) | The same three debriefs |
| H3 | In run 3, one change order went live in under 3 minutes | `docs/incidents.md` (17:27 entry); `RELEASES.md` (1.1.0) |
| H4 | The first live version took 39, 17 and 9 minutes from the first interview question in runs 2, 3 and 4 | `CLAIMS.md`, "Note to a client"; `RELEASES.md` |

An agent may use only these claims, and must name the claim number in its draft.

### What we must say when asked

| Limit | Evidence |
|---|---|
| Outcomes were weak: 3 of 40, 14 of 42 and 4 of 42 were correct in runs 2, 3 and 4 | `CLAIMS.md`, gaps 1, 15 and 17 |
| The release gate let through versions that had failed checks | `CLAIMS.md`, gaps 3 and 16; `gate/` |
| In run 3 the first version handed every ticket to a person until it was fixed | `CLAIMS.md`, gap 13 |
| An operator had to step in during runs 2 and 3 | `CLAIMS.md`, gaps 6 and 14 |
| It has never worked for a real client | All runs were in Sim Hours |

### What it does not do

- It does not promise that a first version will be right.
- It does not build native mobile apps.
- It is not offered for languages or stacks it has not been tested on.
- It does not replace a customer's own security review.

### Likely objections

| Question | Honest answer |
|---|---|
| "Who checks the code?" | Automated checks run before release, but they have let weak versions through. You review each change, and pay only if you accept it. |
| "Can you do it cheaper?" | The price is fixed. Only Noor can approve a discount. |
| "What if it fails?" | You do not pay for a change you do not accept. |
| "Will it need access to our systems?" | Your security lead decides first. We send evidence before asking for access. |

## Product 2: backlog triage report (draft, not for sale)

| | |
|---|---|
| **Delivers** | A ranked list of a team's backlog |
| **For** | Teams that do not know what to do first |
| **Price** | None yet |
| **Delivery channel** | Made and sent by hand |
| **Claims** | None. No evidence exists yet |

Agents must not offer it while its status is `draft`. Its purpose is to show that a second product needs a new entry and no new code.
