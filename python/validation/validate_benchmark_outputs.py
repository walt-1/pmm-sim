#!/usr/bin/env python3
"""Validate legacy benchmark parquet outputs and optional metadata sidecars."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import polars as pl


LEGACY_NAME = re.compile(r"^\d+_[^_]+_[^_]+_[^_]+_\d{8}-\d{6}$")
REQUIRED_COLUMNS = {
    "slot": pl.UInt64,
    "pmm": pl.String,
    "market": pl.String,
    "src_token": pl.String,
    "dst_token": pl.String,
    "amount_in": pl.Float64,
    "amount_out": pl.Float64,
    "spread": pl.Float64,
    "spread_bps": pl.Float64,
    "compute_units": pl.UInt64,
}
REQUIRED_SIDECAR_KEYS = {
    "schema_version",
    "command",
    "output_path",
    "slot",
    "pmm",
    "market",
    "caller_identity",
    "call_type",
    "src_token",
    "dst_token",
    "amount_range",
    "record_count",
    "warning_count",
    "jit_accounts",
    "jit_programs",
    "account_source",
    "program_source",
    "config_hash",
    "git_sha",
}


def parquet_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    return sorted(candidate for candidate in path.glob("*.parquet") if LEGACY_NAME.match(candidate.stem))


def sidecar_path(path: Path) -> Path:
    return path.with_suffix(f"{path.suffix}.meta.json")


def validate_parquet(path: Path, allow_empty: bool) -> tuple[list[str], pl.DataFrame]:
    errors: list[str] = []
    df = pl.read_parquet(path)

    if df.columns != list(REQUIRED_COLUMNS):
        errors.append(f"{path}: expected columns {list(REQUIRED_COLUMNS)}, got {df.columns}")

    for column, dtype in REQUIRED_COLUMNS.items():
        if column not in df.columns:
            continue
        if df.schema[column] != dtype:
            errors.append(f"{path}: column {column} expected {dtype}, got {df.schema[column]}")
        if df[column].null_count() > 0:
            errors.append(f"{path}: column {column} contains nulls")

    if df.height == 0 and not allow_empty:
        errors.append(f"{path}: benchmark parquet has no rows")
    if "amount_in" in df.columns and df.filter(pl.col("amount_in") <= 0).height:
        errors.append(f"{path}: amount_in contains non-positive values")
    if "compute_units" in df.columns and df.filter(pl.col("compute_units") == 0).height:
        errors.append(f"{path}: compute_units contains zero values")

    return errors, df


def validate_sidecar(path: Path, df: pl.DataFrame, require: bool) -> list[str]:
    errors: list[str] = []
    sidecar = sidecar_path(path)
    if not sidecar.exists():
        if require:
            errors.append(f"{path}: missing metadata sidecar {sidecar.name}")
        return errors

    data: dict[str, Any] = json.loads(sidecar.read_text())
    missing = REQUIRED_SIDECAR_KEYS - set(data)
    if missing:
        errors.append(f"{sidecar}: missing keys {sorted(missing)}")

    if data.get("record_count") != df.height:
        errors.append(f"{sidecar}: record_count {data.get('record_count')} does not match parquet rows {df.height}")
    if data.get("pmm") != df["pmm"][0]:
        errors.append(f"{sidecar}: pmm {data.get('pmm')} does not match parquet {df['pmm'][0]}")
    if data.get("market") != df["market"][0]:
        errors.append(f"{sidecar}: market {data.get('market')} does not match parquet {df['market'][0]}")
    if data.get("slot") != df["slot"][0]:
        errors.append(f"{sidecar}: slot {data.get('slot')} does not match parquet {df['slot'][0]}")
    if len(str(data.get("config_hash", ""))) != 64:
        errors.append(f"{sidecar}: config_hash is not SHA-256 hex length")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="datasets", help="Benchmark parquet file or directory")
    parser.add_argument("--require-sidecar", action="store_true", help="Fail when a benchmark parquet lacks .meta.json")
    parser.add_argument("--allow-empty", action="store_true", help="Allow historical empty parquet artifacts")
    args = parser.parse_args()

    files = parquet_files(Path(args.input))
    if not files:
        raise SystemExit(f"no benchmark parquet files found in {args.input}")

    errors: list[str] = []
    for path in files:
        parquet_errors, df = validate_parquet(path, args.allow_empty)
        errors.extend(parquet_errors)
        errors.extend(validate_sidecar(path, df, args.require_sidecar))

    if errors:
        print("Benchmark output validation errors:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"benchmark output validation passed ({len(files)} parquet file(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
