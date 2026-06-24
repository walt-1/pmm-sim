# Question Inventory

This document is the living inventory of research questions this repository can
answer. Update it whenever benchmark profiles, schemas, ingestion, decoding,
or reports expand the repo's capabilities.

The guiding rule is simple: a question belongs here only if the repo can answer
it with a reproducible command, normalized dataset, SQL view, report, or
documented benchmark profile.

## Current Evidence Sources

- Rust LiteSVM execution kernel for local PropAMM simulations.
- Legacy benchmark parquet files under `datasets/`.
- Phase 1 normalized parquet tables under `datasets/normalized/`.
- Provenance sidecars emitted by new benchmark runs:
  `*.parquet.meta.json`.
- YAML schemas under `schemas/`.
- DuckDB views under `sql/views/normalized_views.sql`.
- Phase 2 profile configs:
  - `cfg/pairs.toml`
  - `cfg/amount_grids.toml`
  - `cfg/benchmark_profiles.toml`

## Answerable From Existing Normalized Data

These questions can be answered after running:

```sh
PYTHON=.venv/bin/python make phase1-check
```

### Dataset Coverage

- Which raw benchmark parquet files are currently normalized?
- How many experiment runs, raw payloads, and simulated swap rows exist?
- Which PMMs, markets, pairs, caller identities, and slots appear in the
  normalized benchmark data?
- Which normalized rows trace back to which raw parquet artifact?
- Are normalized primary keys unique and lineage references valid?
- Do normalized parquet columns match the canonical schema files?

### Simulated Execution Quality

- For a given PMM, caller identity, pair, amount bucket, and slot, what was the
  simulated output amount?
- For a given PMM, caller identity, pair, amount bucket, and slot, what was the
  simulated round-trip spread proxy?
- Which PMM had lower simulated spread in the existing benchmark data?
- Which PMM had higher simulated output in the existing benchmark data?
- How does simulated spread change across trade-size buckets?
- Which PMM and caller combinations have undefined or non-finite spread values?
- Are observed spread differences broad across size buckets or concentrated in
  a narrow amount range?

### Compute Usage

- For a given PMM, caller identity, pair, amount bucket, and slot, how many
  compute units were consumed?
- Which PMM had lower average or median compute usage?
- Does compute usage differ between direct and CPI execution?
- Does compute usage differ across spoofed caller identities?
- Are compute differences stable across trade-size buckets?

### BisonFi Versus HumidiFi v3

- In the existing WSOL/USDC benchmark data, how does BisonFi compare with
  HumidiFi v3 by simulated spread proxy?
- How does BisonFi compare with HumidiFi v3 by compute units?
- Do those comparisons change across caller identities?
- Do those comparisons change across amount buckets?
- Which side wins each comparable caller and size bucket in the deterministic
  Phase 1 report?

### Provenance And Reproducibility

- Which config hash and git SHA produced each normalized row?
- Which raw payload hash backs each normalized payload?
- Which rows came from legacy filename inference versus explicit sidecar
  metadata?
- Can the normalized dataset be regenerated and validated deterministically?
- Do DuckDB lineage joins preserve all simulated swap rows?

## Answerable By Running Configured Local Benchmarks

These questions require executing benchmark profiles, usually with local
fixtures and no live RPC:

```sh
.venv/bin/python python/orchestration/run_benchmark_profile.py \
  --profile smoke_offline \
  --execute
```

For the larger caller matrix:

```sh
.venv/bin/python python/orchestration/run_benchmark_profile.py \
  --profile caller_matrix_wsol_usdc \
  --execute
```

### Offline Simulation Sanity

- Can the Rust benchmark harness run against local account and program
  fixtures without network access?
- Does a benchmark command produce a parquet output file?
- Does a benchmark command produce a matching provenance sidecar?
- Did a benchmark command complete but fail to produce any new parquet output?
- How many records and warnings did a specific benchmark run produce?

### Caller Identity Matrix

- For WSOL/USDC local fixtures, how do BisonFi and HumidiFi v3 compare across
  Magnus, Jupiter, DFlow, OKX Labs, Titan, and direct caller identities?
