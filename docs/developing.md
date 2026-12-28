# Developing

The operating rules live in
[AGENTS.md](https://github.com/fabiobove-dr/vynax/blob/develop/AGENTS.md),
which is written for an agent dropped into the codebase with no context and is
equally useful to a person. This page is the short version.

## The command surface

```bash
make setup      # dependencies; asks before touching your system
make doctor     # check the toolchain, exit non-zero if something is missing
make build
make smoke      # dock a known complex and check the answer is sane

make test-unit          # 41 tests, seconds
make test-integration   # 37 tests, about two minutes
make lint               # formatting, clang-tidy, cppcheck, ruff
make sanitize           # ASan+UBSan and TSan
make coverage           # reported, never gated

make check-parity        # CMake build matches upstream's makefile build
make check-determinism   # same answer across 1, 2, 4 and 8 threads
```

Prefer the container whenever a result has to mean the same thing elsewhere:

```bash
make docker-run CMD="make build lint test-unit"
```

`make lint` and `make coverage` **must** run in the container. clang-tidy's
findings change between its own releases, so the baseline is only meaningful
against a pinned analyser.

## One kind of change per pull request

| Kind | Branch | May change output? |
|---|---|---|
| Refactor | `refactor/` | no — bit-identical required |
| Optimisation | `perf/` | no — bit-identical required |
| Scientific | `science/` | yes, with evidence |
| Feature | `feature/` | only in new, opt-in code paths |
| Fix | `fix/` | yes if the old behaviour was wrong — say so |
| Benchmark | `benchmark/` | never touches `src/` |
| Docs | `docs/` | never touches `src/` |

Mixing them makes the effect of each impossible to attribute. If a task seems
to need two, it is two pull requests.

## C++ conventions

- **C++11 today.** Not C++14, 17 or 20 until the standard is raised
  project-wide. CI will reject it, slowly.
- **`fl` is the floating-point typedef.** Use it rather than `double` in engine
  code; changing precision changes results.
- **Formatting applies to changed lines only**, through `git clang-format`. The
  inherited sources have never been machine-formatted, and reformatting them
  would produce a ~7000-line diff, destroy `git blame`, and make every future
  upstream merge harder. Never reformat a file you did not otherwise change.
- **Static analysis runs against a baseline** of findings that already existed.
  `make lint` fails on what you add, not on fifteen years of history. Every
  baselined finding has a written verdict; if you fix one, run
  `make lint-baseline` and say so.

## Tests

Four layers that do different jobs:

| Layer | Asserts | Speed |
|---|---|---|
| unit | what a function computes | seconds |
| integration | the workflow runs and its output is well-formed | ~2 min |
| regression | numbers match the frozen baseline, bit-exact | not yet (M3) |
| scientific | poses are accurate and physically valid | not yet (M3) |

A test asserting an energy belongs in regression, where its provenance is
recorded — not in a unit test. A test asserting that a flag is still plumbed
through three layers down belongs in integration.

Two rules specific to this codebase:

- **Expected values come from the implementation, not from hand derivation.**
  These are characterisation tests: they assert that behaviour has not changed,
  not that it is correct. Print the value at 17 significant digits and paste it
  in.
- **When a test pins behaviour that is wrong, say so in the test.** The suite
  contains one — `XsAtomTyping.MacrocycleRadiiAreMisassigned` — which pins an
  inherited bug so it cannot change unnoticed in either direction.

## Things that will get a pull request rejected

- `-ffast-math` or any relative. The build rejects them at configure time.
- Any change to the RNG or to the order in which random numbers are drawn.
- Copying GPL-licensed source into the repository.
- Moving the frozen baseline as a side effect of something else.
- A performance claim without confidence intervals.
- A scientific claim without dataset, split, paired analysis and failure
  counts.

## When to stop and ask

Rather than guessing, when:

- a change would alter numerical output and the task did not say it should
- a task would require copying GPL code or adding a non-permissive dependency
- a benchmark result contradicts the premise of the work — **report the result,
  do not tune until it agrees**
- a dataset's licence does not clearly permit the intended use

Reporting "the benchmark says this change does not help" is a successful
outcome. Reporting an improvement the benchmark does not support is the only
real failure mode available here.
