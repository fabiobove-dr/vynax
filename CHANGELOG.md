# Changelog

All notable changes to Vynax are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html)
with a version line **independent of AutoDock Vina's**.

Changes that affect numerical output are marked **🔬 scientific** and are also
recorded in the divergence table in [`UPSTREAM.md`](UPSTREAM.md).

## [Unreleased]

### Fixed

- A missing search space read uninitialised memory and could produce a
  successful-looking run (#75). `src/main/main.cpp` declared the six box
  parameters uninitialised and never checked that they had been given, even
  though `--help` labels the section "Search space (required)". What followed
  depended on the stack: usually the run failed, but on one CI runner it wrote
  nine poses with affinities around 1.4e8 kcal/mol and exited 0 -- a
  result-shaped file from a run that measured nothing. The parameters are now
  initialised at their declaration and validated before the engine is
  constructed, so nothing is written; the error names the arguments that are
  missing. `--maps` and `--autobox` are unaffected, except that `--autobox`
  no longer appears to excuse a missing box where it was being ignored
  anyway -- full docking, and batch mode at any setting. Valid input is
  unchanged: parity and determinism both still pass bit-identically.

- `--seed` was discarded by ligand randomization (#57). `Vina::randomize`
  called `generate_seed()` with its default argument of 0, which means "choose
  one for me" and returns `auto_seed()` from the process id and the clock, so
  `--randomize_only --seed N` produced a different starting conformer on every
  run while appearing reproducible -- a benchmark could record a seed that did
  not generate its own conformer. It now uses `m_seed`, as `global_search`
  already did. Docking output is unchanged and verified byte-identical against
  the pre-fix engine. A caller who passes no seed still gets an automatic one,
  logged as before; repeated calls on one `Vina` object now repeat the same
  conformer, matching `global_search`. **This changes the output of every
  `--randomize_only` run made with an explicit seed.** First divergence from
  upstream v1.2.7 -- see `UPSTREAM.md`.

- Peak RSS was the runner's memory, not the engine's (#24, found while adding
  #23). `wait4`'s `ru_maxrss` for a child is floored by the parent's own peak
  RSS and is not reset by `exec` — on Linux 6.14, with the parent holding
  300 MB, `/bin/true` came back as 318672 kB. `posix_spawn`, plain `fork` and
  `preexec_fn` all behave the same way, so it cannot be spawned around. Peak
  RSS now comes from `VmHWM` in `/proc/<pid>/status`, sampled on the poll that
  already happens; `ru_maxrss` is not recorded at all, and a process too short
  to sample reports no figure rather than a guessed one.

### Added

- Regression tests pinning the determinism of `--seed`, including the one path
  where it does not hold (#57). `Vina::randomize` calls `generate_seed()` with
  its default argument of 0, which means "pick one for me", so an explicit
  seed is discarded and `--randomize_only` is not reproducible while appearing
  to be. The tests assert the inherited behaviour so it cannot change
  unnoticed; the fix is a separate pull request, as #57 asks.

- Paired non-inferiority decisions, and a bootstrap that knows repeated seeds
  are not extra complexes (#61). `benchmarks/analysis/decision.py` takes a
  `Protocol` -- endpoint, direction, weighting, margin, alpha -- declared
  before the data is read, and returns `superior`, `non-inferior`,
  `equivalent`, `inferior` or `inconclusive`. Resampling is over independent
  units with all their rows attached, so eight seeds of one complex count as
  one complex and `effective_n` reports units rather than rows; `cluster_of`
  moves the unit up to the target when the claim is about generalising to new
  targets. `inconclusive` is reported as absence of evidence and is never
  collapsed into `equivalent`. Reachable as
  `make benchmark-compare ... MARGIN=affinity=0.2`.

- CMake build replacing the hand-written per-platform makefiles, with
  sanitizer, coverage and LTO configurations, and configure-time rejection of
  `-ffast-math` and the other flags that silently change docking results (#7).
- Top-level `Makefile` providing the documented command surface; targets whose
  milestone has not landed fail naming that milestone and its issue (#8).
- `scripts/doctor.sh`, `scripts/setup.sh`, `scripts/smoke.sh`.
- Reproducible development container, base image pinned by digest, recording
  its own toolchain at `/etc/vynax-toolchain` for benchmark provenance (#9).
- `build.yml`: GCC and Clang x Debug and Release, plus a job asserting the
  CMake build still matches the upstream makefile build, and a job building
  and smoke-testing the development image (#10).
- `scripts/compare-engines.sh` and `scripts/check-determinism.sh`, with
  `make check-parity` and `make check-determinism`.
- `sanitizers.yml` (ASan+UBSan, TSan) and `static-analysis.yml`
  (clang-tidy, cppcheck, formatting), the latter against a reviewed baseline
  of pre-existing findings and run inside the pinned development container,
  because clang-tidy's findings are not stable across its own releases (#11).
- GoogleTest unit suite under `tests/unit/`, wired to `make test-unit` and run
  in every CI matrix cell. 41 tests covering the Vina scoring terms,
  quaternions, triangular matrix indexing and XS atom typing, asserting exact
  values so that a change in the last bit cannot pass unnoticed (#13).
- `make test-regression` now exists: 25 fixed-seed cases compared against a
  stored baseline, bit-exact and with no tolerance knob, in five minutes.
  Covers rigid, flexible, macrocyclic, multi-ligand and batch docking, Vina /
  Vinardo / AD4 scoring, and the three modes with no Monte Carlo in them.
  Energies are stored in full and geometry as a per-pose digest, so a pose that
  moves without its score changing is still caught. Three comparisons are
  between cases rather than against the baseline — thread independence, the
  `--randomize_only` seed, and case/baseline coverage — because a baseline
  alone cannot catch a regression that arrives with a re-recorded baseline.
  Measured sensitivity: a `1e-5` change to one van der Waals radius moves 3 of
  4 sampled cases (#14).
- `VYNAX_FIX_MACROCYCLE_RADII` (CMake, **OFF by default**): builds the
  macrocycle radius tables in the order their own `XS_TYPE_*` constants use.
  Upstream writes the eight ring-closure carbons grouped and the four glue
  atoms after, while the constants interleave them, so four types read another
  type's van der Waals radius — `G0` and `G1` get a carbon's, `C_H_CG3` and
  `C_P_CG3` get none. Those types are assigned to real atoms during macrocycle
  docking and the radius feeds `optimal_distance`, which every scoring term is
  built on. Exactly four values move and no others, verified by printing both
  tables. Still present in `upstream/develop`. **The default is unchanged and
  stays bit-identical** (`check-parity` and `check-determinism` pass); moving it
  needs a paired macrocycle measurement that no available dataset permits, so
  the option exists to make that measurement possible rather than to claim it
  was made (#70).
- **Fixed:** the binary no longer claims to be an AutoDock Vina release that
  does not exist. `git describe` follows Vynax's tags while the version string
  was hardcoded to upstream's name, so tagging Vynax v0.1.0 would have put
  `AutoDock Vina v0.1.0` in the header of every log and every output file — the
  exact string a reader uses to attribute a result — and inverted the real
  relationship, since Vynax 0.1.0 is built *on* AutoDock Vina 1.2.7. It now
  reports `Vynax v0.1.0-rc1 (AutoDock Vina 1.2.7)`, and `vina_split` matches.
  The baseline is a compile-time constant in both builds, not a `git describe`.
  This changes output, in the version line only: `make check-parity` and
  `make check-determinism` pass with identical docking results on four
  configurations. This blocked the first release (#77).
- Virtual screening enrichment (`benchmarks/scientific/screening.py`): EF at
  declared fractions, ROC AUC, average precision, precision/recall at a budget,
  macro-averaged per target. **Tie-aware throughout.** Docking scores are
  reported to two decimals, so a large library produces large tied groups, and
  sorting them puts the input file's layout at the top of the ranking — a
  failure that is silent, reproducible and flattering. Every metric is
  permutation invariant, and enrichment reports an optimistic and a pessimistic
  bound rather than a midpoint, because when they differ the ranking does not
  determine the metric. Failed runs stay in the denominator ranked last,
  unlabelled compounds are excluded and counted rather than treated as decoys,
  duplicate compound IDs are refused, one-class targets are undefined rather
  than zero, and no API selects anything by label (#64).
- DUD-E licence review: <https://dude.docking.org/terms> grants nothing — it
  carries only a copyright line, and the homepage's "free to use" is prose.
  Recorded as `commercial_use: unclear`, a new state distinct from
  `unreviewed` because somebody looked, and `dataset fetch` refuses it with no
  override flag.
- Cross-dataset split audit (`benchmarks/datasets/leakage.py`). Different
  archives hold the same structure under different identifiers, so a complex
  can be in development in one dataset and holdout in another with nothing
  looking wrong; matching is on case-folded identifiers. Overlap kinds are
  kept apart — exact duplicate, same structure, related target, shared
  scaffold — because collapsing them forces one threshold onto three claims.
  **The policy is declared in advance and versioned**, zero is the default so
  forgetting a rule fails closed, allowances are counts rather than fractions,
  and no rule may involve holdout. `enforce` stops a run before it starts.
  The publishable report carries **counts, not identifiers**: a list of
  structures shared between two datasets is content derived from archives that
  are not licensed for redistribution (#63).
- Matched-cost and matched-quality comparison (`benchmarks/analysis/frontier.py`).
  **The fastest low-quality run cannot win a matched-quality comparison**: an
  engine whose measured points never reach the target returns `Unreachable`
  rather than its cheapest point. No extrapolation beyond measured support —
  a budget grid produces points, not a curve, and a target outside the
  observed range is reported as unreachable with the range attached. Cost is
  always measured, never a requested parameter, since `--exhaustiveness` and
  `ga_num_evals` are settings of different searches. Wall and CPU time are
  distinct, and cold setup, warm reuse and end-to-end are never summed.
  Overlapping intervals decide nothing (#62).
- Experiment configurations gained `order_seed`, which interleaves the job
  order reproducibly. The fixed order runs each condition's repetitions
  together, so drift over a long timing campaign is charged to whatever ran
  late rather than spread across everything (#62).
- AutoDock4 and AutoGrid4 adapters (`benchmarks/engines/autodock4.py`), driven
  as **external executables only** — GPL-2.0, never incorporated, located on
  the host. AutoGrid4 and AutoDock4 run as two separately timed steps (`maps`
  and `docking`), because a docking speed-up that doubles map generation is not
  a speed-up. Both of AutoDock4's seeds are fixed, since its default
  `seed pid time` makes every run irreproducible. Vina's `--exhaustiveness` is
  deliberately **not** translated into AutoDock4's GA parameters: there is no
  principled conversion, so each engine runs at its published defaults and
  equal-effort comparison is done at equal wall-clock time where it can be
  seen. The adapter reports `adapter_validated: false` in every manifest until
  a published AutoDock4 result has been reproduced with it (#20).
- The adapter contract gained an optional `steps()`, so an engine that needs
  more than one process has each timed under its own name. Single-process
  adapters are unchanged.
- Benchmark reports (`benchmarks/reports/`): `make report` produces JSON, CSV,
  a self-contained HTML report and the history dashboard from a results
  directory, with full provenance in all three formats. The **CSV repeats its
  identifying columns on every row**, because a `#` preamble does not survive a
  spreadsheet or a copy-paste. Plotly is inlined rather than loaded from a CDN,
  so a report opens offline years later. The dashboard **draws no trend line
  below three recorded runs** and says how many it is showing; with none it
  renders a page saying it is not a result. Runs are keyed by the engine
  binary's SHA-256, not its version string (#26).
- Scientific metric layer (`benchmarks/scientific/`): symmetry-corrected,
  fixed-frame heavy-atom pose RMSD; success rates at 1.0, 2.0 and 2.5 Å with
  Wilson confidence intervals; top-N using the engine's own ranking; Spearman,
  Kendall and Pearson with paired bootstrap intervals; RMSE and MAE. **RMSD
  never aligns the pose onto the reference** — RDKit's `GetBestRMS` scores a
  pose 5 Å away as 0.0 Å and mutates the molecule it is given, which a test
  asserts directly so the implementation cannot be "simplified" into it.
  Failures count in the denominator of every success rate (#22, #56).
- Statistical analysis layer (`benchmarks/analysis/`) and `vynax-bench
  compare`, wired to `make benchmark-compare`: paired bootstrap confidence
  intervals, Wilcoxon signed-rank, Benjamini-Hochberg across the family of
  metrics, and a verdict of improvement, regression or **indistinguishable**
  — named only when the interval excludes zero *and* the corrected p-value is
  at or below 0.05, and never below six paired complexes, where a two-sided
  Wilcoxon test cannot reach 0.05 whatever the data. Pairing's own bias is
  measured rather than assumed away: discordant failures are counted and
  tested with an exact binomial, and a lopsided comparison is reported
  `CONFOUNDED` with its effect still printed (#25).
- Partial-failure and stale-artefact detection in the benchmark runner (#59).
  Every attempt now runs in its own empty directory, which closes the oldest
  silent lie in batch docking: an attempt that crashed before writing anything,
  sitting beside the previous attempt's pose file, and being credited with it.
  `requested.jsonl` records what was asked for before anything runs, and the
  run reconciles it against what was recorded — missing, unexpected and
  duplicate rows are named, attempted and successful throughput are reported
  separately, and the run exits non-zero when the results do not describe the
  run that was requested. Resuming into a directory whose manifest disagrees on
  the experiment, the dataset version or the engine binary's SHA-256 is
  refused, and `--no-resume` discards the old rows instead of appending to
  them.
- Performance metric layer (`benchmarks/performance/`) and `vynax-bench
  performance`, wired to `make benchmark-performance` (#24). Each job is now
  launched and reaped with `os.wait4`, so CPU time and peak RSS are the
  kernel's figures for **that** child rather than a stopwatch reading:
  differencing `getrusage(RUSAGE_CHILDREN)` would have reported the largest
  earlier job's memory for every smaller one. Latency is reported as p50, p95
  and p99 per phase, never summed and never as a mean. Parallel efficiency is
  paired per complex against its own one-core time, enabled by `cpu:` now
  accepting a list of core counts. Cost is CPU-hours per 1000 ligands over
  attempts, with no default price. Hardware counters via `perf` are opt-in
  (`--perf`), probed once, and recorded in the manifest as collected or
  unavailable.
- Physical validity checking via PoseBusters (`benchmarks/scientific/
  validity.py`), with per-check failure rates reported worst-first and the
  combined **accurate *and* valid** rate as the headline (#23). Accuracy and
  validity must hold on the **same** pose: a complex whose rank 1 is accurate
  but impossible and whose rank 2 is valid but 6 Å away is not a hit, however
  flattering the two separate rates look. PoseBusters' `redock` configuration
  is refused, because it adds its own RMSD column and two RMSD definitions in
  one report is how a benchmark comes to answer a question nobody asked. A
  pose that would not load is reported as unassessable rather than as
  physically invalid — a parser bug and bad chemistry have different fixes.
- Benchmark dataset registry (`benchmarks/datasets/`), recording source,
  version, checksum, licence, commercial-use status and split assignment for
  each dataset, with fetch and verification tooling. **Vynax redistributes no
  dataset**: those behind a registration or an agreement are recorded with
  retrieval instructions, and the fetcher refuses to scrape around one. An
  archive with no recorded checksum **fails** verification rather than passing,
  because a result from a file nobody can identify is not reproducible. The
  holdout split takes an explicit `--i-am-reporting-final-results` to touch.
  Licence reviews for PoseBusters, Astex and CASF-2016 are recorded with their
  evidence; PDBbind and DUD-E are marked unreviewed, and fetching an unreviewed
  dataset requires acknowledging that (#21).
- Benchmark runner (`benchmarks/`), the first piece of the independent
  benchmark framework. `vynax-bench run --config … --engine …` executes a
  versioned YAML experiment against any docking executable through an adapter,
  recording hardware, toolchain, binary SHA-256, seeds, per-phase timings and
  every outcome. Six distinct outcomes — a crash, a timeout and an empty result
  are three different things. Nothing is ever silently retried, because a retry
  hides a determinism bug. Resumable: results are appended one JSON object per
  line, so an interrupted run loses at most the job in flight.
  **Verified to work with the Vynax engine deleted**, driving a docking binary
  copied in as a black box (#19).
- `scripts/upstream-drift.py` and a weekly `upstream-check.yml`, reporting how
  far AutoDock Vina has moved since the frozen baseline and maintaining a
  single tracking issue rather than opening one a week. Commits touching
  scoring, search or parsing are listed separately, because those cannot be
  integrated without a scientific regression run. It never merges anything.
  First run: 28 commits ahead, one of them touching `src/lib/precalculate.h`
  (#4).
- `scripts/check-licenses.py`, enforcing that nothing with a copyleft licence
  is linked into the engine. It checks the declared manifest in
  `.github/licenses-allowed.yml` against **what the binary is actually linked
  against**, via the SBOM, so an undeclared dependency fails CI rather than
  being discovered at release. It also requires every declared component to
  appear in `THIRD_PARTY_NOTICES.md` (#3).
- `scripts/check-modification-notices.py`, enforcing Apache-2.0 §4(b): an
  inherited file that differs from the frozen baseline must carry a Vynax
  modification notice. `--fix` inserts one below the original header, never
  replacing it. Wired into `license-check.yml`, with `make check-licences` for
  both checks locally (#2).
- Release process: `scripts/release.sh` assembles a source archive, static
  Linux binaries, a CycloneDX SBOM, checksums, release notes with provenance,
  and the known limitations, behind preflight gates that refuse a release which
  cannot be reproduced. `make dist` dry-runs it; a tag triggers
  `.github/workflows/release.yml`. **A final release without a benchmark report
  is refused**, so no final release can be cut until M2 lands — the rule
  working rather than a gap. Verification is a hard gate and runs against the
  binary being shipped: deterministic across thread counts, and byte-identical
  to the upstream makefile build (#51).
- `scripts/sbom.py`, generating CycloneDX 1.5 from what the binary is actually
  linked against rather than from what the build files declare (#51).
- Documentation site built with MkDocs and Material, published to
  <https://fabiobove-dr.github.io/vynax/> from `main`, with a Doxygen C++
  reference folded in. The command-line page is generated from the built
  binary rather than written by hand, so it cannot drift from it. Upstream's
  Sphinx tutorials are linked with attribution rather than rewritten: the
  engine is byte-identical, so they are already correct (#48).
- `make coverage`, producing HTML, LCOV and JSON from gcovr plus a Python
  report, with a CI job that publishes the report and comments the per-file
  delta on pull requests. Reported, never gated: a threshold imposed before
  the suite is grown produces tests written for the metric (#18).
- pytest integration suite under `tests/integration/`, wired to
  `make test-integration` and run in CI inside the pinned container. 37 tests
  in about two minutes covering rigid, flexible, macrocycle, multi-ligand,
  batch, hydrated and external-map workflows, `vina_split`, the Python
  bindings, and what the engine does with input it cannot use. Structural
  assertions only — energies belong to the regression suite (#17).
- `.clang-format`, `.clang-tidy`, `pyproject.toml` with Ruff, pinned
  `requirements-dev.txt`, optional pre-commit, `.git-blame-ignore-revs` (#12).
  C++ formatting is enforced on changed lines only; the inherited sources are
  deliberately not reformatted.
- `Known limitations` section in `README.md`, recording confirmed findings
  about the inherited engine.
- Public fork of [AutoDock Vina](https://github.com/forlilab/AutoDock-Vina)
  `v1.2.7` (`8eb4040`), with full upstream history preserved.
- Governance and compliance: `NOTICE`, `AUTHORS.md`, `CITATION.cff`,
  `THIRD_PARTY_NOTICES.md`, `UPSTREAM.md`, `CONTRIBUTING.md`, `SECURITY.md`,
  `ROADMAP.md`, `CHANGELOG.md`.
- `AGENTS.md` — build, test, benchmark and licensing rules written for AI
  coding agents and new contributors alike.
- Issue templates, pull request template and Dependabot configuration.

### Removed

- `.github/workflows/pypi-build.yml` and `.github/workflows/compile-binaries.yaml`,
  inherited from upstream. The first publishes to PyPI as the package `vina` on
  any published release; in a fork, with a token present, that would push
  Vynax-built wheels to upstream's package. Both are recoverable from the
  baseline commit; Vynax's own release process is #51.

### Changed

- `README.md` replaced with the Vynax README. Upstream's description and both
  required citations are preserved; see `UPSTREAM.md`.
- Repository default branch is `main`, frozen at the `v1.2.7` baseline.
  `develop` is the integration branch and starts from the same commit.

### Investigated

Findings about the **inherited** engine. No fix has been applied; the engine is
still byte-for-byte AutoDock Vina 1.2.7.

- `--randomize_only` discards an explicit `--seed`, because `Vina::randomize`
  calls `generate_seed()` with its default of `0` and so selects `auto_seed()`.
  Reproduced: three runs at `--seed 42` produce three different conformers,
  and the log reports the substituted seed as though it were the requested one.
  Ordinary docking is unaffected (#57).
- `git describe` follows Vynax's tags but `src/main/main.cpp` hardcodes
  upstream's name, so the first Vynax tag would make the binary announce itself
  as `AutoDock Vina v0.1.0` — a release upstream has never made — in the header
  of every log and every output file. Blocks the first release; the release
  preflight refuses it. Tracked in #77.
- Running the engine with no search space arguments reads six uninitialised
  `double`s. `src/main/main.cpp` declares them uninitialised, Boost writes them
  only when the option is given, and nothing checks that it was — though
  `--help` calls the section required. What follows depends on the stack:
  usually the run fails, but on one CI runner it completed a full docking and
  wrote nine poses at about 1.4e+08 kcal/mol with exit code 0. Confirmed with
  valgrind; ASan and UBSan do not detect this class of bug. Tracked in #75.
- First coverage measurement: 76.7% of lines, 89.4% of functions, 55.3% of
  branches. The engine's least-covered file is `cache.cpp` at 30.7%, which is
  also the file the project's own notes describe as hot in profiles — the
  code most likely to be optimised is the code least exercised by a test.
  `ad4cache.cpp` is 55.9%, and it is where the unchecked `atoi`/`atof` parsing
  of map files lives.
- One run of the test suite executes the three-line `vec` constructor in
  `common.h` about 3.1e10 times — enough that gcovr treats the count as
  evidence its own parser has failed, and has to be told otherwise.
- The `xs_vdw_radii` and `xs_vinardo_vdw_radii` tables are written in a
  different order from the `XS_TYPE_*` constants that index them, so four atom
  types receive another type's van der Waals radius: the glue pseudo-atoms
  `G0` and `G1` get a carbon's 1.9 Å, and the ring-closure carbons
  `C_H_CG3` and `C_P_CG3` get 0.0 Å. These types are assigned to real atoms
  during macrocycle docking, and the radius feeds `optimal_distance`, which
  every Vina scoring term is built on. Inherited from 1.2.7, found by the
  first run of the unit suite, pinned by a test and tracked in #70. Not
  fixed: correcting it changes docking output.
- ASan and UBSan report nothing on a full docking run of 1IEP. The engine's
  pre-existing static-analysis findings are nine in total, each with a
  recorded verdict in `.lint-baseline-notes.md`; the one that matters is
  `atoi`/`atof` parsing of AutoDock map files, which returns 0 on a malformed
  field rather than signalling, so a corrupt map is read as a zero grid
  spacing instead of being rejected.
- Verified, by contrast: ordinary docking at a fixed seed is bit-identical
  across repeated runs and across 1, 2, 4 and 8 threads. This is the
  precondition the M3 regression suite depends on.

### Scientific

- **None.** The engine is byte-for-byte AutoDock Vina 1.2.7. This is
  deliberate: the baseline is frozen until the benchmark framework (M2) and the
  baseline report (M3) exist, so that every later change can be measured
  against something public and immutable.

[Unreleased]: https://github.com/fabiobove-dr/vynax/commits/develop
