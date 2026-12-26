# The operator agent

A multi-agent system that sells the products its owner registers, starting with
the Week 2 delivery harness. Every prospect is simulated and every message stays
in the sandbox.

**Status:** the six agents, policy check, memory and recovery are built, and the system
plays the Sim Hours practice market by itself. [RESULTS.md](RESULTS.md) has the scores.
The latest graded run scored 100; the three before it scored 73, 17 and 75. [CLAIMS.md](CLAIMS.md) lists every gap.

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

**Run a market week:** with `serve` running, start a practice or graded run in Sim Hours.
Sim Hours then sends the events, and the agents do the rest.

## Documents

| File | What it answers | State |
|---|---|---|
| [OFFER.md](OFFER.md) | What is sold, at what price, with what evidence | Written |
| [RULES.md](RULES.md) | What the owner allows | Written; some rules need confirming |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Who does what, and how work moves | Current |
| [CONTEXT.md](CONTEXT.md) | What each agent sees and remembers | Current |
| [AUTONOMY.md](AUTONOMY.md) | What it does alone, and what waits | Current |
| [FAILURES.md](FAILURES.md) | What can go wrong, and how it is tested | Local tests and practice runs; no evals |
| [RESULTS.md](RESULTS.md) | What happened in each run | Practice and graded runs |
| [CLAIMS.md](CLAIMS.md) | What is proven, and what is not | Current |

## Layout

| Path | Holds |
|---|---|
| `src/operator_agent/` | The system. Each package's docstring says what it is for |
| `registries/` | Owner, product and agent entries (one YAML file each) |
| `interim/` | Copies of the Sim Hours world and scenarios |
| `market/` | Simulated prospects and the owner's script |
| `memory/` | Memory at the end of each simulated week |
| `traces/` | Every step of the submitted sales week |
| `evals/` | Test cases and the results of each version |

`sealed.yaml` and `rubric.yaml` (scenario answer keys) are ignored by git.

## Framework, models and credit

- **Framework:** our own small runtime in Python, with the `mcp` library for connections.
- **Models, through OpenRouter:** Claude Sonnet 5.6 for the lead's daily plan; Claude Haiku 5.5 for
  every other agent and check. Calls stop at USD 0.70 per run.
- **Reused code:** `channels/relay.py` and `runtime/store.py` are adapted from our own
  Week 2 project, the delivery harness, in a [separate repository](https://github.com/Elias1992gitx/trp2-week-2-harness).
- **AI help:** the code, the documents and the interim files were written with Claude Code,
  from the trainee's approved design.

## Still to do

- [x] Write the registry schemas and entries
- [x] Build the agents, policy check, memory and recovery
- [x] Play the graded market once
- [x] Improve the graded score
- [ ] Build the market (at least 30 teams) and the owner's script
- [ ] Build and run the evals
- [ ] Run the sales week, then add its results to `RESULTS.md`
