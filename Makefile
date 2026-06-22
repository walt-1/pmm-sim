CARGO ?= cargo

.PHONY: check fmt fmt-check clippy test-fast smoke-offline build-release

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
