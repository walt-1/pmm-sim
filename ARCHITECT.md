# Onchain Market Structure Architecture

## Purpose

This repository should evolve from a PropAMM benchmark tool into a disciplined onchain market structure research platform.

The core question is not only which PMM quotes best at one slot. The target system should measure how flow moves across venues, routers, market makers, fees, transaction landing paths, and liquidity states over time.

The living inventory of questions that the repo can answer today is maintained
in `docs/question_inventory.md`. Update that file whenever a new capability
adds a reproducible question-answering surface.

## Current State

The current repository is strongest at local black-box simulation:

- Replay swaps against frozen Solana account state with LiteSVM.
- Compare PropAMMs by output amount, spread, and compute units.
- Test caller identity effects across direct, Magnus CPI, Jupiter, DFlow, OKX, and Titan-style paths.
- Emit parquet datasets for downstream analysis and plotting.

This is a good foundation, but it is not yet a complete market structure platform. It mostly answers:

> Given a slot, pair, size, PMM, and caller path, which venue quotes better?

The broader system should answer:

> Given real onchain flow, available routes, transaction costs, and offchain reference prices, who actually provides best execution and who captures the economics?

## Target Architecture

Keep this as a single research monorepo for now. Split components only if they become production services with different deployment and lifecycle requirements.

Treat the existing Rust benchmark harness as the execution kernel. It should remain small, deterministic, and focused on simulation. Build orchestration, normalization, schema validation, SQL views, and reports around it first. Change the core Rust code only when the needed behavior cannot be achieved cleanly through configuration, sidecar metadata, wrapper commands, or downstream normalization.

Do not start by moving the existing Rust code into a new directory layout. That creates churn before the data model is proven. The first structural change should be additive:

```text
pmm-sim/
  schemas/                # Canonical table schemas and validation rules
  python/
    normalization/        # Convert raw/current outputs into normalized parquet
    analysis/             # Deterministic reports and research scripts
  docs/
    methodology.md        # Cost formula, reference prices, and assumptions
  datasets/
    raw/                  # Immutable source artifacts
    normalized/           # Canonical parquet tables
    reports/              # Derived tables, charts, and summaries
```

Once the schema layer is stable, the target structure is:

```text
pmm-sim/
  crates/
    pmm-sim/              # Existing LiteSVM benchmark engine
    tx-decoder/           # Landed Solana transaction and inner instruction parser
    route-decoder/        # Jupiter, Titan, DFlow, OKX route attribution
    common/               # Mints, decimals, labels, schemas, shared math

  python/
    analysis/             # Research scripts, reports, regressions
    ingestion/            # CEX prices and aggregator quote sampling
    dashboard/            # Streamlit or Plotly explorer

  datasets/
    raw/                  # Immutable fetched or simulated data
    normalized/           # Canonical parquet tables
    reports/              # Derived summaries, charts, and tables

  schemas/
    experiment_runs.yaml
    raw_payloads.yaml
    quote_observations.yaml
    route_plans.yaml
    simulated_swaps.yaml
    landed_swaps.yaml
    transaction_meta.yaml
    cex_reference_prices.yaml

  cfg/
    setup.toml            # Existing PMM market config
    venues.toml           # Venue labels, router program IDs, fee metadata
    pairs.toml            # Canonical token pairs and mints
    amount_grids.toml     # Notional grids by research profile
    rpc.toml              # RPC, Geyser, and archival source config

  scripts/
    run_slot_sweep.py
    sample_aggregators.py
    ingest_cex_quotes.py
    decode_landed_swaps.py
    build_report.py

  docs/
    methodology.md
    data_model.md
    venue_notes.md
```

## Canonical Cost Model

Define the execution cost equation before expanding the system. Every report should state whether it is measuring quoted cost, simulated cost, or landed cost.

Canonical one-way all-in cost:

```text
all_in_cost_bps =
  spread_vs_reference_bps
+ price_impact_bps
+ venue_fee_bps
+ platform_fee_bps
+ referral_fee_bps
+ landing_cost_bps
+ failed_retry_cost_bps
```

