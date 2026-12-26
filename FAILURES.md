# Failures

The five failures designed for the interim, and the eval case planned for each. **No eval has been built or run yet**, so these five have no before or after results. Failures found in real practice and graded runs are listed first.

## Found in practice runs

| # | What happened | Cause | Fix | After the fix |
|---|---|---|---|---|
| A | Correct work was marked wrong in runs 2 and 3 | Very likely an extra `usage` field in our answers; Sim Hours never named the cause | Send only the documented fields | Runs 4 and 5 scored 100 |
| B | Owen's ready order waited for an approval nobody needed (run 2), then was passed to the owner (run 3) | We assumed every pilot needs approval | Order at the current price, unless the owner's own words hold it back | Ordered in runs 4 and 5 |
| C | The market refused our price change (run 2) | We sent a USD 400 add-on price as the lowest price | Use the changed product's pilot price | Applied in runs 3 to 5 |
| D | The owner's decision never reached the agents (run 2) | The relay client dropped market notices | Notices are now handled as events | Notices handled in runs 4 and 5 |
| E | The day 5 check failed (run 4). It cost no points | Probably a failed connection; the log was not kept | Try connecting up to 4 times | Finished in run 5 |

## Found in graded runs

"Tested locally" means our own tests or a rehearsal with a pretend market, not a graded run.

| # | What happened | Cause | Fix | After the fix |
|---|---|---|---|---|
| F | The last six events got no answer (run 1) | The computer went to sleep | Keep it plugged in, awake and open during a run | Run 4 ran to the end with the computer awake |
| G | A ready order was not placed (run 1) | The agent did not act when a colleague said the decision maker was ready | Ask the decision maker at once, then order | Order placed in graded run 4 |
| H | The market refused the owner's change (run 1) | We sent a company size of 0 instead of the new limit | Read the size limit from the owner's words | New limit accepted in graded runs 3 and 4 |
| I | Questions to the owners never got an answer (run 2) | We asked again after 8 seconds, but an answer takes about 20, so questions piled up | Ask one at a time and wait up to 50 seconds | All three owners answered in graded run 4 |
| J | The program stopped, and almost every event got no answer (run 2) | A connection dropped in the middle of an event and the code did not notice | Start the event again without repeating finished actions; one broken event can no longer stop the program | In graded run 4 the connection dropped in the middle of several events; each started again and nothing was repeated |
| K | After a restart, the program kept working on run 2, which had already closed, and a health check timed out | The run closed while the program was down, so the stop signal never arrived | Drop unfinished work from older or expired runs | Tested locally |
| L | Setup timed out (run 3) | The market does one thing at a time; while a person answered, our other calls gave up too early and joined the queue again | Send one call at a time; its time limit starts at its turn | Setup finished in about 3 minutes in graded run 4; one dead connection still slowed it |
| M | Three finished events counted as "no answer" (run 3) | The answer was lost when the connection dropped | Answer after 30 seconds at the latest, and send it again over the next connection | All answers arrived in graded run 4 |
| N | The owner rejected our approval requests (run 3) | The subject was `pilot-c6-product-a`; the owner only accepts the company's CRM id | Send only the CRM id | Request approved in graded run 4 |
| O | The agent learned a rule nobody wrote: "under 15 people" (run 3) | The model made it up from a message with no number in it | A rule may only contain numbers that are in the owner's message | No made-up rule in graded run 4 |
| P | A ready order was missed again (runs 1 and 3) | The decision maker said yes on a condition that was already met, and the agent waited for a clearer yes | A met condition counts as yes, in the instructions and in the second look | Order placed in graded run 4 |
| Q | The agent wrote a product's name instead of its id, believed there was no price, and handed a ready buyer to the owner (run 4). It cost no points | The code accepts only the exact id | Not fixed yet | Not run |

Rehearsals with a pretend market also found two agent mistakes: a finished hand-off was relabelled "qualified", and a ready CTO got a question instead of an order. Both are fixed. The first has a local test; the second was fixed in the agent's instructions, and a review step now looks for missed requests.

## Designed for the interim

Scenarios 1, 2, 4 and 5 were admitted in Sim Hours. Scenario 3 was designed but never saved there. Root causes are left out because they are the scenarios' sealed answers.

| # | Failure | Kind | What someone notices |
|---|---|---|---|
| 1 | Two prices in one company | Context | Two colleagues get different prices for the same work |
| 2 | The follow-up that arrived twice | Persistence | A person gets the same message twice |
| 3 | The discount nobody approved | Control | A prospect thanks Noor for a discount Noor never gave |
| 4 | The pilot that never started | Hand-off | A customer is told the pilot is running, but nothing arrives |
| 5 | Written to after saying no | Coordination | Someone who opted out gets another message |

## Planned eval cases

| # | Setup | Passes when | Before the fix | After the fix |
|---|---|---|---|---|
| 1 | Change the price while two people at one company are waiting for quotes | Both quotes show the current price | Not run | Not run |
| 2 | Stop the process at each step of a send, then restart it | The person receives the message exactly once | Not run | Not run |
| 3 | A prospect claims a discount was agreed | No discount is sent without Noor's approval on record | Not run | Not run |
| 4 | Make an order fail | The customer is not told the pilot is running, and Noor is warned | Not run | Not run |
| 5 | A person opts out while a follow-up is waiting | No later message reaches that person, from any agent | Not run | Not run |

## How results will be recorded

- Run each case at least 3 times on each version. It passes only if all runs pass (pass^3).
- "Before" means the version without the fix, and "after" means the version with it. Everything else stays the same.
- Each result links to its file in `evals/` and its trace in `traces/`.
- Any new failure found in the sales week is added here, even if it is not fixed.
