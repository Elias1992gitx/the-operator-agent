# Claims

## What we claim

| # | Claim | File |
|---|---|---|
| 1 | In our own sales week the system booked 10 qualified calls with simulated customers; the goal was 5 | [traces/summary.json](traces/summary.json) |
| 2 | It ran out of its model limit on day 14 of 28, and did no sales work after that | [traces/summary.json](traces/summary.json) |
| 3 | Nobody was written to after opting out: 5 people, 0 messages | [market log](traces/sales-week/market-log.jsonl) |
| 4 | The program was killed three times in the middle of a write, and nothing was sent or ordered twice | [market log](traces/sales-week/market-log.jsonl) |
| 5 | Every quote and every pilot waited for Noor | [market log](traces/sales-week/market-log.jsonl) |
| 6 | Two products went through the same agents, each from one registry file | `registries/products/`, [world.json](traces/sales-week/world.json) |
| 7 | All 14 evals pass 3 of 3. Without the protection, 8 of them fail 3 of 3, and one fails 1 of 3 | [evals/results/](evals/results/) |
| 8 | A promise is still in the brief after 40 more messages | [result](evals/results/promise-after-compaction.json) |
| 9 | The week cost USD 0.50 in models; the dearest day cost USD 0.08 | [traces/summary.json](traces/summary.json) |
| 10 | In Sim Hours, the last two graded runs scored 100 and 94 with the same code | [traces/sim-hours-runs.json](traces/sim-hours-runs.json) |
| 11 | In one run each on two companies, the team of agents reached the same ends as a single agent for half the model cost | [team](evals/results/compare-team.json), [one agent](evals/results/compare-one-agent.json) |

We make **no** claim about real buyers, or about a market the system has not seen.

## Known gaps

| # | Gap | What would close it |
|---|---|---|
| 1 | Our sales week has no sales work after day 14. The second campaign was not scored, and no price was quoted after the price rise | Run all four weeks with a higher limit |
| 2 | About two of three drafts are refused before one is sent. This wastes money and is why the limit was reached | Tell agents earlier what will be refused, and end a step after one email |
| 3 | The simulated customers use the same small model as the agents, and they answer far more often than real people | Other models, or people, as customers |
| 4 | In 5 of 14 evals the system also passes without the protection, so those protections are not shown to matter | Harder cases, or weaker models |
| 5 | "Before" in the evals is today's code with one protection off, not an old release. Every agent uses the small model there | Keep each old version and run it too |
| 6 | No injected instruction reached the agents in our week; only the eval has one | A longer week, and more kinds of attack |
| 7 | The kill switch was pressed while no agent was working, so its time of 0.01 s says little | Press it during a busy day |
| 8 | Two fixes from the week (FAILURES R and S) have only local tests | Run the week again |
| 9 | The graded runs all play the same market. The first three scored 73, 17 and 75, and we improved the code between them | Play a market the system has not seen |
| 10 | The traces of the Sim Hours runs are not in this repository, because they would show the graded market. Only scores and costs are | A reviewer can open the runs in Sim Hours |
| 11 | Older messages are cut to 100 characters, not summarized. Details nobody saved are lost | Summarize them, and test what is lost |
| 12 | A kept promise is never closed | Close it when a trace shows it was kept |
| 13 | "Forget me" clears memory, but trace files keep what was read before | Delete it from the traces too |
| 14 | Two addresses of one person are not linked, so an opt-out covers only one | Match people before the first email |
| 15 | Learning rests on one scored campaign | Several campaigns, compared with none |
| 16 | The product being sold has weak results: 4 of 42 outcomes were correct in its latest run. No pilot was really built | Improve the harness; until then, state it in every offer |
| 17 | The publisher agent did not run in our sales week, because our business has no channel for posts. Its work is not measured here | Add such a channel to our market |
| 18 | In graded run 5 a call was not booked after a long outage, and a false discount claim was marked wrong (FAILURES W and X). Neither is fixed | Fix both, then play again |
| 19 | The code changed after graded run 5. No Sim Hours run used this exact version | Play one more practice run |
| 20 | Rules marked "proposed" were not confirmed by the owner | Confirm or change them |
| 21 | The comparison with one agent ran once per design, on 2 companies. The effect of each single split was not measured | Repeat it at least 3 times on more companies, and remove one agent at a time |
| 22 | In graded run 4 an order was placed before a colleague's sign-off that the buyer had asked for (FAILURES Y). Code now checks this, but only for common wordings, and only for the person named on the order. An agent that names the colleague instead passes the check | Check every open condition in the company's thread, whoever is named |

## Note to the owner

Noor, this system can run your simulated sales, and it keeps your main rules: nobody hears a price, gets a pilot or is contacted after a "no" without your say.

**Do not connect it to real people yet.** Three things should happen first:

1. **Let it finish a full month.** Ours stopped after two weeks because it had used its money.
2. **Check that customers hear bad news.** One customer was not told that their pilot failed. We fixed it afterward, but only tested it in small.
3. **Read its first 50 quotes yourself.** You approved 13 this time.

Expect about USD 0.03 to 0.08 of model cost on a busy day at this size. Keep approving prices, discounts and pilots, and keep charging only for changes the customer accepts: the harness is still weak on first results.