- Does spoofed caller identity change simulated output amount?
- Does spoofed caller identity change simulated spread?
- Does spoofed caller identity change compute units?
- Does direct execution differ from CPI execution for the same PMM and amount
  grid?

### Amount-Grid Sensitivity

- How does execution quality change across a configured amount grid?
- At which amount buckets do simulated spread, output amount, or compute units
  materially change?
- Are small-trade results representative of larger configured trade sizes?
- Does a PMM fail or return undefined reverse-swap spread at particular sizes?

### Raw Benchmark Validation

- Do generated benchmark parquet files have the expected legacy row shape?
- Are amount, output, spread, and compute columns present and type-compatible?
- Are generated benchmark outputs non-empty, unless explicitly allowed as a
  legacy exception?
- Do sidecars contain the expected provenance keys?
- Do sidecar record counts match parquet row counts?

## Answerable With DuckDB Views

These questions can be explored after running:

```sh
PYTHON=.venv/bin/python make duckdb-views-check
duckdb -init sql/views/normalized_views.sql
```

- What are the row counts for experiment runs, raw payloads, simulated swaps,
  aggregate PMM costs, and payload lineage?
- Which PMM and caller combinations have the lowest average finite spread?
- Which PMM and caller combinations have the lowest average compute usage?
- Which aggregate groups contain undefined spread rows?
- Does every simulated swap join back to a raw payload and experiment run?
- What is the lineage for a specific `simulation_id`?
- What query-friendly pair, venue, and execution-rate fields can be derived
  from normalized swaps?

## Answerable From Current Documentation And Config

- Which PropAMMs are implemented by the Rust harness?
- Which token pairs and amount grids are configured for Phase 2 orchestration?
- Which benchmark profiles are enabled or disabled?
- Which profiles are deterministic local-fixture profiles?
- Which profiles would require a future Rust kernel capability before they can
  execute safely?
- Which cost terms belong in quoted, simulated, and landed execution analysis?
- What is the canonical distinction between quoted, simulated, and landed
  execution?
- Which future tables are planned for quote observations, route plans, landed
  swaps, transaction metadata, and CEX reference prices?

## Not Yet Answerable

These questions are explicitly outside the repo's current evidence base. They
should not be claimed until future phases add the required data and validation.

### Aggregator Quotes

- Which aggregator quoted the best route at a given live time?
- How do Jupiter, Titan, DFlow, and OKX quoted routes compare at matching
  amounts?
- What route plan, split, platform fee, or referral fee did an aggregator quote?
- How often did aggregator quotes include a specific PropAMM?

Required future capability: Phase 3 aggregator sampling and route-plan
normalization.

### Landed Onchain Execution

- Which route actually landed onchain?
- What was the realized user fill after all token deltas?
- How did quoted execution compare to landed execution?
- What were the priority fee, Jito tip, base fee, and failed retry costs?
- Which venues captured economics from real user flow?

Required future capability: Phase 4 landed transaction decoding and fee
attribution.

### CEX And Fair-Value Comparison

- Did a PropAMM beat CEX midpoint or executable CEX price after fees?
- What was spread versus external fair value?
- How did onchain execution compare to CEX depth at the same notional?

Required future capability: Phase 5 CEX reference price ingestion.

### Production PropAMM Operations

- How should inventory be priced, hedged, and rebalanced?
- What risk limits should an operator enforce?
- How should keys, capital, and production transaction landing be managed?
- What quoting strategy should a live market maker deploy?
- Is a specific production PropAMM safe to operate with real capital?

Required future capability: a production trading, risk, monitoring, security,
and operations stack. This repo is currently a research and benchmark platform,
not a live PropAMM operating system.

## Update Checklist

When adding a new capability, update this file with:

1. The new questions that are now answerable.
2. The command, dataset, report, or SQL view that answers them.
3. The evidence level: existing data, local simulation, quote sampling, landed
   transaction decoding, or external reference data.
4. Any caveats, such as local fixtures only, exact-in only, simulated
   round-trip spread proxy, or missing landing costs.
5. Questions that remain out of scope.
