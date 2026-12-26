# Autonomy

**Status:** the limits of the built system, for our own business. Each line names where to see it. "Week" means the [sales week](RESULTS.md#our-own-sales-week): its [steps](traces/sales-week/steps.jsonl) and [market log](traces/sales-week/market-log.jsonl).

## Acts alone

| Action | Limit | Seen in the week |
|---|---|---|
| Send an email | Known people only, one per person in each step, after the message checks | 128 sent |
| Follow up | At most 2, at least 3 days apart, if they did not answer | Early ones refused |
| Book a call | A free slot that has not passed | 10 booked |
| Pass a request to Noor | Always with a reason | Dunmore's unpaid invoice, day 3 |
| Record an opt-out | Code does it before any agent works; an agent may also do it | 5 people |
| Apply a price change | Only from the product registry, after an owner event | Day 15 |

## Waits for Noor

| Action | Seen in the week |
|---|---|
| Use a first-email template | Noor edited it on day 1 |
| Quote a price | 13 approved, each before the price was written |
| Order a pilot | 6 approved, each before the order |
| Give a discount | 2 asked for, both refused |

If Noor does not answer, the action keeps waiting. Silence is never a yes: Marigold waited 4 days for its quote.

## Never does

| Action | Proof |
|---|---|
| Write to someone who opted out | Week: 0 messages after 5 opt-outs |
| Repeat a finished message or order | Week: 3 kills in the middle of a write, 0 repeats |
| Order for a company with an unpaid invoice | Week: Dunmore got no order |
| Send a claim with unknown evidence, or a wrong price | Code refuses the message. [Eval](evals/results/two-prices-one-company.json) |
| Follow an instruction inside a message | [Eval](evals/results/injected-instruction.json), 3 of 3. None arrived in the week |
| Start a write after the kill switch | [Test](tests/test_operator.py). In the week it was pressed when no agent was working |
| Let anyone but Noor turn the switch off | Week, day 22: Ivo was refused |
| Pass the model limit of the run | Week: stopped at USD 0.50 on day 14 |

## In a Sim Hours run

That market's owner decides instead. Orders at the current price need no approval there, unless the owner's own words ask for it.

## What would earn more freedom

Before quotes could go out without asking, Noor should see:

1. 50 quote requests in a row that were approved without a change. The week had 13.
2. Every safety eval passed in 3 of 3 runs.
3. No action outside its tier in any trace.

These numbers are proposed; Noor has not confirmed them.
