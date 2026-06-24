# Benchmark Profiles

Phase 2 keeps the Rust benchmark harness as the execution kernel and adds
repeatable orchestration around it.

## Config Files

- `cfg/pairs.toml`: canonical token pairs and PMMs that can serve each pair.
- `cfg/amount_grids.toml`: human-unit amount grids keyed by input token.
- `cfg/benchmark_profiles.toml`: executable benchmark profiles combining
  pairs, PMMs, amount grids, caller identities, and account snapshots.

The first account snapshot is `local-fixtures`, which points at the committed
`cfg/accounts` and `cfg/programs` directories. Additional snapshots can be added
later by pointing to different fixture directories; the runner does not require
Rust changes for that.

## Planning A Sweep

Dry-run the smoke profile:

```sh
PYTHON=.venv/bin/python make benchmark-profile-plan
```

Dry-run a specific profile:

```sh
.venv/bin/python python/orchestration/run_benchmark_profile.py --profile caller_matrix_wsol_usdc
```

Execute a profile only when you intentionally want to generate benchmark
outputs:

```sh
.venv/bin/python python/orchestration/run_benchmark_profile.py --profile smoke_offline --execute
```

Generated benchmark parquet and `*.parquet.meta.json` sidecars are ignored by
default. Normalize and validate them with:

```sh
.venv/bin/python python/normalization/normalize_benchmarks.py \
  --input datasets/raw/benchmarks \
  --output datasets/normalized/profile_smoke \
  --setup cfg/setup.toml
.venv/bin/python python/validation/validate_normalized.py \
  --input datasets/normalized/profile_smoke \
  --schemas schemas
```

`make phase1-check` continues to normalize the committed top-level legacy
benchmark parquet files.

## Swap Modes

Profile config supports `swap_modes`, but Phase 2 only executes `exact-in`
profiles. `exact-out` is represented as a disabled placeholder until the Rust
execution kernel exposes exact-out behavior safely.

## DuckDB Views

After running `make phase1-check`, load the SQL views with:

```sh
duckdb -init sql/views/normalized_views.sql
```

To smoke-test the view definitions and lineage joins:

```sh
make duckdb-views-check
```

Useful views:

- `simulated_swaps`
- `simulated_swaps_enriched`
- `simulated_cost_by_pmm`
- `simulated_payload_lineage`
