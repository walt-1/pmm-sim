#!/usr/bin/env python3
"""Normalize legacy pmm-sim benchmark parquet files.

The current Rust benchmark harness writes one parquet file per PMM, market, and
caller identity. This script turns those legacy files into Phase 1 canonical
tables:

- experiment_runs
- raw_payloads
- simulated_swaps
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Iterable

import polars as pl


LEGACY_NAME = re.compile(
    r"^(?P<slot>\d+)_(?P<caller>[^_]+)_(?P<pmm>[^_]+)_(?P<market>[^_]+)_(?P<time>\d{8}-\d{6})$"
)

TABLE_SCHEMAS = {
    "experiment_runs": {
        "experiment_id": pl.String,
        "run_type": pl.String,
        "started_at_wallclock": pl.Datetime("ms"),
        "completed_at_wallclock": pl.Datetime("ms"),
        "status": pl.String,
        "config_hash": pl.String,
        "git_sha": pl.String,
        "command": pl.String,
        "parameters_uri": pl.String,
        "notes": pl.String,
    },
    "raw_payloads": {
        "payload_id": pl.String,
        "experiment_id": pl.String,
        "source": pl.String,
        "source_type": pl.String,
        "observed_at_wallclock": pl.Datetime("ms"),
        "slot": pl.UInt64,
        "signature": pl.String,
        "endpoint_or_method": pl.String,
        "request_hash": pl.String,
        "response_hash": pl.String,
        "payload_uri": pl.String,
        "payload_format": pl.String,
        "compression": pl.String,
        "config_hash": pl.String,
        "git_sha": pl.String,
    },
    "simulated_swaps": {
        "simulation_id": pl.String,
        "experiment_id": pl.String,
        "slot": pl.UInt64,
        "block_time": pl.Datetime("ms"),
        "pmm": pl.String,
        "market": pl.String,
        "caller_identity": pl.String,
        "input_mint": pl.String,
        "output_mint": pl.String,
        "swap_mode": pl.String,
        "amount_in": pl.Float64,
        "amount_out": pl.Float64,
        "reference_price": pl.Float64,
        "reference_source": pl.String,
        "spread_bps": pl.Float64,
        "compute_units": pl.UInt64,
        "success": pl.Boolean,
        "error_code": pl.String,
        "amount_grid_id": pl.String,
        "account_snapshot_hash": pl.String,
        "raw_payload_id": pl.String,
        "config_hash": pl.String,
        "git_sha": pl.String,
    },
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stable_id(prefix: str, *parts: object) -> str:
    raw = "|".join(str(part) for part in parts)
    return f"{prefix}_{hashlib.sha256(raw.encode()).hexdigest()[:24]}"


def git_sha(repo: Path) -> str:
    try:
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
        dirty = subprocess.run(["git", "diff", "--quiet"], cwd=repo).returncode != 0
        untracked = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard"], cwd=repo, text=True).strip()
        return f"{sha}-dirty" if dirty or untracked else sha
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def config_hash(path: Path) -> str:
    return sha256_file(path) if path.exists() else "missing"


def parse_observed_at(value: str) -> datetime | None:
    try:
        return datetime.strptime(value, "%Y%m%d-%H%M%S")
    except ValueError:
        return None


def parse_legacy_name(path: Path) -> dict[str, object] | None:
    match = LEGACY_NAME.match(path.stem)
    if not match:
        return None
    data = match.groupdict()
    return {
        "slot": int(data["slot"]),
        "caller_identity": data["caller"],
        "pmm": data["pmm"],
        "market": data["market"],
        "observed_at_wallclock": parse_observed_at(data["time"]),
    }


def sidecar_path(path: Path) -> Path:
    return path.with_suffix(f"{path.suffix}.meta.json")


def load_sidecar(path: Path) -> dict[str, object] | None:
    metadata_path = sidecar_path(path)
    if not metadata_path.exists():
        return None
    return json.loads(metadata_path.read_text())


def load_token_mints(setup_path: Path) -> dict[str, str]:
    tokens: dict[str, str] = {}
    current: dict[str, str] | None = None

    for raw_line in setup_path.read_text().splitlines():
        line = raw_line.strip()
        if line == "[[tokens]]":
            if current and "symbol" in current and "addr" in current:
                tokens[current["symbol"].lower()] = current["addr"]
            current = {}
            continue
        if current is None:
            continue
        if line.startswith("[") and line != "[[tokens]]":
            if current and "symbol" in current and "addr" in current:
                tokens[current["symbol"].lower()] = current["addr"]
            current = None
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.split("#", 1)[0].strip().strip('"')
        if key in {"symbol", "addr"}:
            current[key] = value

    if current and "symbol" in current and "addr" in current:
        tokens[current["symbol"].lower()] = current["addr"]

    return tokens


def legacy_files(input_dir: Path) -> list[Path]:
    return sorted(path for path in input_dir.glob("*.parquet") if parse_legacy_name(path) is not None)


def relpath(path: Path, repo: Path) -> str:
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def normalize_file(
    path: Path,
    repo: Path,
    tokens: dict[str, str],
    cfg_hash: str,
    current_git_sha: str,
) -> tuple[dict[str, object], dict[str, object], list[dict[str, object]]]:
    meta = parse_legacy_name(path)
    if meta is None:
        raise ValueError(f"not a legacy benchmark filename: {path}")

    payload_hash = sha256_file(path)
    source_uri = relpath(path, repo)
    sidecar = load_sidecar(path) or {}
    artifact_config_hash = str(sidecar.get("config_hash") or cfg_hash)
    artifact_git_sha = str(sidecar.get("git_sha") or current_git_sha)
    caller_identity = str(sidecar.get("caller_identity") or meta["caller_identity"])
    experiment_id = stable_id("exp", source_uri, payload_hash, cfg_hash, current_git_sha)
    raw_payload_id = stable_id("raw", source_uri, payload_hash)

    experiment = {
        "experiment_id": experiment_id,
        "run_type": "legacy_benchmark_normalization",
        "started_at_wallclock": meta["observed_at_wallclock"],
        "completed_at_wallclock": None,
        "status": "completed",
        "config_hash": artifact_config_hash,
        "git_sha": artifact_git_sha,
        "command": str(sidecar.get("command") or "pmm-sim benchmark"),
        "parameters_uri": None,
        "notes": "Loaded from benchmark sidecar metadata." if sidecar else "Inferred from legacy benchmark parquet filename.",
    }

    raw_payload = {
        "payload_id": raw_payload_id,
        "experiment_id": experiment_id,
        "source": "pmm-sim",
        "source_type": "legacy_benchmark_parquet",
        "observed_at_wallclock": meta["observed_at_wallclock"],
        "slot": meta["slot"],
        "signature": None,
        "endpoint_or_method": "pmm-sim benchmark",
        "request_hash": None,
        "response_hash": payload_hash,
        "payload_uri": source_uri,
        "payload_format": "parquet",
        "compression": "parquet",
        "config_hash": artifact_config_hash,
        "git_sha": artifact_git_sha,
    }

    df = pl.read_parquet(path)
    rows: list[dict[str, object]] = []
    for row_index, row in enumerate(df.iter_rows(named=True)):
        src_symbol = str(row["src_token"]).lower()
        dst_symbol = str(row["dst_token"]).lower()
        amount_grid_id = stable_id(
            "grid",
            source_uri,
            row["slot"],
            row["pmm"],
            row["market"],
            row["src_token"],
            row["dst_token"],
        )
        rows.append(
            {
                "simulation_id": stable_id("sim", source_uri, row_index, row["amount_in"], row["amount_out"]),
                "experiment_id": experiment_id,
                "slot": row["slot"],
                "block_time": None,
                "pmm": row["pmm"],
                "market": row["market"],
                "caller_identity": caller_identity,
                "input_mint": tokens.get(src_symbol, src_symbol),
                "output_mint": tokens.get(dst_symbol, dst_symbol),
                "swap_mode": "exact-in",
                "amount_in": row["amount_in"],
                "amount_out": row["amount_out"],
                "reference_price": None,
                "reference_source": "not_available",
                "spread_bps": row["spread_bps"],
                "compute_units": row["compute_units"],
                "success": True,
                "error_code": None,
                "amount_grid_id": amount_grid_id,
                "account_snapshot_hash": None,
                "raw_payload_id": raw_payload_id,
                "config_hash": artifact_config_hash,
                "git_sha": artifact_git_sha,
            }
        )

    return experiment, raw_payload, rows


def write_table(table_name: str, rows: Iterable[dict[str, object]], path: Path) -> int:
    materialized = list(rows)
    if not materialized:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    schema = TABLE_SCHEMAS[table_name]
    columns = [pl.col(name).cast(dtype).alias(name) for name, dtype in schema.items()]
    pl.DataFrame(materialized).select(columns).write_parquet(path)
    return len(materialized)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="datasets", help="Directory containing legacy benchmark parquet files")
    parser.add_argument("--output", default="datasets/normalized", help="Directory for normalized parquet tables")
    parser.add_argument("--setup", default="cfg/setup.toml", help="Setup config used to resolve token symbols to mints")
    args = parser.parse_args()

    repo = Path.cwd()
    input_dir = Path(args.input)
    output_dir = Path(args.output)
    setup_path = Path(args.setup)

    tokens = load_token_mints(setup_path)
    cfg_hash = config_hash(setup_path)
    current_git_sha = git_sha(repo)

    experiments: list[dict[str, object]] = []
    raw_payloads: list[dict[str, object]] = []
    simulated_swaps: list[dict[str, object]] = []

    files = legacy_files(input_dir)
    if not files:
        raise SystemExit(f"no legacy benchmark parquet files found in {input_dir}")

    for path in files:
        experiment, raw_payload, rows = normalize_file(path, repo, tokens, cfg_hash, current_git_sha)
        experiments.append(experiment)
        raw_payloads.append(raw_payload)
        simulated_swaps.extend(rows)

    counts = {
        "experiment_runs": write_table("experiment_runs", experiments, output_dir / "experiment_runs.parquet"),
        "raw_payloads": write_table("raw_payloads", raw_payloads, output_dir / "raw_payloads.parquet"),
        "simulated_swaps": write_table("simulated_swaps", simulated_swaps, output_dir / "simulated_swaps.parquet"),
    }

    for name, count in counts.items():
        print(f"wrote {count} rows to {output_dir / (name + '.parquet')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
