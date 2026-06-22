# AGENTS.md

Guidance for Codex, OpenCode, and other coding agents working in this repository.

## Repository Purpose

`pmm-sim` is a Solana PropAMM simulation and benchmark environment. It uses LiteSVM to replay swaps against local account and program fixtures, compare PMM execution quality, and produce parquet datasets for market-structure analysis.

For the broader research architecture, read `ARCHITECT.md` before adding new ingestion, normalization, decoding, or reporting code.

## Default Agent Workflow

Prefer deterministic offline runs. Do not fetch live accounts, live programs, or live RPC data unless the user explicitly asks for it.

Use local fixtures with:

```text
--jit-accounts=false --jit-programs=false
```

Avoid these commands in sandboxed runs unless requested:

```text
pmm-sim fetch-accounts
pmm-sim fetch-programs
```

## Blessed Commands

Use the Makefile targets when possible:

```sh
make fmt-check
make clippy
make test-fast
make smoke-offline
make check
```

Equivalent raw commands:

```sh
cargo fmt --all -- --check
cargo clippy -- -D warnings
cargo test --lib
cargo run --quiet -- single --amount-in=1 --pmms=bisonfi --weights=100 --src-token=WSOL --dst-token=USDC --jit-accounts=false --jit-programs=false
```

Run `make check` before claiming that Rust changes are complete.

## Code Style

- Rust edition: 2024.
- Keep code formatted with `cargo fmt --all`.
- Treat clippy warnings as errors.
- Prefer small, explicit modules over hidden side effects.
- Preserve integer token amounts internally; derive UI decimals at the boundary.
- Keep program IDs, token mints, venue labels, and route labels in config or schema data, not scattered through analysis code.

## Data and Generated Files

- Local `.venv/`, generated plots, and newly generated parquet datasets are ignored by default.
- Do not overwrite raw source artifacts once the normalized architecture is introduced.
- If a dataset is intentionally promoted to a fixture, document why and force-add it explicitly.
- Do not commit credentials, RPC URLs containing secrets, API keys, or private wallet material.

## Testing Notes

- `cargo test --lib` is the fast default.
- `make smoke-offline` verifies that the CLI can execute against local fixtures without network access.
- Prefer fixture tests for decoders before large-scale transaction decoding.
- When adding market-structure analysis, keep quoted, simulated, and landed execution as separate tables.
