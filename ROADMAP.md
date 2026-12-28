# Roadmap

Vynax is organised into milestones with verifiable completion criteria. A
milestone is not done when the code is written; it is done when the stated
evidence exists and is public.

Durations are engineering-effort estimates for one experienced developer with
scientific support. They overlap, and they exclude open-ended research.

## Pillars

| Pillar | Objective | Priority |
|---|---|---|
| Scientific validation | Demonstrate improvements quantitatively | P0 |
| Performance | Increase computational throughput | P0 |
| Compatibility | Preserve existing Vina workflows | P0 |
| Physical realism | Improve the representation of interactions | P1 |
| Extensibility | Make new models cheap to introduce | P1 |
| Hardware acceleration | Support optional accelerators | P2 |

## Key performance indicators

Initial R&D targets, to be confirmed once the baseline exists.

| KPI | Target |
|---|---:|
| Legacy CLI compatibility on the defined tests | 100% |
| Python API compatibility on the defined tests | 100% |
| CPU throughput | ≥ 2× |
| Peak memory reduction | ≥ 20% |
| Significant scientific regressions in legacy mode | 0 |
| GPU speed-up on representative batches | ≥ 5× |
| Scientific features available on CPU | 100% |
| Releases with reproducible benchmarks | 100% |

Accuracy carries no a-priori percentage target. Fixing one in advance would
reward overfitting to the benchmark, which is the failure mode this project
exists to avoid.

---

## M0 — Repository and governance

**P0 · 2–3 days · `v0.1.0` track**

- [x] Public fork created from `forlilab/AutoDock-Vina`
- [x] Repository configured (default branch, description, topics, merge policy)
- [x] Baseline preserved and frozen at `v1.2.7` / `8eb4040`
- [x] Licence verified — Apache-2.0, upstream ships no `NOTICE`
- [x] Attribution and citations — `NOTICE`, `AUTHORS.md`, `CITATION.cff`, `UPSTREAM.md`
- [x] Third-party and dependency licensing — `THIRD_PARTY_NOTICES.md`
- [x] Initial `README.md`
- [x] Issue templates and pull request template
- [x] Security policy
- [x] `AGENTS.md`
- [x] GitHub labels
- [x] Milestones and initial backlog
- [x] Branch protection on `main` and `develop`

**Definition of done:** a public repository, correctly attributed, that still
builds and contains no scientific change whatsoever.

## M1 — Build and developer experience

**P0 · 1–2 weeks · `v0.1.0`**

- CMake build, replacing the hand-written makefiles
- Ninja as the default generator
- Unified `Makefile` entry point (`make build`, `make test`, `make doctor`, …)
- Debug and Release configurations
- Docker development environment
- GCC and Clang both supported and both in CI
- Sanitizers (ASan, UBSan, TSan)
- Static analysis (clang-tidy, cppcheck)
- Reproducible Python environment
- Compilation cache (ccache / sccache)
- Local documentation build

**Definition of done:** a developer who has never seen the repository can
build it and run the tests with a handful of documented commands.

## M2 — Independent benchmark framework

**P0 · 2–3 weeks · `v0.2.0`**

- Benchmark runner
- Engine adapters (Vina, AutoDock4, Vynax, external)
- Dataset registry with provenance, licence and commercial-use status
- Checksums and reproducible retrieval
- Versioned experiment configurations
- Scientific metrics
- Performance metrics
- Statistical analysis layer
- JSON, CSV and HTML export
- Initial dashboard

**Definition of done:** the framework compares upstream AutoDock Vina against
AutoDock4 without depending on any Vynax modification — it works even if
Vynax's own engine is deleted.

## M3 — Baseline and scientific regression

**P0 · 1–2 weeks · `v0.3.0`**

- Vina 1.2.7 frozen as the reference engine
- Initial CPU benchmark across the P0 datasets
- CLI and Python compatibility tests
- Numerical result tests
- Seed-to-seed variability analysis
- Initial scientific validation
- Regression thresholds defined and justified
- Public baseline report

