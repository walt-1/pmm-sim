CARGO ?= cargo
PYTHON ?= python3
DUCKDB ?= duckdb

.PHONY: check fmt fmt-check clippy test-fast smoke-offline build-release normalize-existing validate-normalized report-bisonfi-humidifi-v3 phase1-report phase1-check benchmark-profile-plan validate-benchmark-outputs duckdb-views-check phase2-check

check: fmt-check clippy test-fast smoke-offline

fmt:
	$(CARGO) fmt --all

fmt-check:
	$(CARGO) fmt --all -- --check

clippy:
	$(CARGO) clippy -- -D warnings

test-fast:
	$(CARGO) test --lib

smoke-offline:
	$(CARGO) run --quiet -- single --amount-in=1 --pmms=bisonfi --weights=100 --src-token=WSOL --dst-token=USDC --jit-accounts=false --jit-programs=false

build-release:
	$(CARGO) build --release

normalize-existing:
	$(PYTHON) python/normalization/normalize_benchmarks.py --input datasets --output datasets/normalized --setup cfg/setup.toml

validate-normalized:
	$(PYTHON) python/validation/validate_normalized.py --input datasets/normalized --schemas schemas

report-bisonfi-humidifi-v3: normalize-existing
	$(PYTHON) python/analysis/bisonfi_vs_humidifi_v3.py --input datasets/normalized/simulated_swaps.parquet --output-dir datasets/reports

phase1-report: report-bisonfi-humidifi-v3

phase1-check: phase1-report validate-normalized

benchmark-profile-plan:
	$(PYTHON) python/orchestration/run_benchmark_profile.py --profile smoke_offline

validate-benchmark-outputs:
	$(PYTHON) python/validation/validate_benchmark_outputs.py --input datasets --allow-empty

duckdb-views-check: phase1-check
	$(DUCKDB) :memory: -c ".read sql/views/normalized_views.sql" -c "SELECT CASE WHEN (SELECT count(*) FROM simulated_payload_lineage) = (SELECT count(*) FROM simulated_swaps) THEN 1 ELSE CAST('lineage row count mismatch' AS INTEGER) END AS lineage_rows_match, CASE WHEN (SELECT count(*) FROM simulated_cost_by_pmm WHERE avg_spread_bps IS NOT NULL AND NOT isfinite(avg_spread_bps)) = 0 THEN 1 ELSE CAST('non-finite aggregate spread' AS INTEGER) END AS finite_spread_aggregates, CASE WHEN (SELECT count(*) FROM simulated_cost_by_pmm WHERE finite_spread_n + undefined_spread_n <> n) = 0 THEN 1 ELSE CAST('spread accounting mismatch' AS INTEGER) END AS spread_rows_accounted;"

phase2-check: benchmark-profile-plan validate-benchmark-outputs duckdb-views-check
