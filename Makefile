# Vynax — one command per intention.
#
# This is a dispatcher. Build logic lives in CMakeLists.txt, everything else in
# scripts/. A Makefile that grows real logic recreates exactly the problem the
# CMake migration solved, so keep recipes here to a line or two.
#
# Targets that belong to a milestone that has not landed fail with a message
# saying so, rather than failing with a confusing error or, worse, silently
# doing nothing.

.DEFAULT_GOAL := help
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

BUILD_DIR    ?= build/cmake
BUILD_TYPE   ?= Release
GENERATOR    ?= Ninja
JOBS         ?= $(shell nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)
CMAKE_ARGS   ?=

CONFIGURE = cmake -S . -B "$(BUILD_DIR)" -G "$(GENERATOR)" \
            -DCMAKE_BUILD_TYPE=$(BUILD_TYPE) $(CMAKE_ARGS)

# A milestone target that does not exist yet.
define pending
	@printf '\033[33m%s\033[0m is not implemented yet — it lands in %s.\n' "$(1)" "$(2)"; \
	printf 'See ROADMAP.md and the open issues for that milestone.\n'; \
	exit 1
endef

.PHONY: help
help: ## Show this help
	@printf '\033[1mVynax\033[0m — make <target>\n\n'
	@awk 'BEGIN {FS = ":.*?## "} \
		/^[a-zA-Z0-9_-]+:.*?## / {printf "  \033[36m%-28s\033[0m %s\n", $$1, $$2} \
		/^##@/ {printf "\n\033[1m%s\033[0m\n", substr($$0, 5)}' $(MAKEFILE_LIST)
	@printf '\n  Variables: BUILD_TYPE=%s BUILD_DIR=%s GENERATOR=%s JOBS=%s\n\n' \
		"$(BUILD_TYPE)" "$(BUILD_DIR)" "$(GENERATOR)" "$(JOBS)"

##@ Environment

.PHONY: setup
setup: ## Install development dependencies
	@bash scripts/setup.sh

.PHONY: doctor
doctor: ## Check that the toolchain is usable
	@bash scripts/doctor.sh

##@ Build

.PHONY: configure
configure: ## Configure the build tree
	$(CONFIGURE)

.PHONY: build
build: configure ## Build (default: Release)
	cmake --build "$(BUILD_DIR)" --parallel $(JOBS)

.PHONY: release
release: ## Optimised build
	@$(MAKE) build BUILD_TYPE=Release

.PHONY: debug
debug: ## Debug build
	@$(MAKE) build BUILD_TYPE=Debug BUILD_DIR=build/cmake-debug

.PHONY: install
install: build ## Install into PREFIX (default /usr/local)
	cmake --install "$(BUILD_DIR)" $(if $(PREFIX),--prefix "$(PREFIX)",)

.PHONY: clean
clean: ## Remove build trees
	@rm -rf build/cmake build/cmake-debug build/cmake-* site/ coverage/
	@find build -name '*.o' -delete 2>/dev/null || true
	@rm -f build/linux/*/vina build/linux/*/vina_split 2>/dev/null || true
	@echo "cleaned"

##@ Validation

.PHONY: test
test: test-unit test-integration ## Run every available test suite

.PHONY: test-unit
test-unit: ## Unit tests (GoogleTest)
	@cmake -S . -B "$(BUILD_DIR)" -G "$(GENERATOR)" \
		-DCMAKE_BUILD_TYPE="$(BUILD_TYPE)" -DVYNAX_BUILD_TESTS=ON $(CMAKE_ARGS)
	@cmake --build "$(BUILD_DIR)" --target vynax_unit_tests --parallel $(JOBS)
	@ctest --test-dir "$(BUILD_DIR)" --output-on-failure -L unit

.PHONY: test-integration
test-integration: build ## End-to-end workflow tests
	@VYNAX_VINA="$(CURDIR)/$(BUILD_DIR)/vina" \
	 VYNAX_VINA_SPLIT="$(CURDIR)/$(BUILD_DIR)/vina_split" \
	 python3 -m pytest tests/integration -v $(PYTEST_ARGS)

