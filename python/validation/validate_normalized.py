#!/usr/bin/env python3
"""Validate normalized parquet tables against schema contracts."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl


TYPE_MAP = {
    "utf8": pl.String,
    "uint64": pl.UInt64,
    "float64": pl.Float64,
    "bool": pl.Boolean,
    "datetime_ms": pl.Datetime("ms"),
}

DEFAULT_TABLES = ["experiment_runs", "raw_payloads", "simulated_swaps"]


@dataclass(frozen=True)
class Field:
    name: str
    dtype: str
    nullable: bool


@dataclass(frozen=True)
class Schema:
    name: str
    primary_key: list[str]
    fields: list[Field]


def parse_scalar(value: str) -> Any:
    value = value.strip()
    if value == "true":
        return True
    if value == "false":
        return False
    return value.strip('"')


def parse_schema(path: Path) -> Schema:
    name: str | None = None
    primary_key: list[str] = []
    fields: list[Field] = []
    section: str | None = None
    current_field: dict[str, Any] | None = None

    def flush_field() -> None:
        nonlocal current_field
        if current_field is None:
            return
        missing = {"name", "type", "nullable"} - set(current_field)
        if missing:
            raise ValueError(f"{path}: field missing required keys: {sorted(missing)}")
        fields.append(Field(current_field["name"], current_field["type"], bool(current_field["nullable"])))
        current_field = None

    for raw_line in path.read_text().splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if not line.startswith(" ") and ":" in stripped:
            flush_field()
            key, value = stripped.split(":", 1)
            section = key
            value = value.strip()
            if key == "name":
                name = parse_scalar(value)
            continue

        if section == "primary_key" and stripped.startswith("- "):
            primary_key.append(parse_scalar(stripped[2:]))
            continue

        if section == "fields" and stripped.startswith("- "):
            flush_field()
            current_field = {}
            rest = stripped[2:]
            if rest:
                key, value = rest.split(":", 1)
                current_field[key.strip()] = parse_scalar(value)
            continue

        if section == "fields" and current_field is not None and ":" in stripped:
            key, value = stripped.split(":", 1)
            current_field[key.strip()] = parse_scalar(value)

    flush_field()

    if name is None:
        raise ValueError(f"{path}: missing schema name")
    if not fields:
        raise ValueError(f"{path}: no fields")

    return Schema(name=name, primary_key=primary_key, fields=fields)


def schema_path(schema_dir: Path, table: str) -> Path:
    path = schema_dir / f"{table}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"missing schema file: {path}")
    return path


def table_path(input_dir: Path, table: str) -> Path:
    path = input_dir / f"{table}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"missing parquet table: {path}")
    return path


def validate_table(schema: Schema, df: pl.DataFrame) -> list[str]:
    errors: list[str] = []
    expected_columns = [field.name for field in schema.fields]
    actual_columns = df.columns

    if actual_columns != expected_columns:
        errors.append(f"{schema.name}: column order/name mismatch: expected {expected_columns}, got {actual_columns}")

    for field in schema.fields:
        if field.name not in df.columns:
            continue
        expected_dtype = TYPE_MAP.get(field.dtype)
        if expected_dtype is None:
            errors.append(f"{schema.name}.{field.name}: unknown schema type {field.dtype!r}")
            continue
        actual_dtype = df.schema[field.name]
        if actual_dtype != expected_dtype:
            errors.append(f"{schema.name}.{field.name}: expected {expected_dtype}, got {actual_dtype}")
        if not field.nullable and df[field.name].null_count() > 0:
            errors.append(f"{schema.name}.{field.name}: non-nullable field contains nulls")

    for key in schema.primary_key:
        if key not in df.columns:
            errors.append(f"{schema.name}: primary key column missing: {key}")
            continue
        if df[key].null_count() > 0:
            errors.append(f"{schema.name}.{key}: primary key contains nulls")
        if df.select(pl.col(key).n_unique()).item() != df.height:
            errors.append(f"{schema.name}.{key}: primary key is not unique")

    return errors


def validate_semantics(tables: dict[str, pl.DataFrame]) -> list[str]:
    errors: list[str] = []

    experiments = tables.get("experiment_runs")
    raw_payloads = tables.get("raw_payloads")
    simulated = tables.get("simulated_swaps")

    if experiments is not None:
        statuses = set(experiments["status"].unique().to_list())
        allowed = {"completed", "failed", "partial", "unknown"}
        unexpected = statuses - allowed
        if unexpected:
            errors.append(f"experiment_runs.status: unexpected values {sorted(unexpected)}")

    if raw_payloads is not None:
        bad_hashes = raw_payloads.filter(pl.col("response_hash").str.len_chars() != 64)
        if bad_hashes.height:
            errors.append(f"raw_payloads.response_hash: {bad_hashes.height} rows are not SHA-256 hex length")

    if simulated is not None:
        non_positive_amounts = simulated.filter(pl.col("amount_in") <= 0)
        if non_positive_amounts.height:
            errors.append(f"simulated_swaps.amount_in: {non_positive_amounts.height} rows are non-positive")
        negative_outputs = simulated.filter(pl.col("amount_out") < 0)
        if negative_outputs.height:
            errors.append(f"simulated_swaps.amount_out: {negative_outputs.height} rows are negative")
        bad_compute = simulated.filter(pl.col("compute_units").is_not_null() & (pl.col("compute_units") == 0))
        if bad_compute.height:
            errors.append(f"simulated_swaps.compute_units: {bad_compute.height} rows are zero")
        bad_reference = simulated.filter(pl.col("reference_source").is_null() | (pl.col("reference_source") == ""))
        if bad_reference.height:
            errors.append(f"simulated_swaps.reference_source: {bad_reference.height} rows are empty")

    if experiments is not None and raw_payloads is not None:
        missing = raw_payloads.join(experiments.select("experiment_id"), on="experiment_id", how="anti")
        if missing.height:
            errors.append(f"raw_payloads.experiment_id: {missing.height} rows do not reference experiment_runs")

    if experiments is not None and simulated is not None:
        missing = simulated.join(experiments.select("experiment_id"), on="experiment_id", how="anti")
        if missing.height:
            errors.append(f"simulated_swaps.experiment_id: {missing.height} rows do not reference experiment_runs")

    if raw_payloads is not None and simulated is not None:
        missing = simulated.join(raw_payloads.select(pl.col("payload_id").alias("raw_payload_id")), on="raw_payload_id", how="anti")
        if missing.height:
            errors.append(f"simulated_swaps.raw_payload_id: {missing.height} rows do not reference raw_payloads")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="datasets/normalized", help="Directory containing normalized parquet tables")
    parser.add_argument("--schemas", default="schemas", help="Directory containing table schema YAML files")
    parser.add_argument("--table", action="append", dest="tables", help="Table to validate. May be passed multiple times.")
    args = parser.parse_args()

    input_dir = Path(args.input)
    schema_dir = Path(args.schemas)
    table_names = args.tables or DEFAULT_TABLES

    loaded: dict[str, pl.DataFrame] = {}
    errors: list[str] = []

    for table in table_names:
        schema = parse_schema(schema_path(schema_dir, table))
        df = pl.read_parquet(table_path(input_dir, table))
        loaded[table] = df
        table_errors = validate_table(schema, df)
        errors.extend(table_errors)
        if table_errors:
            print(f"{table}: failed")
        else:
            print(f"{table}: ok ({df.height} rows)")

    errors.extend(validate_semantics(loaded))

    if errors:
        print("\nValidation errors:")
        for error in errors:
            print(f"- {error}")
        return 1

    print("normalized parquet validation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
