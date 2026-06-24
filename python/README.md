# Python Tools

The Python layer contains deterministic normalization and analysis scripts.
Install the dependencies from `requirements.txt`, then run commands through the
Makefile when possible.

```sh
PYTHON=.venv/bin/python make normalize-existing
PYTHON=.venv/bin/python make phase1-check
```

`normalization/normalize_benchmarks.py` converts legacy top-level
`datasets/*.parquet` benchmark outputs into canonical Phase 1 parquet tables in
`datasets/normalized/`.

`analysis/bisonfi_vs_humidifi_v3.py` consumes the normalized
`simulated_swaps.parquet` table and writes a deterministic report to
`datasets/reports/`.

`validation/validate_normalized.py` reads the schema files in `schemas/` and
checks generated parquet columns, dtypes, nullability, primary keys, and Phase 1
provenance links.

`orchestration/run_benchmark_profile.py` expands Phase 2 benchmark profiles into
concrete Rust benchmark commands. It dry-runs by default and only executes when
called with `--execute`.

`validation/validate_benchmark_outputs.py` validates legacy benchmark parquet
outputs and any `*.parquet.meta.json` sidecars emitted by new benchmark runs.