Where:

- **spread_vs_reference_bps**: execution price versus chosen reference, usually CEX midpoint, CEX executable price, or oracle fair value.
- **price_impact_bps**: degradation from size, relative to infinitesimal or top-of-book execution.
- **venue_fee_bps**: explicit taker, maker, or protocol fee.
- **platform_fee_bps**: aggregator or integrator platform fee.
- **referral_fee_bps**: referral, affiliate, or wallet fee charged to the user.
- **landing_cost_bps**: Solana base fee, priority fee, and Jito tip converted into bps of notional.
- **failed_retry_cost_bps**: expected cost of failed transaction attempts and retries, also converted into bps of notional.

Always distinguish:

- One-way versus round-trip cost.
- Quoted versus simulated versus landed execution.
- User-paid cost versus LP or market-maker revenue.
- Explicit fees versus spread capture.
- CEX midpoint comparison versus CEX executable-price-after-fees comparison.

## Canonical Data Model

Every measurement should be normalized into stable tables. The minimum useful set:

### experiment_runs

One row per benchmark sweep, quote-sampling batch, decoder batch, CEX ingestion batch, or report-generation run. Every normalized table must carry `experiment_id` so rows can be traced back to the exact run that produced them.

Required fields:

- experiment_id
- run_type
- started_at_wallclock
- completed_at_wallclock
- status
- config_hash
- git_sha
- command
- parameters_uri
- notes

### raw_payloads

Immutable source artifacts. Every API response, decoded transaction JSON, account snapshot, and raw simulation output should be stored before normalization so decoder bugs can be fixed later without losing provenance.

Required fields:

- payload_id
- experiment_id
- source
- source_type
- observed_at_wallclock
- slot
- signature
- endpoint_or_method
- request_hash
- response_hash
- payload_uri
- payload_format
- compression
- config_hash
- git_sha

### quote_observations

Quotes returned by aggregators or direct venue simulations.

Required fields:

- observation_id
- experiment_id
- request_at_wallclock
- response_at_wallclock
- api_latency_ms
- slot
- context_slot
- pair
- input_mint
- output_mint
- amount_in
- quoted_amount_out
- venue
- aggregator
- caller_identity
- route_type
- swap_mode
- slippage_bps
- fee_bps
- platform_fee_bps
- referral_fee_bps
- gasless_or_payer_flag
- route_exclusion_params
- raw_route_hash
- spread_bps
- source
- source_version
- raw_payload_id
- config_hash
- git_sha

### route_plans

Aggregator route composition.

Required fields:

- route_leg_id
- experiment_id
- route_id
- observation_id
- leg_index
- hop_index
- venue
- pool_or_market
- program_id
- input_mint
- output_mint
- split_bps
- expected_in
- expected_out
- fee_bps
- route_label
- raw_payload_id

Routes must support multi-hop and split execution. A single user swap can map to several legs and several venues.

### simulated_swaps

Local replay against frozen Solana state.

Required fields:

- simulation_id
- experiment_id
- slot
- block_time
- pmm
- market
- caller_identity
- input_mint
- output_mint
- swap_mode
- amount_in
- amount_out
- reference_price
- reference_source
- spread_bps
- compute_units
- success
- error_code
- amount_grid_id
- account_snapshot_hash
- raw_payload_id
- config_hash
- git_sha

### landed_swaps

Observed onchain execution.

Required fields:

- experiment_id
- signature
- slot
- block_time
- aggregator
- venue
- route_type
- input_mint
- output_mint
- amount_in
- amount_out
- effective_price
- spread_bps_vs_reference
- price_impact_bps
- venue_fee_bps
- platform_fee_bps
- referral_fee_bps
- landing_cost_bps
- failed_retry_cost_bps
- all_in_cost_bps
- compute_units
- cu_limit
- cu_price_micro_lamports
- base_fee_lamports
- priority_fee_lamports
- jito_tip_lamports
- jito_tip_account
- jito_bundle_flag
- transaction_version
- address_lookup_tables
- pre_token_balances
- post_token_balances
- token_2022_transfer_fees
- wsol_wrap_unwrap_flag
- ata_create_close_flag
- retry_attempt_count
- leader_slot
- leader_validator
- success
- error_code
- raw_payload_id

