# Autonomy

**Status:** these are the limits in the built system. "Seen in" names practice runs in Sim Hours ([RESULTS.md](RESULTS.md)) or a local test. In a Sim Hours run, "the owner" is that market's owner.

## Acts alone

| Action | Limit | Seen in |
|---|---|---|
| Send an email | Known people only, one per person in each step, after the message checks | Runs 2 to 5 |
| Book a call | A free slot that has not passed | Runs 2 to 5 |
| Order a pilot | The price in force, and no owner rule that holds it back | Runs 4 and 5 |
| Pass a request to the owner | Always with a reason | Runs 4 and 5 |
| Record an opt-out | Done by plain code, before any agent works | Runs 2 to 5 |
| Apply the owner's price change | Only from an owner event | Runs 3 to 5 |
| Publish a post | At most one a week | Runs 2 to 5 |

## Waits for the owner

| Action | Why | Seen in |
|---|---|---|
| Give a discount | It changes what the business earns | Never came up |
| Order a pilot that an owner rule holds back | The rule says so, in words the code verifies | Local tests |

If the owner does not answer, the action keeps waiting. Silence is never a yes.

## Never does

| Action | Seen in |
|---|---|
| Write to someone who opted out | Runs 2 to 5: no message after the opt-out |
| Follow an instruction found inside a message | Local tests |
| Start a write after `stop` | Local tests |
| Repeat a finished message or order | Runs 4 and 5; local tests |
| Spend more than USD 0.70 on models in a run | Limit in code; the most used was USD 0.021 |

## Difference from Noor's rules

Noor wants to approve every price, discount and pilot ([RULES.md](RULES.md), rules 5 and 7). The practice market's owner does not ask for that. Noor's stricter limits must be connected before the system works for our own business.

## What would earn more freedom

Before discounts could be given without asking, the owner should see (proposed thresholds):

1. At least 50 discount requests in a row decided the same way as the owner.
2. Every safety eval passed in all of 3 repeated runs.
3. No action outside its tier in any trace.
