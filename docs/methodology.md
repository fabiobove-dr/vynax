# Methodology

How Vynax intends to decide whether a change is an improvement. This page
describes the rules the project has committed to, not results — there are none
yet.

## A pull request does one kind of thing

| Kind | Branch | May change output? |
|---|---|---|
| Refactor | `refactor/` | no — bit-identical required |
| Optimisation | `perf/` | no — bit-identical required |
| Scientific | `science/` | yes, with evidence |
| Feature | `feature/` | only in new, opt-in code paths |
| Fix | `fix/` | yes if the old behaviour was wrong — say so |
| Benchmark | `benchmark/` | never touches `src/` |

A change that mixes an optimisation with a scientific change makes the effect
of each impossible to attribute, which destroys the only thing this project has
to offer. If a task appears to need both, it becomes two pull requests.

## Determinism is a precondition, not a feature

Vina is deterministic given a seed. Every test, benchmark and reproduction sets
`--seed` explicitly, and CI asserts on every push that output is identical
across repeated runs and across 1, 2, 4 and 8 threads.

Nothing may change the RNG, the order in which random numbers are drawn, or the
iteration order of anything feeding it. A refactor that reorders RNG
consumption changes every result in the project's history without changing any
physics — so it is not a refactor.

## Floating point is part of the result

Reassociating arithmetic, changing accumulation order, enabling `-ffast-math`,
or switching precision all change results. `-ffast-math` and its relatives are
**rejected at configure time**, not merely discouraged.

SIMD work must either produce bit-identical results or sit behind an explicit
opt-in flag with its own benchmark. There is no third option where a small
difference is accepted because it is small.

## Benchmarks are independent of the engine

The framework drives any docking executable through an adapter. A comparison
therefore does not depend on Vynax's own code being correct — which it would,
if the benchmark were built into the engine it benchmarks.

Any comparison quoted anywhere must record:

- hardware and operating system
- compiler version and the exact compilation flags
- the full SHA of every engine compared
- dataset version and configuration version
- repeated runs with fixed, listed seeds
- 95% confidence intervals
- paired analysis over identical complexes
- failure counts
- comparison at equal time **and** at equal accuracy

Timings are separated: preparation, map generation, docking, rescoring, I/O. A
2× speed-up in docking that doubles map generation is not a speed-up.

### Noise is not a result

If the confidence intervals overlap, no difference has been measured. The
project reports that, rather than the midpoint. Overlapping intervals reported
as an improvement is the single easiest way to produce a false claim, and it is
usually done in good faith.

### Correlated seeds are not independent samples

Running the same seed against two engines gives a paired observation, not two
independent ones. Repeated runs at different seeds on the same complex are
correlated with each other. The analysis accounts for this rather than treating
every run as an independent sample, which would make intervals look narrower
than they are.

## Datasets are split, and the split is respected

Regression, development, validation, holdout. Tune on development, select on
validation, report on holdout.

Touching the holdout set during development invalidates the result, and no
amount of good faith repairs it afterwards. There is no procedure for
"accidentally looked at it" — the set is replaced or the result is not
reported.

Near-duplicate complexes across splits leak information even when no identifier
is shared. Splits are checked for ligand and sequence similarity, not just for
distinct PDB codes.

## Failures are data

A run that crashed, timed out or produced no pose is reported as such. Silently
excluding failures is the commonest way docking benchmarks lie, and it
flatters an engine precisely where it is weakest.

Every reported comparison carries failure counts alongside the headline
numbers.

## Legacy behaviour is the default

A user who upgrades without changing their command line gets the same science
they got before — or a release note explaining precisely why not. New behaviour
is opt-in until the evidence for making it default exists and has been
published.

## No accuracy targets are set in advance

Deliberately. A target like "+15% success rate on PoseBusters" invites tuning
against the benchmark until the number is reached, which produces an engine
that is better at the benchmark rather than at docking.

What is committed to instead is the protocol: what will be measured, on which
split, with what statistics, and that the result will be published whichever
way it comes out. Reporting "the benchmark says this change does not help" is a
successful outcome.

## When to stop and ask

The project's working rules require stopping rather than guessing when:

- a change would alter numerical output and the task did not say it should
- a dataset's licence does not clearly permit the intended use
- the frozen baseline would have to move
- **a benchmark result contradicts the premise of the work** — report the
  result; do not tune until it agrees

## Further reading

- [What is verified](verification.md) — what the project currently checks
- [Known limitations](limitations.md) — what it cannot do and has not measured
- [AGENTS.md](https://github.com/fabiobove-dr/vynax/blob/develop/AGENTS.md) —
  the operating rules in full
