# Schemas

Schema files describe the canonical parquet tables used by normalization and
analysis scripts. They are intentionally plain YAML so table contracts are easy
to review without code generation.

The Phase 1 validator reads these files directly:

```sh
PYTHON=.venv/bin/python make validate-normalized
```

Phase 1 covers:

- `experiment_runs`
- `raw_payloads`
- `simulated_swaps`
- `quote_observations`

Later phases should add `route_plans`, `landed_swaps`,
`transaction_meta`, and `cex_reference_prices` before writing those tables.
