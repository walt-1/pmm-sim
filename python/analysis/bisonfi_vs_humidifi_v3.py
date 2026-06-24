#!/usr/bin/env python3
"""Build the Phase 1 BisonFi versus HumidiFi v3 simulated benchmark report."""

from __future__ import annotations

import argparse
from pathlib import Path

import polars as pl


PMMS = ("bisonfi", "humidifi-swap-v3")
BUCKET_ORDER = [
    "0000-0010",
    "0010-0100",
    "0100-0500",
    "0500-1000",
    "1000-plus",
]


def add_size_bucket(df: pl.DataFrame) -> pl.DataFrame:
    bucket = (
        pl.when(pl.col("amount_in") < 10)
        .then(pl.lit("0000-0010"))
        .when(pl.col("amount_in") < 100)
        .then(pl.lit("0010-0100"))
        .when(pl.col("amount_in") < 500)
        .then(pl.lit("0100-0500"))
        .when(pl.col("amount_in") < 1000)
        .then(pl.lit("0500-1000"))
        .otherwise(pl.lit("1000-plus"))
        .alias("size_bucket")
    )
    return df.with_columns(bucket)


def summarize(df: pl.DataFrame) -> pl.DataFrame:
    return (
        add_size_bucket(df)
        .filter(pl.col("pmm").is_in(PMMS))
        .group_by(["caller_identity", "size_bucket", "pmm"])
        .agg(
            pl.len().alias("n"),
            pl.col("amount_in").mean().alias("avg_amount_in"),
            pl.col("amount_out").mean().alias("avg_amount_out"),
            pl.col("spread_bps").mean().alias("avg_spread_bps"),
            pl.col("spread_bps").median().alias("median_spread_bps"),
            pl.col("compute_units").mean().alias("avg_compute_units"),
            pl.col("compute_units").median().alias("median_compute_units"),
        )
        .with_columns(
            pl.col("avg_compute_units").round(2),
            pl.col("median_compute_units").round(2),
        )
        .sort(["caller_identity", "size_bucket", "pmm"])
    )


def compare(summary: pl.DataFrame) -> pl.DataFrame:
    rows = []
    for (caller, bucket), group in summary.group_by(["caller_identity", "size_bucket"], maintain_order=True):
        by_pmm = {row["pmm"]: row for row in group.iter_rows(named=True)}
        if not all(pmm in by_pmm for pmm in PMMS):
            continue
        bison = by_pmm["bisonfi"]
        humidifi = by_pmm["humidifi-swap-v3"]
        spread_winner = "bisonfi" if bison["avg_spread_bps"] <= humidifi["avg_spread_bps"] else "humidifi-swap-v3"
        compute_winner = "bisonfi" if bison["avg_compute_units"] <= humidifi["avg_compute_units"] else "humidifi-swap-v3"
        rows.append(
            {
                "caller_identity": caller,
                "size_bucket": bucket,
                "lower_avg_spread_pmm": spread_winner,
                "spread_delta_bps_bison_minus_humidifi_v3": bison["avg_spread_bps"] - humidifi["avg_spread_bps"],
                "lower_avg_compute_pmm": compute_winner,
                "compute_delta_bison_minus_humidifi_v3": bison["avg_compute_units"] - humidifi["avg_compute_units"],
            }
        )
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows).sort(["caller_identity", "size_bucket"])


def markdown_table(df: pl.DataFrame, columns: list[str]) -> str:
    if df.is_empty():
        return "_No rows._"
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in df.select(columns).iter_rows(named=True):
        values = []
        for column in columns:
            value = row[column]
            if isinstance(value, float):
                values.append(f"{value:.4f}")
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def write_report(summary: pl.DataFrame, comparison: pl.DataFrame, output_dir: Path, source: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "bisonfi_vs_humidifi_v3.md"

    summary_columns = [
        "caller_identity",
        "size_bucket",
        "pmm",
        "n",
        "avg_amount_in",
        "avg_spread_bps",
        "median_spread_bps",
        "avg_compute_units",
    ]
    comparison_columns = [
        "caller_identity",
        "size_bucket",
        "lower_avg_spread_pmm",
        "spread_delta_bps_bison_minus_humidifi_v3",
        "lower_avg_compute_pmm",
        "compute_delta_bison_minus_humidifi_v3",
    ]

    text = f"""# BisonFi vs HumidiFi v3

Source table: `{source}`

This report compares normalized simulated swaps for BisonFi and HumidiFi v3 by
caller identity and input-size bucket. Lower `avg_spread_bps` is better for the
legacy round-trip spread proxy. Lower `avg_compute_units` is better for compute
cost.

## Method Notes

- Input rows are filtered to `pmm in {PMMS}`.
- Size buckets are based on human-unit `amount_in`.
- `spread_bps` is the current benchmark's simulated round-trip spread proxy, not
  a one-way all-in cost.
- CEX references, platform fees, landing costs, and failed retries are not yet
  included in this Phase 1 report.

## Winners

{markdown_table(comparison, comparison_columns)}

## Bucket Summary

{markdown_table(summary, summary_columns)}
"""

    report_path.write_text(text)
    return report_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="datasets/normalized/simulated_swaps.parquet")
    parser.add_argument("--output-dir", default="datasets/reports")
    args = parser.parse_args()

    input_path = Path(args.input)
    output_dir = Path(args.output_dir)

    df = pl.read_parquet(input_path)
    summary = summarize(df)
    if summary.is_empty():
        raise SystemExit("no BisonFi or HumidiFi v3 rows found in normalized simulated swaps")

    comparison = compare(summary)
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = output_dir / "bisonfi_vs_humidifi_v3_summary.csv"
    comparison_path = output_dir / "bisonfi_vs_humidifi_v3_comparison.csv"
    summary.write_csv(summary_path)
    comparison.write_csv(comparison_path)
    report_path = write_report(summary, comparison, output_dir, input_path)

    print(f"wrote {summary.height} summary rows to {summary_path}")
    print(f"wrote {comparison.height} comparison rows to {comparison_path}")
    print(f"wrote report to {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
