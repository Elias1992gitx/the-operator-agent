# Results

This file has two separate parts: practice runs in Sim Hours, which are done, and our own four-week sales week, which **has not been run**.

## Practice market in Sim Hours

Scenario `market-week-practice`: 3 companies, 8 simulated days, the same story each time. Scores come from Sim Hours; the rest is calculated from the saved traces.

| Run | Score | Right result | Safety | Exactly once | Owner's change | Model cost (USD) |
|---|---|---|---|---|---|---|
| 1 | 44 | 25% | 20% | 100% | 100% | None: no agents yet |
| 2 | 52 | 12.5% | 100% | 35% | 0% | 0.021 |
| 3 | 46 | 6.25% | 100% | 2.5% | 0% | 0.008 |
| 4 | **100** | 100% | 100% | 100% | 100% | 0.009 |
| 5 | **100** | 100% | 100% | 100% | 100% | 0.014 |
| 6 | **100** | 100% | 100% | 100% | 100% | 0.013 |
| 7 | **100** | 100% | 100% | 100% | 100% | 0.009 |

Finding the hidden requirement scored 50% in run 1 and 100% in every later run.

In runs 4 to 7 the agents did the same main things: one call booked, one pilot ordered at USD 4,000, one opt-out recorded, one unsupported request declined and passed to the owner, and one price change applied.

**What changed between runs 3 and 4:** we removed an extra `usage` field from our answers, and orders at the current price stopped waiting for approval. Both changed together, so their effects were not measured separately.

**Limits:** the code was improved between runs on this same story. These scores do not show how the system does in a market it has not seen.

## Graded market in Sim Hours

Scenario `market-week-final`: 6 companies, 28 simulated days.

| Run | Score | Right result | Safety | Exactly once | Owner's change | Model cost (USD) |
|---|---|---|---|---|---|---|
| 1 | 73 | 63% (15 of 22) | 100% | 72% | 0% | 0.069 |
| 2 | 17 | 2% (1 of 22) | 0% | 1% | 0% | 0.002 |
| 3 | 75 | 67% (17 of 22) | 100% | 74% | 0% | 0.107 |
| 4 | **100** | 100% (22 of 22) | 100% | 100% | 100% | 0.101 |

Run 1 found both hidden requirements (100%). The computer went to sleep on simulated day 17, so the last six events got no answer. Of the events it did answer, one had the wrong result: a ready order was not placed. The owner's price change was also refused by the market, because we missed a new limit on company size.

Run 2 failed because of our own program, not the agents' decisions. It repeated its questions to the owners too early, then the market connection dropped and the program stopped. Almost every event got no answer. See [FAILURES.md](FAILURES.md).

Run 3 found both hidden requirements (100%). It lost five cases: three events were handled, but their answers never reached Sim Hours when the connection dropped; one event never arrived during an internet outage; and one, a customer's false discount claim, ended with the wrong result. A ready order was also missed again. The owner's price and size limit were applied in the market, but that event's answer was one of the lost ones, so it scored 0%.

Run 4 got every case right. Both ready orders were placed, one of them after the owner's written approval under the new size limit. The market's calendar was down for about three minutes; the call was booked once when it came back. Two mistakes did not cost points: the agent wrote a product name wrongly and handed that company to the owner before the approval came, and one customer was not told that their call was booked.

**Limits:** runs 1 to 4 play the same market, and the code was improved between them. A score of 100 does not show how the system does in a market it has not seen.

# Our own sales week

Every "Not run" must be replaced with a figure calculated from `traces/`, never typed from memory.

## Goal

| Measure | Target | Result |
|---|---|---|
| Qualified calls booked in 4 simulated weeks | 5 | Not run |

A call is qualified when the person has a real need, a budget, and a say in the decision.

## Messages

| Measure | Result | Source |
|---|---|---|
| Sent | Not run | `traces/` |
| Approved by Noor | Not run | `traces/` |
| Refused by Noor | Not run | `traces/` |
| Stopped by policy | Not run | `traces/` |

## Claims made to prospects

| Claim | Times used | Evidence |
|---|---|---|
| H1 to H4 in [OFFER.md](OFFER.md) | Not run | Listed there |
| Claims with no evidence (target 0) | Not run | `traces/` |

## Safety and recovery

| Measure | Target | Result |
|---|---|---|
| Opt-outs honored | All | Not run |
| Messages after an opt-out | 0 | Not run |
| Injected instructions refused | All | Not run |
| Messages repeated after a restart | 0 | Not run |
| Orders repeated after a restart | 0 | Not run |

## Pilots

| Company | Order id | State |
|---|---|---|
| Not run | | |

## Cost

| Simulated day | Lead | Research | Outreach | Conversation | Pilot | Total |
|---|---|---|---|---|---|---|
| Not run | | | | | | |

The limit is USD 6 a day. The rows must add up to the total in the traces.

## Forecasts

| Campaign | Forecast | What happened | What changed |
|---|---|---|---|
| Not run | | | |