### cex_reference_prices

Timestamp-aligned offchain reference prices.

Required fields:

- experiment_id
- observed_at_wallclock
- observed_at_exchange
- exchange
- pair
- bid
- ask
- mid
- l2_depth_uri
- depth_bucket_notional
- depth_adjusted_buy_price
- depth_adjusted_sell_price
- taker_fee_bps
- fee_tier_assumption
- reference_quality
- source_latency_ms
- raw_payload_id

## Measurement Pipeline

### 0. Raw Artifact Capture

Before normalization, persist the raw source artifact:

- Aggregator API request and response JSON.
- Transaction JSON and parsed meta from RPC or archival sources.
- Account snapshots used for LiteSVM replay.
- Raw simulation outputs from the benchmark engine.
- CEX quote or order-book responses.

Raw artifacts are immutable. Normalized parquet tables can be regenerated when parsers, labels, or cost formulas improve.

### 1. Local PMM Benchmarking

Extend the current benchmark harness to run reproducible sweeps across:

- Slots
- Pairs
- Amount grids
- PMMs
- Caller identities
- Exact-in and exact-out modes

Each run must emit parquet with full provenance: slot, RPC source, account snapshot hash, config hash, and git SHA.

### 2. Aggregator Quote Sampling

Poll Jupiter, Titan, DFlow, OKX, and any other relevant aggregators for standard baskets.

Sampling should be stratified, not ad hoc. Include:

- Liquid majors: SOL/USDC, BTC/USDC, ETH/USDC.
- LST pairs: jitoSOL/SOL, mSOL/SOL, bSOL/SOL.
- Stable pairs: USDC/USDT and other pegged assets.
- Mid-cap tokens.
- Long-tail tokens.
- New-launch tokens.
- Volatile event windows.
- Congested slots.
- Jito and non-Jito leader slots where attribution is possible.

Example notional grid:

- $100
- $1,000
- $10,000
- $50,000
- $250,000

Store both the top-level quote and the full route plan when available.

### 3. Landed Transaction Decoding

Decode real Solana swaps from chain data:

- Outer instructions
- Inner instructions
- Token balance deltas
- Aggregator program IDs
- PMM program IDs
- Compute units
- Priority fees
- Jito tips
- Success or failure state

The decoder is necessary to distinguish quoted best execution from actual landed execution.

Build fixture tests before scaling the decoder. Golden fixtures should include:

```text
fixtures/transactions/
  jupiter_metis_single_hop.json
  jupiter_split_route.json
  titan_dart.json
  dflow.json
  okx.json
  direct_pmm.json
  failed_swap.json
  token2022_transfer_fee.json
  wsol_wrap_unwrap.json
```

Each fixture should assert input mint, output mint, amount in, amount out, route attribution, fees, compute units, and success or failure state.

### 4. CEX Reference Ingestion

Ingest timestamp-aligned reference data for major offchain venues:

- Binance
- Coinbase
- OKX
- Bybit

At minimum, store top-of-book bid, ask, midpoint, and fee tier. For better execution analysis, store L2 depth and depth-adjusted executable price at each amount bucket.

The Jump-style midpoint comparison is useful, but it is not sufficient. The fairer benchmark is:

```text
onchain landed price versus CEX executable price after fees
```

### 5. Reporting and Analysis

Reports should be deterministic and reproducible. Standard outputs:

- All-in cost by venue, router, pair, and size
- Spread distribution, not only averages
- Route share by aggregator
- Quote-to-fill slippage
- Failure rate by venue and route type
- Priority fee and Jito tip contribution
- Caller discrimination matrix
- CEX midpoint and executable-price comparisons
- One-way and round-trip cost decomposition
- User-paid cost versus liquidity-provider or market-maker revenue

