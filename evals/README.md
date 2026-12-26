# Evals

Each case runs three times on two versions and passes only if every run passes (pass^3).

- **After** is the system as it is.
- **Before** is the same code with only that case's protection switched off, so nothing else differs. It is not an old release.

| File | Holds |
|---|---|
| `cases.yaml` | Each case: where it came from, and what must happen |
| `run.py` | Sets up a small market for each case, plays it, and checks what really reached the market |
| `results/` | One file per case, with every run |
| `traces/` | Every step of the last runs of each case |
| `compare.py` | One agent against the team of agents |

```bash
uv run python evals/run.py --free              # the four cases that use no model
uv run python evals/run.py --case forget-me    # one case
uv run python evals/run.py                     # all of them; needs an OpenRouter key
```

The checks read the market's own log with plain code. No model judges a result.
Every agent uses the small model here, also the lead, to keep repeated runs cheap.
