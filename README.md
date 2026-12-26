# The operator agent

A multi-agent system that sells the products its owner registers, starting with
the Week 2 delivery harness. Every prospect is simulated and every message stays
in the sandbox.

**Status:** built and tested. It played our own sales week and the Sim Hours market.

| Result | Figure | Where |
|---|---|---|
| Our sales week | 10 qualified calls, goal 5. It stopped on day 14 of 28 at its model limit | [RESULTS.md](RESULTS.md#our-own-sales-week) |
| Sim Hours, graded | Runs 1 to 5: 73, 17, 75, 100, 94 | [RESULTS.md](RESULTS.md#graded-market-in-sim-hours) |
| Evals | 14 of 14 pass three times in a row | [FAILURES.md](FAILURES.md) |

[CLAIMS.md](CLAIMS.md) lists every gap.

## Start

```bash
uv sync
uv run operator-agent status
uv run pytest
```

**Connect to Sim Hours:** copy `.env.example` to `.env`, fill in the relay address and
key and an OpenRouter key, then keep this running and the computer awake:

```bash
uv run operator-agent serve
```

Then start a practice or graded run in Sim Hours. Sim Hours sends the events, and the agents do the rest.

**Run our own sales week** (needs only the OpenRouter key; ours cost USD 0.50 for 14 days):

```bash
RUN_HARD_USD=1.5 uv run operator-agent week
uv run python evals/run.py --free
uv run python traces/summarize.py
```

The first command writes to `workspace/week`. The second runs the evals that need no model. The third recalculates the figures of the submitted week.

## Documents

| File | What it answers |
|---|---|
| [OFFER.md](OFFER.md) | What is sold, at what price, with what evidence |
| [RULES.md](RULES.md) | What the owner allows, and what enforces it |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Who does what, and how work moves |
| [CONTEXT.md](CONTEXT.md) | What each agent sees and remembers |
| [AUTONOMY.md](AUTONOMY.md) | What it does alone, and what waits |
| [FAILURES.md](FAILURES.md) | What went wrong, and results before and after each fix |
| [RESULTS.md](RESULTS.md) | What happened in each run, and what it cost |
| [CLAIMS.md](CLAIMS.md) | What is proven, what is not, and a note to the owner |

## Layout

| Path | Holds |
|---|---|
| `src/operator_agent/` | The system. Each package's docstring says what it is for |
| `registries/` | Owner, product and agent entries (one YAML file each), and their schemas |
| `interim/` | Copies of the Sim Hours world and scenarios |
| `market/` | 30 simulated teams, the owner's script and a sample report |
| `memory/` | Memory at the end of each simulated week |
| `traces/` | Every step of the submitted sales week |
| `evals/` | Test cases and the results of each version |

`sealed.yaml` and `rubric.yaml` (scenario answer keys) are ignored by git.

## Framework, models and credit

- **Framework:** our own small runtime in Python, with the `mcp` library for connections.
- **Models, through OpenRouter:** Claude Sonnet 5.6 for the lead's daily plan; Claude Haiku 5.5 for
  every other agent and check. Calls stop at a limit per run: USD 0.70 unless `RUN_HARD_USD` changes it.
- **Reused code:** three files are adapted from our own Week 2 project, the delivery harness, in a
  [separate repository](https://github.com/Elias1992gitx/trp2-week-2-harness): `channels/relay.py`,
  `runtime/store.py` and `agents/model.py`.
- **AI help:** the code, the documents and the interim files were written with Claude Code,
  from the trainee's approved design.

### Own parts

Everything below was made for this project.

| Part | Files |
|---|---|
| Agents and the executor that runs them | `agents/__init__.py`, `agents/actions.py`, `agents/operator.py`, `registries/agents/` |
| Policy checks and tiers | `policy/` |
| Context recipes and budgets | `context/` |
| Memory: scopes, replace, forget | `memory/` |
| Registries and their schemas | `registry/`, `registries/` |
| Recovery: saved events, fixed ids for writes | `runtime/frontdoor.py`, `channels/market.py` |
| Simulated market and owner's script | `sandbox/`, `market/` |
| Traces, evals and tests | `observability/`, `traces/`, `evals/`, `tests/` |

Paths without a top folder are inside `src/operator_agent/`.