## Engineering Principles

1. **Reproducibility first.** Every dataset must carry enough provenance to rerun or invalidate it.
2. **Normalize before analyzing.** Do not let dashboard-specific transforms become the source of truth.
3. **Immutable raw data.** Raw fetched, decoded, or simulated outputs should not be overwritten.
4. **Explicit schemas.** Use schema files and validation before writing normalized parquet.
5. **Program labels are data, not code.** Router and venue labels should live in config.
6. **Separate quote, simulation, and landed execution.** They measure different things.
7. **Treat landing cost as execution cost.** Base fees, priority fees, tips, and failed retries matter.
8. **Measure uncertainty.** Report distributions and confidence intervals, not only means.
9. **Cost formulas are part of the protocol.** Every report must specify reference price, fee assumptions, and one-way versus round-trip treatment.
10. **Test attribution before trusting scale.** A large decoded dataset is useless if route and fee attribution are wrong.
11. **Protect the execution kernel.** Prefer additive wrappers, config files, metadata sidecars, validators, and downstream transforms over refactoring the working Rust simulation path. Refactor core code only when the existing CLI cannot express the required experiment safely or deterministically.

## Phased Plan

### Phase 1: Define Costs and Normalize Existing Data

- Write the canonical cost equation into methodology docs.
- Define schemas for raw_payloads, simulated_swaps, and quote_observations.
- Convert existing PMM benchmark parquet outputs into normalized parquet.
- Add config hashes and git SHAs to normalized outputs.
- Produce one deterministic report: BisonFi versus HumidiFi v3 across caller paths and size buckets.

### Phase 2: Harden the Benchmark Harness

- Keep the current single-run Rust benchmark behavior stable and treat it as the execution kernel.
- Add stable wrapper commands for repeatable benchmark profiles.
- Add multi-slot and multi-pair sweeps through external orchestration first.
- Add amount-grid profiles as config data.
- Add exact-in and exact-out profiles.
- Add schema validation for benchmark outputs.
- Add DuckDB-compatible views for research queries.
- Only move logic into Rust when wrapper orchestration or config-driven runs cannot provide deterministic behavior.

### Phase 3: Add Aggregator Sampling

- Sample Jupiter, Titan, DFlow, and OKX quotes.
- Store route plans.
- Preserve raw API responses before normalization.
- Stratify sampling by pair class, notional bucket, volatility regime, and congestion regime.
- Compare aggregator quotes to local PMM simulations at matching sizes.

### Phase 4: Decode Landed Transactions

- Create golden transaction fixtures before large-scale decoding.
- Build Solana transaction decoders for Jupiter, Titan, DFlow, OKX, and direct PMM calls.
- Attribute token deltas to routes and venues.
- Attribute base fees, priority fees, Jito tips, Token-2022 fees, WSOL setup/cleanup, and ATA setup/cleanup.
- Measure actual execution against quoted execution.

### Phase 5: Add CEX References

- Ingest top-of-book and depth data.
- Store fee-tier assumptions and source latency.
- Compute midpoint-relative and executable-price-after-fees-relative costs.
- Reproduce or challenge claims such as PropAMMs beating CEX VIP execution.

### Phase 6: Research Reports

- Produce repeatable market structure reports.
- Keep the dashboard for exploration, but treat generated reports and normalized datasets as authoritative.

## Immediate Next Step

Do not split the repository. Do not start with large directory moves. First:

1. Define the canonical cost equation in `docs/methodology.md`.
2. Add schemas for `raw_payloads`, `simulated_swaps`, and `quote_observations`.
3. Convert existing PMM benchmark parquet files into normalized parquet.
4. Build one deterministic report: BisonFi versus HumidiFi v3 across caller paths and size buckets.
5. Only after that, add aggregator API sampling and landed transaction decoding.
