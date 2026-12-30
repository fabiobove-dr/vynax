<div align="center">

# Vynax

**A high-performance, scientifically validated molecular docking engine derived from AutoDock Vina.**

*Advancing open-source molecular docking through computational efficiency, physical realism, reproducibility and transparent scientific validation.*

[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Baseline](https://img.shields.io/badge/baseline-AutoDock%20Vina%20v1.2.7-6aa84f.svg)](UPSTREAM.md)
[![Status](https://img.shields.io/badge/status-pre--alpha-orange.svg)](ROADMAP.md)
[![Platform](https://img.shields.io/badge/platform-Linux-lightgrey.svg)](#installation)
[![Language](https://img.shields.io/badge/C%2B%2B-11%20to%2020-00599C.svg)](#architecture)

</div>

---

> [!IMPORTANT]
> **Vynax is pre-alpha and under active construction.** The engine is currently
> byte-for-byte AutoDock Vina 1.2.7 — no scientific change has been made yet,
> and that is deliberate. The first deliverable is an *independent benchmark
> framework*, so that every improvement claimed later can be measured against a
> frozen, public baseline. Until `v0.3.0`, use upstream AutoDock Vina for
> production work. See [Known limitations](#known-limitations) for findings
> about the inherited engine that apply to upstream too.

## Attribution

Vynax is an independent open-source fork of [AutoDock Vina](https://github.com/forlilab/AutoDock-Vina),
originally developed at The Scripps Research Institute.

This project builds upon the scientific and engineering contributions of the
original AutoDock Vina authors and contributors.

Vynax is independently maintained and is **not affiliated with or endorsed by**
the original AutoDock Vina developers or The Scripps Research Institute.

The original source code and applicable copyright notices are preserved under
the Apache License 2.0. See [`NOTICE`](NOTICE), [`AUTHORS.md`](AUTHORS.md) and
[`UPSTREAM.md`](UPSTREAM.md).

## Why this fork exists

AutoDock Vina is one of the most widely used docking engines in the world. It is
also, like most scientific software, difficult to improve with confidence:
there is no standing, public, reproducible measurement of what it currently
does, so there is no way to prove that a change made it better.

Vynax starts from the other end. Before changing any science, it builds the
instrument that can detect a change:

1. **Freeze** AutoDock Vina 1.2.7 as an immutable baseline.
2. **Measure** it — pose accuracy, physical validity, ranking, throughput,
   memory, reproducibility — on public datasets, with published confidence
   intervals.
3. **Only then** optimise and extend, with every claim traceable to a
   benchmark that anyone can re-run.

The guiding principle: **every improvement claimed must be measurable,
reproducible and independently verifiable.**

## Feature status

Nothing below is marked done until there is a public benchmark report backing
it.

| Capability | Status | Milestone |
|---|---|---|
| Vina, Vinardo and AD4 scoring functions | ✅ Inherited, unmodified | — |
| Multiple-ligand and batch docking | ✅ Inherited, unmodified | — |
| Macrocycle support | ✅ Inherited, unmodified | — |
| Hydrated docking protocol | ✅ Inherited, unvalidated | M6 |
| External AutoDock map I/O | ✅ Inherited, unmodified | — |
| Python bindings | ✅ Inherited, unmodified | — |
| CMake + Ninja build | ✅ Available | M1 |
| Reproducible dev container | ✅ Available | M1 |
| CI matrix, GCC and Clang | ✅ Available | M1 |
| Independent benchmark framework | 📋 Planned | M2 |
| Virtual screening enrichment metrics | 📋 Planned | M2 |
| Public baseline report | 📋 Planned | M3 |
| Scientific regression suite | 📋 Planned | M3 |
| CPU performance engineering | 📋 Planned | M4 |
| Modular scoring architecture | 📋 Planned | M5 |
| Hydration and solvation models | 🔬 Research | M6 |
| Covalent docking | 🔬 Research | M7 |
| Adaptive search, ensemble docking | 🔬 Research | M8 |
| Optional GPU acceleration | 🔬 Research | M9 |

✅ available · 🚧 in progress · 📋 planned · 🔬 research, feasibility not yet established

## Quick start

```bash
git clone https://github.com/fabiobove-dr/vynax.git
cd vynax
make setup     # install dependencies for your platform (asks first)
make doctor    # check the toolchain
make build     # configure and build, Release
make smoke     # dock a known complex and check the answer is sane
```

`make help` lists every target. Targets belonging to a milestone that has not
landed fail with a message saying which one, rather than failing obscurely.

For a build that is comparable to anyone else's, use the pinned container:

```bash
make docker-run CMD="make build smoke"
```

The upstream makefiles under `build/linux/`, `build/mac/` and `build/windows/`
still work and are kept until CI has run on CMake for a while. Both produce
bit-identical results; see [#7](https://github.com/fabiobove-dr/vynax/issues/7).

Docking a ligand, unchanged from Vina:

```bash
./vina --receptor receptor.pdbqt --ligand ligand.pdbqt \
       --center_x 11.0 --center_y 90.0 --center_z 57.0 \
       --size_x 20 --size_y 20 --size_z 20 \
       --exhaustiveness 32 --seed 42 \
       --out docked.pdbqt
```

Python, unchanged from Vina:

```python
from vina import Vina

v = Vina(sf_name="vina", seed=42)
v.set_receptor("receptor.pdbqt")
v.set_ligand_from_file("ligand.pdbqt")
v.compute_vina_maps(center=[11.0, 90.0, 57.0], box_size=[20, 20, 20])
v.dock(exhaustiveness=32, n_poses=20)
v.write_poses("docked.pdbqt", n_poses=5, overwrite=True)
```

## Installation

**Requirements**

| | |
|---|---|
| OS | Linux (primary). macOS best-effort. Windows unsupported. |
| Compiler | GCC 11+ or Clang 14+ (C++11) |
| CMake | 3.20+, with Ninja recommended |
| Boost | 1.74+ — `system`, `thread`, `serialization`, `filesystem`, `program_options` |
| Python | 3.10+ (bindings and tooling) |
| SWIG | 4.0+ (bindings only) |

```bash
# Debian / Ubuntu
sudo apt install build-essential libboost-all-dev swig python3-dev
```

`make doctor` reports what is present and what is missing. If Boost is not in
a standard location, point CMake at it:

```bash
make build CMAKE_ARGS="-DBOOST_ROOT=/path/to/boost"
```

Useful build variables: `BUILD_TYPE` (Release, Debug, RelWithDebInfo),
`BUILD_DIR`, `GENERATOR`, `JOBS`. Sanitizer and coverage builds are configured
through `CMAKE_ARGS`, for example
`CMAKE_ARGS="-DVYNAX_SANITIZER=address+undefined"`.

## Compatibility

Compatibility with AutoDock Vina is a **release-blocking requirement**, not a
goal. The targets are:

- **100%** of the defined legacy CLI compatibility tests pass.
- **100%** of the defined Python API compatibility tests pass.
- **Zero** significant scientific regressions in legacy mode.

Legacy mode is the default. Any future behaviour that deviates from Vina 1.2.7
is opt-in, documented, and benchmarked before it ships.

Compatibility is verified by the regression suite from M3 onward; until then
it follows from the engine being unmodified.

One distinction the suite has to make carefully: the Python bindings and the
PDBQT remarks round to three decimals, so identical *text* does not prove
identical *computation*. Bitwise engine parity and rounded output parity are
tested as two separate claims
([#60](https://github.com/fabiobove-dr/vynax/issues/60)).

## Benchmarks and scientific validation

Vynax ships its benchmark framework **in this repository**, and it is designed
to run without Vynax: it drives any docking executable through an adapter, so
the comparison between AutoDock Vina, AutoDock4 and Vynax does not depend on
Vynax's own code being correct.

**Reference engines:** AutoDock Vina 1.2.7 (frozen), AutoDock Vina upstream,
AutoDock4, and — later — QuickVina 2, GNINA, AutoDock-GPU, Vina-GPU.
None is redistributed; each is invoked as an external process. See
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

**Datasets:** Astex Diverse Set, PoseBusters, CASF-2016, PDBbind, LIT-PCBA,
CrossDocked2020, CovDocker, DUD-E. Each is recorded in a registry with its
source, checksum, licence and commercial-use status, and is split into
regression / development / validation / holdout sets so that tuning cannot
silently contaminate the final evaluation. Freezing a split is not by itself
enough — the same structure appears in different archives under different
identifiers, so the splits are also audited for duplicate complexes and for
target and scaffold leakage
([#63](https://github.com/fabiobove-dr/vynax/issues/63)).

**Metrics:** top-1 and top-5 symmetry-corrected RMSD, PoseBusters validity,
Spearman and Kendall ranking correlation, Pearson / RMSE / MAE on affinity,
EF1% / EF5% / BEDROC / PR-AUC on screening, seed-to-seed variability, failure
rate, wall-clock and CPU time, p50/p95/p99 latency, peak RSS, allocation count,
cache misses and parallel efficiency.

Metrics get conformance tests of their own before they are used to judge
anything, because the usual way a docking benchmark goes wrong is a metric that
is quietly measuring the wrong thing:

- **Reference frames.** RDKit's `GetBestRMS` aligns the probe molecule and
  mutates it in place, which can turn an incorrect pose into a correct-looking
  one. Vina's own reported RMSD bounds compare each pose against *its own best
  pose*, not against the crystal structure. Neither is a pose-accuracy
  measurement, and treating either as one is a silent, systematic error
  ([#56](https://github.com/fabiobove-dr/vynax/issues/56)).
- **Repeatability is not accuracy.** A reproducible wrong pose has excellent
  dispersion. Pose repeatability across independent seeds is reported
  separately from distance to the crystal structure, never folded into it
  ([#65](https://github.com/fabiobove-dr/vynax/issues/65)).
- **Screening is its own question.** Pose recovery and affinity correlation
  cannot demonstrate early retrieval of known actives, so enrichment is
  measured by an independent, tie-aware evaluator — ties at the decision
  boundary are where enrichment metrics are most often overstated
  ([#64](https://github.com/fabiobove-dr/vynax/issues/64)).
- **Failures must be detected, not inferred.** Batch mode skips malformed
  ligands and continues, and an exit status cannot certify each requested
  result. Reusing an output directory can credit a stale pose file to a run
  that actually failed
  ([#59](https://github.com/fabiobove-dr/vynax/issues/59)).

**Statistical protocol:** documented hardware and compiler flags, engine SHAs,
versioned datasets and configurations, repeated runs with fixed seeds, 95%
confidence intervals, paired analysis on identical complexes, explicit failure
accounting, and comparison at both equal time and equal accuracy.

Two refinements that the first draft of this protocol got wrong, and which are
decided *before* any holdout result is looked at:

- **Overlapping confidence intervals do not mean "no difference".** Paired
  outcomes can have strongly overlapping marginal intervals and a precisely
  estimated non-zero difference. The decision rule is a paired
  non-inferiority test on the differences, not a visual comparison of two
  error bars. Repeated seeds within a complex are correlated and are not
  counted as independent observations, which would otherwise inflate precision
  ([#61](https://github.com/fabiobove-dr/vynax/issues/61)).
- **Equal effort is not equal cost.** Vina's `exhaustiveness` sets a task
  count and `max_evals` is checked per task, so neither is a shared wall-time
  budget across engines. Speed-up claims are made at matched CPU cost *and* at
  matched pose accuracy, with the budget definition stated
  ([#62](https://github.com/fabiobove-dr/vynax/issues/62)).

No performance or accuracy numbers are published in this README until the
baseline report exists. When it does, it will live at
[fabiobove-dr.github.io/vynax](https://fabiobove-dr.github.io/vynax/).

That site is live now, without the numbers. The two pages worth reading first
are [what is verified](https://fabiobove-dr.github.io/vynax/verification/),
which lists every claim the project currently makes with the command that
checks it and an explicit list of what is *not* checked, and
[known limitations](https://fabiobove-dr.github.io/vynax/limitations/).

## Known limitations

Findings about the **inherited** AutoDock Vina 1.2.7 engine, confirmed in this
repository. None of them is a Vynax regression — Vynax has not changed the
engine — and none is yet fixed here. They are listed because anyone relying on
the behaviour should know.

| Finding | Impact | Status |
|---|---|---|
| `--randomize_only` ignores an explicit `--seed` | Reproduced. `Vina::randomize` calls `generate_seed()` with its default of `0`, which selects `auto_seed()` instead of the stored seed. Three runs at `--seed 42` give three different conformers, and the log reports the substituted seed as if it were the requested one. Ordinary docking is unaffected and remains bit-reproducible. | [#57](https://github.com/fabiobove-dr/vynax/issues/57) |
| Pose merging uses a hard-coded 2 Å threshold | `parallel_mc` replaces the requested `min_rmsd` with 2 Å when merging task outputs, and the later filter cannot restore candidates already discarded. The CLI default is 1 Å. Whether this is an intentional search heuristic or a CLI contract mismatch is unresolved, and the effect on top-5 coverage is unmeasured. | [#58](https://github.com/fabiobove-dr/vynax/issues/58) |
| Four macrocycle atom types get another type's radius | `xs_vdw_radii` and `xs_vinardo_vdw_radii` are written with the ring-closure carbons grouped, while the `XS_TYPE_*` constants that index them interleave the glue atoms. `G0` and `G1` receive a carbon's radius instead of none; `C_H_CG3` and `C_P_CG3` receive none instead of a carbon's. These types are assigned to real atoms during macrocycle docking, and the radius feeds `optimal_distance`, which every scoring term is built on. **If you dock macrocycles, this affects your results.** Still present in `upstream/develop`. `-DVYNAX_FIX_MACROCYCLE_RADII=ON` builds the corrected order; it is off by default because nobody has yet measured what correcting it does. | [#70](https://github.com/fabiobove-dr/vynax/issues/70) |
| Text output cannot establish bitwise parity | The Python bindings round coordinates, energies and scores to three decimals, and PDBQT remarks format energies the same way. Identical text does not imply identical computation, so engine parity and output parity are tested separately. | [#60](https://github.com/fabiobove-dr/vynax/issues/60) |

Verified reproducible, on the other hand: ordinary docking at a fixed `--seed`
is bit-identical across repeated runs and across 1, 2, 4 and 8 threads, and
the CMake build reproduces the upstream makefile build byte for byte.

## Architecture

The engine is being refactored gradually. The target shape separates search
from scoring from physics from the compute backend, so a new model can be added
without touching the core.

```
          CLI ──┐
       Python ──┼──▶  Public API  ──▶  Docking Core
          C++ ──┘                           │
                     ┌──────────────┬───────┴───────┬──────────────┐
                     ▼              ▼               ▼              ▼
                  Search         Scoring        Physics        Backends
                     │              │               │              │
              legacy │ adaptive     │ vina          │ hydration    │ cpu reference
                                    │ vinardo       │ solvation    │ cpu optimised
                                    │ ad4           │ covalent     │ gpu optional
```

Every scientific capability must be available on CPU. GPU is an optimisation,
never a requirement — including for `v1.0.0`.

| Area | Technology |
|---|---|
| Core | C++ (C++11 today, migrating progressively to C++20) |
| Build | CMake + Ninja |
| Compilers | GCC, Clang |
| Bindings | SWIG (pybind11 only if measurably better) |
| Testing | GoogleTest, pytest |
| Benchmarking | Google Benchmark, Polars, Plotly |
| Profiling | perf, Valgrind |
| Analysis | clang-tidy, cppcheck, sanitizers |
| Docs | MkDocs + Doxygen |
| CI | GitHub Actions |

## Roadmap

| Release | Objective |
|---|---|
| `v0.1.0` | Repository, build system, developer experience |
| `v0.2.0` | Independent benchmark framework |
| `v0.3.0` | Frozen baseline and scientific regression suite |
| `v0.4.0` | CPU performance optimisation |
| `v0.5.0` | Modular scoring architecture |
| `v0.6.0` | Hydration-aware docking |
| `v0.7.0` | Solvation models |
| `v0.8.0` | Covalent docking |
| `v0.9.0` | Advanced search and stabilisation |
| `v1.0.0` | Stable, validated, CPU-only release |
| `v1.1.0+` | Optional GPU acceleration |

Full detail, with milestone definitions of done, in [`ROADMAP.md`](ROADMAP.md).

## Contributing

Contributions are welcome. Three rules matter more than the rest:

1. **One kind of change per pull request.** Refactoring, optimisation and
   scientific change are never mixed — otherwise the benchmark cannot attribute
   the effect.
2. **A performance claim needs a benchmark.** A scientific claim needs a
   benchmark and a confidence interval.
3. **Never copy GPL code into this repository.** AutoDock4 is a reference
   executable, not a source of source.

See [`CONTRIBUTING.md`](CONTRIBUTING.md). If you are an AI coding agent, read
[`AGENTS.md`](AGENTS.md) first — it is written for you.

## Citations

**Using Vynax does not replace citing AutoDock Vina.** The science Vynax runs
today is theirs.

- J. Eberhardt, D. Santos-Martins, A. F. Tillack, and S. Forli (2021).
  *AutoDock Vina 1.2.0: New Docking Methods, Expanded Force Field, and Python
  Bindings.* Journal of Chemical Information and Modeling.
  [doi:10.1021/acs.jcim.1c00203](https://doi.org/10.1021/acs.jcim.1c00203)
- O. Trott and A. J. Olson (2010). *AutoDock Vina: improving the speed and
  accuracy of docking with a new scoring function, efficient optimization, and
  multithreading.* Journal of Computational Chemistry, 31(2), 455–461.
  [doi:10.1002/jcc.21334](https://doi.org/10.1002/jcc.21334)

To cite Vynax itself, see [`CITATION.cff`](CITATION.cff).

## License

Apache License 2.0. See [`LICENSE`](LICENSE), [`NOTICE`](NOTICE) and
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Acknowledgements

To Dr. Oleg Trott, who designed and implemented AutoDock Vina; to the Forli Lab
at The Scripps Research Institute, who have maintained and advanced it; and to
every contributor to the upstream project. Vynax is a fork, which means all of
the hard parts were solved by someone else first.