**Definition of done:** reproducible results and a public, independent baseline
that a third party can re-run.

## M4 — CPU performance engineering

**P0 · 3–6 weeks · `v0.4.0`**

- CPU profiling
- Memory profiling
- Allocation reduction
- Data locality improvements
- SIMD optimisation
- Parallelisation and scheduling
- Batch-mode optimisation
- Resource reuse across runs
- LTO and PGO
- Scaling benchmarks

**Definition of done:** measured performance improvement with no scientific
regression beyond the agreed tolerances.

## M5 — Modular scientific architecture

**P1 · 2–4 weeks · `v0.5.0`**

- Separation of search from scoring
- Modular interfaces
- Isolated compute backends
- Vina, Vinardo and AD4 scoring behind the new interface
- Versioned scientific configurations
- Legacy mode
- Energy decomposition
- Diagnostics and structured logging

**Definition of done:** a new scientific model can be added without editing the
core indiscriminately.

## M6 — Hydration and solvation

**P1 · 4–8 weeks · `v0.6.0`, `v0.7.0`**

- Validate the inherited hydrated-docking protocol
- Structural water handling
- Water-mediated interactions
- Desolvation modelling
- Evaluation of implicit models
- Optional rescoring
- Dedicated benchmarks
- Accuracy-versus-cost analysis

**Definition of done:** documented experimental modes, with independent
validation and stated limits.

## M7 — Covalent docking

**P1 · 6–12 weeks · `v0.8.0`**

- Methodological review
- Compatibility study with existing workflows
- Definition of the scientific representation
- CPU support
- Integration with preparation interfaces
- Dedicated benchmarks
- Independent comparison against AutoDock4
- Documented interpretive limitations

**Definition of done:** validated on the declared metrics, with covalent *pose*
and chemical *reactivity* clearly distinguished.

## M8 — Advanced search and ensemble docking

**P2 · 4–8 weeks · `v0.9.0`**

- Adaptive search
- Convergence monitoring
- Ensemble docking
- Confidence estimation
- Robust ranking
- Uncertainty analysis
- Adaptive computational budget

## M9 — Optional GPU acceleration

**P2 · 12–24 weeks · `v1.1.0+`**

- Backend-independent architecture
- Optional CUDA backend
- CPU fallback, always
- Batch acceleration
- CPU/GPU numerical verification
- Hardware benchmarks
- HIP and SYCL evaluated afterwards

GPU is **not** a requirement for the stable `v1.0.0` release.

---

## Release plan

| Release | Objective |
|---|---|
| `v0.1.0` | Repository, build and initial compatibility |
| `v0.2.0` | Independent benchmark framework |
| `v0.3.0` | Scientific regression suite and baseline |
| `v0.4.0` | CPU performance optimisation |
| `v0.5.0` | Modular scoring architecture |
| `v0.6.0` | Hydration-aware docking |
| `v0.7.0` | Solvation models |
| `v0.8.0` | Covalent docking |
| `v0.9.0` | Advanced search and stabilisation |
| `v1.0.0` | Stable, validated CPU release |
| `v1.1.0+` | Optional GPU acceleration |

Version numbers are independent of AutoDock Vina's to avoid any ambiguity
about which engine a number refers to.

Every release ships: source, Linux binaries where available, checksums, an
SBOM, a changelog, a benchmark report, a scientific validation report, known
limitations, and the upstream version it corresponds to.

## First 90 days

| Days | Activity | Deliverable |
|---|---|---|
| 1–5 | Fork, licence, governance, backlog | Working repository |
| 6–15 | Build, Docker, CI, tests | `v0.1.0` |
| 16–30 | Benchmark framework | `v0.2.0` |
| 31–45 | Baseline and validation | `v0.3.0` |
| 46–65 | Profiling and CPU optimisation | Performance report |
| 66–75 | Performance consolidation | `v0.4.0` |
| 76–90 | Modular architecture | `v0.5.0` candidate |

Indicative, and expected to move with what the benchmarks actually show.
