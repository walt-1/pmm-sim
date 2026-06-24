#!/usr/bin/env python3
"""Build and optionally execute benchmark commands from Phase 2 profiles."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import toml


CALLER_SPECS = {
    "magnus": {"call_type": "cpi", "spoof": None},
    "jupiter": {"call_type": "cpi", "spoof": "jupiter"},
    "dflow": {"call_type": "cpi", "spoof": "dflow"},
    "okxlabs": {"call_type": "cpi", "spoof": "okxlabs"},
    "titan": {"call_type": "cpi", "spoof": "titan"},
    "direct": {"call_type": "direct", "spoof": None},
}


@dataclass(frozen=True)
class BenchmarkCommand:
    profile_id: str
    pair_id: str
    snapshot_id: str
    caller: str
    swap_mode: str
    pmms: list[str]
    output_dir: Path
    command: list[str]

    def shell(self) -> str:
        return " ".join(shlex.quote(part) for part in self.command)

    def to_manifest_row(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "pair_id": self.pair_id,
            "snapshot_id": self.snapshot_id,
            "caller": self.caller,
            "swap_mode": self.swap_mode,
            "pmms": self.pmms,
            "output_dir": str(self.output_dir),
            "command": self.command,
            "shell": self.shell(),
        }


def by_id(rows: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for row in rows:
        value = row.get(key)
        if not isinstance(value, str):
            raise ValueError(f"row is missing string key {key!r}: {row}")
        if value in indexed:
            raise ValueError(f"duplicate {key}: {value}")
        indexed[value] = row
    return indexed


def load_configs(profile_path: Path, pairs_path: Path, grids_path: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    profiles_cfg = toml.load(profile_path)
    pairs_cfg = toml.load(pairs_path)
    grids_cfg = toml.load(grids_path)
    return profiles_cfg, by_id(pairs_cfg.get("pairs", []), "id"), by_id(grids_cfg.get("amount_grids", []), "id")


def find_profile(config: dict[str, Any], profile_id: str) -> dict[str, Any]:
    profiles = by_id(config.get("profiles", []), "id")
    if profile_id not in profiles:
        raise ValueError(f"unknown profile {profile_id!r}; available profiles: {', '.join(sorted(profiles))}")
    profile = profiles[profile_id]
    if not profile.get("enabled", True):
        raise ValueError(f"profile {profile_id!r} is disabled: {profile.get('description', '')}")
    return profile


def range_arg(grid: dict[str, Any]) -> str:
    values = grid.get("range")
    if not isinstance(values, list) or len(values) != 3:
        raise ValueError(f"amount grid {grid.get('id')} must define range = [start, end, step]")
    return ",".join(str(value) for value in values)


def bool_arg(value: bool) -> str:
    return "true" if value else "false"


def build_commands(
    profiles_cfg: dict[str, Any],
    pairs: dict[str, dict[str, Any]],
    grids: dict[str, dict[str, Any]],
    profile_id: str,
    cargo_args: list[str],
) -> list[BenchmarkCommand]:
    profile = find_profile(profiles_cfg, profile_id)
    defaults = profiles_cfg.get("defaults", {})
    snapshots = by_id(profiles_cfg.get("account_snapshots", []), "id")

    profile_pairs = profile.get("pairs") or []
    if not profile_pairs:
        raise ValueError(f"profile {profile_id!r} must list at least one pair")

    commands: list[BenchmarkCommand] = []
    unsupported_modes = set(profile.get("swap_modes", ["exact-in"])) - {"exact-in"}
    if unsupported_modes:
        raise ValueError(
            f"profile {profile_id!r} requests unsupported swap mode(s) {sorted(unsupported_modes)}. "
            "The Phase 2 runner only executes exact-in until the Rust kernel exposes exact-out."
        )

    for pair_id in profile_pairs:
        if pair_id not in pairs:
            raise ValueError(f"profile {profile_id!r} references unknown pair {pair_id!r}")
        pair = pairs[pair_id]
        amount_grid_id = profile.get("amount_grid") or pair.get("default_amount_grid")
        if amount_grid_id not in grids:
            raise ValueError(f"profile {profile_id!r} references unknown amount grid {amount_grid_id!r}")
        grid = grids[amount_grid_id]
        if grid.get("token") != pair.get("src_token"):
            raise ValueError(
                f"profile {profile_id!r} uses amount grid {amount_grid_id!r} for token {grid.get('token')!r}, "
                f"but pair {pair_id!r} has src_token {pair.get('src_token')!r}"
            )

        pmms = profile.get("pmms") or pair.get("pmms") or []
        if not pmms:
            raise ValueError(f"profile {profile_id!r} / pair {pair_id!r} has no PMMs")

        for snapshot_id in profile.get("snapshots", []):
            if snapshot_id not in snapshots:
                raise ValueError(f"profile {profile_id!r} references unknown snapshot {snapshot_id!r}")
            snapshot = snapshots[snapshot_id]
            for caller in profile.get("callers", []):
                if caller not in CALLER_SPECS:
                    raise ValueError(f"profile {profile_id!r} references unknown caller {caller!r}")
                spec = CALLER_SPECS[caller]
                output_dir = Path(str(defaults.get("datasets_path", "datasets/raw/benchmarks")))
                command = [
                    *cargo_args,
                    "benchmark",
                    f"--pmms={','.join(pmms)}",
                    f"--range={range_arg(grid)}",
                    f"--src-token={pair['src_token']}",
                    f"--dst-token={pair['dst_token']}",
                    f"--call-type={spec['call_type']}",
                    f"--jit-accounts={bool_arg(bool(defaults.get('jit_accounts', False)))}",
                    f"--jit-programs={bool_arg(bool(defaults.get('jit_programs', False)))}",
                    f"--setup-path={defaults.get('setup_path', 'cfg/setup.toml')}",
                    f"--accounts-path={snapshot.get('accounts_path', 'cfg/accounts')}",
                    f"--programs-path={snapshot.get('programs_path', 'cfg/programs')}",
                    f"--datasets-path={output_dir}",
                ]
                if spec["spoof"] is not None:
                    command.append(f"--spoof={spec['spoof']}")

                commands.append(
                    BenchmarkCommand(
                        profile_id=profile_id,
                        pair_id=pair_id,
                        snapshot_id=snapshot_id,
                        caller=caller,
                        swap_mode="exact-in",
                        pmms=list(pmms),
                        output_dir=output_dir,
                        command=command,
                    )
                )

    return commands


def write_manifest(path: Path, commands: list[BenchmarkCommand]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([command.to_manifest_row() for command in commands], indent=2) + "\n")


def execute_command(command: BenchmarkCommand) -> None:
    command.output_dir.mkdir(parents=True, exist_ok=True)
    before = set(command.output_dir.glob("*.parquet"))
    subprocess.run(command.command, check=True)
    after = set(command.output_dir.glob("*.parquet"))
    created = after - before
    if not created:
        raise RuntimeError(f"command completed without producing a new parquet file: {command.shell()}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="smoke_offline", help="Profile id from cfg/benchmark_profiles.toml")
    parser.add_argument("--profiles", default="cfg/benchmark_profiles.toml")
    parser.add_argument("--pairs", default="cfg/pairs.toml")
    parser.add_argument("--amount-grids", default="cfg/amount_grids.toml")
    parser.add_argument("--manifest", help="Optional JSON manifest output path")
    parser.add_argument("--execute", action="store_true", help="Execute commands. Omit for dry-run planning.")
    parser.add_argument(
        "--cargo-arg",
        action="append",
        dest="cargo_args",
        help="Override cargo invocation. Repeat for each argument. Default: cargo run --quiet --",
    )
    args = parser.parse_args()

    cargo_args = args.cargo_args or ["cargo", "run", "--quiet", "--"]
    profiles_cfg, pairs, grids = load_configs(Path(args.profiles), Path(args.pairs), Path(args.amount_grids))
    commands = build_commands(profiles_cfg, pairs, grids, args.profile, cargo_args)

    if args.manifest:
        write_manifest(Path(args.manifest), commands)

    mode = "execute" if args.execute else "dry-run"
    print(f"profile {args.profile}: {len(commands)} command(s), mode={mode}")
    for command in commands:
        print(command.shell())
        if args.execute:
            execute_command(command)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
