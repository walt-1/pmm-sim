# Data Model

Phase 1 turns legacy benchmark parquet files into canonical, queryable tables.
The normalized tables are regenerated artifacts under `datasets/normalized/`;
the durable contracts live in `schemas/`.

## Tables

### experiment_runs

One row per legacy benchmark artifact normalized into the Phase 1 tables.

Important fields:

- `experiment_id`: stable identifier derived from source URI, payload hash,
  config hash, and git SHA.
- `run_type`: currently `legacy_benchmark_normalization`.
- `config_hash`: SHA-256 hash of `cfg/setup.toml`.
- `git_sha`: git commit used by the normalizer, with `-dirty` appended when
  local changes are present.

### raw_payloads

One row per immutable source artifact. In Phase 1, a raw payload is a legacy
top-level benchmark parquet file.

Important fields:

- `payload_id`: stable identifier derived from source URI and payload hash.
- `response_hash`: SHA-256 hash of the parquet artifact bytes.
- `payload_uri`: repo-relative path to the source artifact.

New benchmark runs also write a sidecar next to each parquet file:

```text
datasets/<slot>_<caller>_<pmm>_<market>_<time>.parquet.meta.json
```

The sidecar records benchmark provenance such as caller identity, call type,
token mints, amount range, local versus RPC account/program source, config hash,
git SHA, and warning count. The normalizer prefers sidecar metadata when it is
present and falls back to legacy filename inference for older benchmark files.

### simulated_swaps

One row per simulated swap observation produced by the legacy benchmark output.

Important fields:

- `simulation_id`: stable row identifier.
- `caller_identity`: inferred from the legacy filename, such as `direct`,
  `magnus`, `jupiter`, `dflow`, `okxlabs`, or `titan`.
- `input_mint` and `output_mint`: resolved from `cfg/setup.toml`.
- `spread_bps`: the legacy simulated round-trip spread proxy.
- `raw_payload_id`: foreign-key-style link back to `raw_payloads`.

## Validation

Run:

```sh
PYTHON=.venv/bin/python make phase1-check
```

The validator checks:

- parquet columns match the schema files in name and order
- parquet dtypes match schema dtypes
- non-null fields contain no nulls
- primary keys are unique
- `raw_payloads` and `simulated_swaps` reference known `experiment_runs`
- `simulated_swaps.raw_payload_id` references known raw payload rows
- basic semantic constraints such as positive amounts and non-empty references

## Regeneration

Run:

```sh
PYTHON=.venv/bin/python make phase1-report
```

This normalizes the existing benchmark parquet files and regenerates the
BisonFi versus HumidiFi v3 report. Generated parquet, markdown, and CSV outputs
are ignored by git unless explicitly force-added as fixtures.

## Phase 2 Profiles

Phase 2 adds profile-driven orchestration around the Rust execution kernel:

- `cfg/pairs.toml`
- `cfg/amount_grids.toml`
- `cfg/benchmark_profiles.toml`

The runner expands those config files into concrete `pmm-sim benchmark`
commands. It does not move sweep-planning logic into Rust.