.PHONY: test-regression
test-regression: build ## Numerical regression against the frozen baseline
	@python3 -m pytest tests/regression -q $(PYTEST_ARGS)

.PHONY: test-scientific
test-scientific: ## Pose accuracy, validity and ranking
	$(call pending,test-scientific,M3 — issue #50)

.PHONY: smoke
smoke: build ## Dock one known complex and check the engine runs
	@bash scripts/smoke.sh "$(BUILD_DIR)/vina"

.PHONY: check-determinism
check-determinism: build ## Verify output depends on the seed and nothing else
	@bash scripts/check-determinism.sh "$(BUILD_DIR)/vina"

.PHONY: check-parity
check-parity: build ## Compare this build against the upstream makefile build
	@$(MAKE) -C build/linux/release -j$(JOBS)
	@bash scripts/compare-engines.sh build/linux/release/vina "$(BUILD_DIR)/vina"

##@ Container

COMPOSE = docker compose -f docker/compose.yaml

.PHONY: docker-build
docker-build: ## Build the development image
	VYNAX_UID=$$(id -u) VYNAX_GID=$$(id -g) $(COMPOSE) build

.PHONY: docker-shell
docker-shell: docker-build ## Interactive shell in the development container
	VYNAX_UID=$$(id -u) VYNAX_GID=$$(id -g) $(COMPOSE) run --rm dev

.PHONY: docker-run
docker-run: docker-build ## Run a command in the container: make docker-run CMD="make build"
	VYNAX_UID=$$(id -u) VYNAX_GID=$$(id -g) $(COMPOSE) run --rm --no-TTY dev $(or $(CMD),make doctor build smoke)

.PHONY: docker-toolchain
docker-toolchain: docker-build ## Print the image's pinned toolchain versions
	@VYNAX_UID=$$(id -u) VYNAX_GID=$$(id -g) $(COMPOSE) run --rm --no-TTY dev cat /etc/vynax-toolchain

##@ Code quality

.PHONY: format
format: ## Format changed C++ lines and all Vynax Python
	@bash scripts/format.sh

.PHONY: format-all
format-all: ## Reformat the ENTIRE C++ tree — its own commit, never mixed in
	@bash scripts/format.sh --all

.PHONY: check-upstream
check-upstream: ## Report upstream commits since the frozen baseline
	@python3 scripts/upstream-drift.py

.PHONY: check-licences
check-licences: ## Licence allowlist and Apache-2.0 modification notices
	@python3 scripts/check-modification-notices.py
	@echo
	@python3 scripts/check-licenses.py

.PHONY: lint
lint: build ## Check formatting and run static analysis
	@bash scripts/lint.sh --build-dir "$(BUILD_DIR)"

.PHONY: lint-baseline
lint-baseline: build ## Re-record the accepted static-analysis findings
	@bash scripts/lint.sh --build-dir "$(BUILD_DIR)" --baseline

.PHONY: sanitize
sanitize: ## Build and exercise under ASan, UBSan and TSan
	@bash scripts/sanitize.sh $(SANITIZERS)

.PHONY: coverage
coverage: ## Measure test coverage (never benchmark a coverage build)
	@bash scripts/coverage.sh --build-dir build/cmake-coverage --output build/coverage

##@ Benchmarks

.PHONY: benchmark benchmark-quick benchmark-full benchmark-vina benchmark-ad4 \
        benchmark-compare benchmark-performance benchmark-accuracy benchmark-metrics \
        benchmark-reproducibility
benchmark: ## Default benchmark suite
	$(call pending,benchmark,M2 — the report layer, issue #26)
benchmark-smoke: ## Exercise the benchmark runner end to end (not a benchmark)
	@python3 benchmarks/runner/cli.py run \
		--config benchmarks/configurations/smoke.yaml --engine vynax

benchmark-metrics: ## Check the metric layer against its conformance tests
	@python3 -m pytest benchmarks/tests/test_rmsd.py benchmarks/tests/test_metrics.py \
		benchmarks/tests/test_analysis.py \
		benchmarks/tests/test_decision.py benchmarks/tests/test_performance.py \
		benchmarks/tests/test_validity.py -q

benchmark-datasets: ## Registered datasets, their licences and their state
	@python3 benchmarks/runner/cli.py dataset list

benchmark-policy: ## The declared split-overlap policy
	@python3 benchmarks/runner/cli.py dataset policy

benchmark-verify: ## Verify fetched datasets against the registry
	@python3 benchmarks/runner/cli.py dataset verify --all

benchmark-engines: ## List the engines the runner can drive
	@python3 benchmarks/runner/cli.py engines

benchmark-quick: ## Fast benchmark, PR-sized
	$(call pending,benchmark-quick,M2 — the dataset registry, issue #21)
benchmark-full: ## Release-grade benchmark, dedicated runner only
	$(call pending,benchmark-full,M2 — the report layer, issue #26)
benchmark-vina: ## Benchmark upstream AutoDock Vina 1.2.7
	$(call pending,benchmark-vina,M2 — a fetchable dataset, issue #21)
benchmark-ad4: ## Benchmark AutoDock4 (needs autodock4 and autogrid4 on PATH)
	@python3 benchmarks/runner/cli.py run \
		--config "$(or $(CONFIG),benchmarks/configurations/smoke.yaml)" \
		--engine autodock4
benchmark-compare: ## Is the difference between two runs real? REFERENCE=dir CANDIDATE=dir [MARGIN=endpoint=value]
	@if [ -z "$(REFERENCE)" ] || [ -z "$(CANDIDATE)" ]; then \
		echo "benchmark-compare compares two finished runs. Give it both:" >&2; \
		echo "  make benchmark-compare REFERENCE=benchmarks/results/a \\" >&2; \
		echo "                         CANDIDATE=benchmarks/results/b" >&2; \
		exit 2; \
	fi
	@python3 benchmarks/runner/cli.py compare \
		--reference $(REFERENCE) --candidate $(CANDIDATE) \
		$(foreach m,$(MARGIN),--margin $(m))
benchmark-performance: ## Timing, memory and scaling for a run. OUTPUT=dir
	@if [ -z "$(OUTPUT)" ]; then \
		echo "benchmark-performance reports on a finished run. Give it one:" >&2; \
		echo "  make benchmark-performance OUTPUT=benchmarks/results/smoke-vynax" >&2; \
		exit 2; \
	fi
	@python3 benchmarks/runner/cli.py performance --output $(OUTPUT) \
		$(if $(COST_PER_CPU_HOUR),--cost-per-cpu-hour $(COST_PER_CPU_HOUR))
benchmark-accuracy: ## Pose accuracy and physical validity
	$(call pending,benchmark-accuracy,M2 — a fetchable dataset with reference ligands, issue #21)
benchmark-reproducibility: ## Determinism and seed variability
	$(call pending,benchmark-reproducibility,M3 — issue #16)

##@ Profiling

.PHONY: profile profile-memory
profile: ## CPU profile
	$(call pending,profile,M4 — issue #27)
profile-memory: ## Memory profile
	$(call pending,profile-memory,M4 — issue #28)

##@ Documentation

.PHONY: docs docs-serve dist report
docs: ## Build the documentation site
	@bash scripts/docs.sh

docs-serve: ## Build the documentation site and serve it on localhost:8000
	@bash scripts/docs.sh --serve

dist: ## Assemble a release (dry run; pass VERSION=vX.Y.Z)
	@bash scripts/release.sh $(if $(VERSION),--version $(VERSION))

report: ## Build the benchmark report from RESULTS into OUTPUT
	@python3 benchmarks/runner/cli.py report \
		--results "$(or $(RESULTS),benchmarks/results/smoke-vynax)" \
		--output "$(or $(OUTPUT),build/report)"
