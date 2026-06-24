# Methodology

This document defines the cost vocabulary used by normalized datasets and reports.
Every report should state whether it measures quoted, simulated, or landed
execution.

## Execution Types

- `quoted`: an aggregator or venue response before transaction construction.
- `simulated`: a local LiteSVM replay against a known account and program state.
- `landed`: an observed onchain transaction with fees, compute, retries, and
  final token balances.

Do not mix these execution types in one table without an explicit column that
names the measurement type.

## Canonical Cost Equation

Canonical one-way all-in cost is:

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

- `spread_vs_reference_bps`: execution price versus the selected reference
  price, such as CEX midpoint, CEX executable price, or oracle fair value.
- `price_impact_bps`: degradation from trade size relative to a small reference
  size or top-of-book executable price.
- `venue_fee_bps`: taker, maker, or protocol fee charged by the venue.
- `platform_fee_bps`: aggregator or integrator fee.
- `referral_fee_bps`: affiliate, referral, or wallet fee charged to the user.
- `landing_cost_bps`: Solana base fee, priority fee, and Jito tip converted into
  basis points of notional.
- `failed_retry_cost_bps`: expected cost of failed attempts and retries,
  converted into basis points of notional.

## Current Simulated Benchmark Semantics

The current Rust benchmark harness emits legacy parquet files with:

- `amount_in`
- `amount_out`
- `spread`
- `spread_bps`
- `compute_units`

For these legacy files, `spread_bps` is a simulated round-trip spread proxy:

```text
spread_bps = ((amount_in - amount_back_after_reverse_swap) / amount_in) * 10000
```

That value is useful for comparing PMMs under the same fixture state and caller
identity, but it is not the same as one-way all-in cost. It does not include CEX
reference prices, landing cost, platform or referral fees, failed retries, or
landed slippage.

Phase 1 normalized `simulated_swaps` therefore preserves the legacy
`spread_bps` value, leaves `reference_price` null, and sets
`reference_source = "not_available"` until a reference-price ingestion layer is
introduced.

## Provenance

Every normalized row must carry:

- `experiment_id`: the run or legacy source file that produced the row.
- `raw_payload_id`: the raw source artifact used to create the normalized row.
- `config_hash`: SHA-256 hash of the configuration file used for labels and
  mints.
- `git_sha`: git commit used by the normalizer, with `-dirty` appended when the
  worktree has local modifications.

Raw files are immutable inputs. Normalized parquet and reports may be
regenerated when schemas, labels, or formulas improve.

New Rust benchmark runs write a `*.parquet.meta.json` sidecar next to each
legacy parquet output. The sidecar is not a normalized table; it is provenance
for the raw artifact and is consumed by the Phase 1 normalizer when present.

## Reporting Rules

- Report one-way and round-trip costs separately.
- Report quoted, simulated, and landed execution separately.
- Report both spread and compute units for simulated comparisons.
- Prefer distributions and bucketed summaries over single averages.
- State the reference source and fee assumptions for every cost report.
