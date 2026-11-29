# Contributing

Thanks for helping improve RiskOpt. Please keep changes small, typed and testable.

## Setup

```bash
make install
make test
make lint
```

## Ground rules

- Python 3.11, Pydantic v2 schemas at every boundary, type hints on every function.
- `app/core/` stays pure: no FastAPI, SQLModel or database imports.
- No numeric assumptions in Python — add them to `data/priors.yaml` with `source`,
  `confidence` and `min/mode/max`.
- Never emit a single-point rupee figure; use `DistributionSummary`
  (`mean, p10, p50, p90, p95, p99`).
- All randomness flows through `app.core.rng.get_rng(seed)` for determinism.
- Write tests alongside code. `pytest -q`, `ruff check .` and `mypy app` must be green.

## Workflow

1. Check `tasks.md` for the active sprint task.
2. Create a branch, implement the task with its tests.
3. Run `make test && make lint && make seed`.
4. Open a pull request describing the change and the verified commands.

See `docs/decisions.md` for architectural decisions and `plan.md` for sprint scope.
