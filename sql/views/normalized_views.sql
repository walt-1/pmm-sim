-- DuckDB-compatible views over Phase 1 normalized parquet outputs.
-- Run from the repository root with:
--   duckdb -init sql/views/normalized_views.sql

CREATE OR REPLACE VIEW experiment_runs AS
SELECT *
FROM read_parquet('datasets/normalized/experiment_runs.parquet');

CREATE OR REPLACE VIEW raw_payloads AS
SELECT *
FROM read_parquet('datasets/normalized/raw_payloads.parquet');

CREATE OR REPLACE VIEW simulated_swaps AS
SELECT *
FROM read_parquet('datasets/normalized/simulated_swaps.parquet');

CREATE OR REPLACE VIEW simulated_swaps_enriched AS
SELECT
  s.*,
  CASE WHEN isfinite(s.spread_bps) THEN s.spread_bps END AS finite_spread_bps,
  s.amount_out / NULLIF(s.amount_in, 0) AS execution_rate,
  s.pmm || ':' || s.market AS venue_market,
  s.input_mint || '->' || s.output_mint AS mint_pair
FROM simulated_swaps AS s;

CREATE OR REPLACE VIEW simulated_cost_by_pmm AS
SELECT
  pmm,
  caller_identity,
  input_mint,
  output_mint,
  count(*) AS n,
  count(*) FILTER (WHERE isfinite(spread_bps)) AS finite_spread_n,
  count(*) FILTER (
    WHERE spread_bps IS NULL OR NOT isfinite(spread_bps)
  ) AS undefined_spread_n,
  avg(amount_in) AS avg_amount_in,
  avg(CASE WHEN isfinite(spread_bps) THEN spread_bps END) AS avg_spread_bps,
  median(CASE WHEN isfinite(spread_bps) THEN spread_bps END) AS median_spread_bps,
  avg(compute_units) AS avg_compute_units,
  median(compute_units) AS median_compute_units
FROM simulated_swaps
GROUP BY
  pmm,
  caller_identity,
  input_mint,
  output_mint;

CREATE OR REPLACE VIEW simulated_payload_lineage AS
SELECT
  s.simulation_id,
  s.pmm,
  s.market,
  s.caller_identity,
  s.amount_in,
  s.amount_out,
  s.spread_bps,
  s.compute_units,
  r.payload_uri,
  r.response_hash,
  e.config_hash,
  e.git_sha
FROM simulated_swaps AS s
JOIN raw_payloads AS r
  ON s.raw_payload_id = r.payload_id
JOIN experiment_runs AS e
  ON s.experiment_id = e.experiment_id;
