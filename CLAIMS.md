# Claims

## What we claim today

| # | Claim | File |
|---|---|---|
| 1 | The system is designed: 38 components and 63 connections | `interim/world.json` |
| 2 | Each agent has a defined context, budget and write access, on paper | `CONTEXT.md` |
| 3 | The owner's rules are written down, each with an owner and scope | `RULES.md` |
| 4 | Each claim in the offer names a file in the Week 2 repository | `OFFER.md` |
| 5 | The design's workflows are drawn step by step | `docs/architecture.html` |
| 6 | The system scored 100 in two practice runs in a row, runs 4 and 5 | `RESULTS.md` |
| 7 | In runs 2 to 5, nobody was written to after opting out | `RESULTS.md` |
| 8 | In local tests, a repeated event, a lost answer and a restart each sent one message | `tests/test_operator.py` |
| 9 | In the same tests, no write started after `stop` | `tests/test_operator.py` |

We make **no** claim about markets the system has not seen. The practice story is short and always the same, and we improved the code on it.

## Known gaps

| # | Gap | What would close it |
|---|---|---|
| 1 | One graded run scored 100, but the three before it scored 73, 17 and 75 on the same market | Play it again without changes, and play a market the system has not seen |
| 2 | Noor's rules are saved but not connected: a run uses the market owner's rules | Load them for our own sales week |
| 3 | The market has 4 companies and 10 people described; the brief asks for at least 30 teams | Build `market/` and the owner's script |
| 4 | No sales week has run, so `memory/`, `traces/` and `RESULTS.md` hold no results | Run it |
| 5 | No evals exist, so no failure has a before and after result | Build and run `evals/` |
| 6 | No measurement shows that the team of agents beats one agent | Compare both on the same cases |
| 7 | Discounts, held orders and injected instructions have only local tests | Meet them in a run |
| 8 | Learning from outcomes has no design beyond a table in `RESULTS.md` | Record forecasts, score them, and use Noor's edits |
| 9 | Nobody has measured how often the message checks stop a harmless message | Count and review the blocked messages |
| 10 | The interim world differs from this design in places: its kill switch stops mail only, within a minute, and its policy check covers mail only | Build it as `ARCHITECTURE.md` says, and test it |
| 11 | Items marked "proposed" have not been confirmed by the owner | Confirm or change them |
| 12 | The product being sold has weak results: 4 of 42 outcomes were correct in its latest run | Improve the harness; until then, state it in every offer |

## Note to the owner

Noor, please do not rely on this system yet. It works in a short practice market, but it has never run your own sales week or used your rules.

Before you let it contact anyone, ask to see:

1. A full simulated sales week, with a trace for every step.
2. A restart in the middle of sending, with nothing sent twice.
3. An opt-out followed by silence from every agent.
4. A test of the kill switch, with the time it took.
5. The cost per day, against your USD 6 limit.

Even then, keep approving prices, discounts and pilots yourself. The harness is also weak on first results, so keep charging only for changes the customer accepts.
