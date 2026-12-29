# The benchmark framework

Independent of the Vynax engine, on purpose. It drives any docking executable
through an adapter, so a comparison does not depend on Vynax's own code being
correct — which it would, if the benchmark lived inside the thing it measures.

!!! warning "The runner exists. The benchmarks do not."

    This is milestone M2's first piece: execution, provenance, failure
    recording and resumption. Metrics, statistical analysis, datasets and
    reporting are still to come. **Nothing here can yet produce a number worth
    quoting.**

## Why it is separate

If the runner only worked with Vynax, a Vynax bug and a Vynax improvement would
look the same.

That independence is tested rather than asserted. The suite checks the runner
imports nothing from the engine, and the framework has been run with `src/`,
`build/` and the `Makefile` deleted — driving a docking binary copied in as a
black box, and producing correct results from it.

```bash
make benchmark-engines    # what the runner can drive, and what is built
make benchmark-smoke      # exercise the runner end to end
```

## Failures are data

```
ok             poses produced
crash          died on a signal
timeout        still working when the budget ran out
no_pose        exited cleanly, produced nothing usable
parse_error    produced output the adapter cannot read
missing_input  the input files are not there
```

All six are recorded; none is dropped. A crash, a timeout and an empty result
are three different things, and collapsing them into "failed" is how a docking
benchmark comes to flatter an engine exactly where it is weakest.

**Nothing is ever silently retried.** A retry hides a determinism bug, and
determinism is the precondition for every other claim this project makes.

## Provenance

Recorded automatically on every run — a field a human fills in by hand is a
field that is wrong by the third run.

| | |
|---|---|
| Hardware | CPU model, cores, memory, **frequency governor** |
| Toolchain | from the pinned container, or a warning that there is none |
| Engine | path, **binary SHA-256**, reported version |
| Experiment | name, version, dataset, dataset version, seeds, exhaustiveness |
| Timings | prepare, engine, parse — separately |

The governor is in there because it silently changes timings: a laptop on
`powersave` and a server on `performance` produce different numbers from
identical code, and the difference looks like an optimisation. The runner warns
when it is not `performance`, and when the run is not in the pinned container.

### What it cannot yet separate

AutoDock Vina does not timestamp its own phases, so the runner reports **which**
phases ran, not how long each took. Separating map generation from docking for
real needs the two-step `--write_maps` then `--maps` workflow.

That gap is stated rather than filled, because a 2× speed-up in docking that
doubles map generation is not a speed-up — which is exactly what an invented
breakdown would hide.

## Configurations are versioned

A result is attributable only if the configuration that produced it is. "We ran
Astex" means nothing six months later; "we ran astex-redock v1 with these
seeds" can be checked.

`seeds` may never be empty. A run without an explicit seed is not reproducible,
and an unreproducible number is not a measurement.

Configurations are validated before anything runs: a CASF-2016 run is hours
long, and finding a typo in a box at the end of it wastes the hours.

## Every attempt gets an empty directory

Each job runs in `work/<attempt>/`, created empty. The attempt's name comes
from the job's key — complex, seed, exhaustiveness and CPU count — with a hash
of that key appended, because `4w9f/lig` and `4w9f_lig` sanitise to the same
readable string and two attempts sharing a directory is the thing this is for.

This closes the oldest silent lie in batch docking:

> Seed 1 docks successfully and writes `a_out.pdbqt`. Seed 2 crashes before
> writing anything. In a shared directory seed 1's file is still sitting
> there, the adapter finds it, and **seed 2 is recorded as a success with
> seed 1's pose.**

Exit status cannot catch that, and neither can the engine's own log. A fresh
directory per attempt catches all of it, including the variant where the stale
file is left over from a run that was interrupted days earlier.

## Resuming

A long run will be interrupted. Results are appended one JSON object per line
as each job finishes, so what has been done is what is in the file, and an
interrupted run loses at most the job that was in flight. Re-running the same
output directory continues where it stopped.

A runner that cannot resume gets run with fewer complexes instead, which is how
a benchmark quietly becomes less informative than it claims.

Resumption trusts the rows already recorded and never runs those jobs again, so
that trust is checked before anything starts. A run is refused if the stored
manifest disagrees with this one on the experiment name, version, dataset,
dataset version, engine name or **the engine binary's SHA-256**. Pointing a
second engine at an existing output directory would otherwise leave one results
file holding two engines' numbers, with nothing in any summary saying so.

`--no-resume` discards the recorded rows rather than appending to them. Leaving
them in place and merely ignoring them would record a second attempt at every
job beside the first, and every rate afterwards would be computed over a
denominator counted twice.

## Reconciliation

`requested.jsonl` is written before the first job starts, one row per engine,
complex, configuration and seed. Afterwards the runner puts it beside what was
actually recorded:

```
requested  400
recorded   300
successful 280  (70.0% of requested)
  ok             280
  crash           15
  no_pose          5

MISSING  100 -- requested but never recorded: the run did not finish
```

Outcome counts alone cannot tell that story. A run that died at complex 300 of
400 and a run that was configured for 300 produce **identical** outcome counts;
only the requested list separates them. The run exits non-zero when anything is
missing, unexpected or duplicated, because a results file that does not
describe the run it claims to is a defect in the run, not a detail.

| | |
|---|---|
| `missing` | requested, never recorded — the run did not finish |
| `unexpected` | recorded, never requested — these rows came from another run |
| `duplicate` | recorded more than once — one attempt counted twice |

Attempted and successful throughput are always reported separately. One number
for both is how a run that failed two thirds of the way through comes to be
quoted as a complete result.

## Writing an adapter

Four methods, documented with the reasoning in
[`benchmarks/README.md`](https://github.com/fabiobove-dr/vynax/blob/develop/benchmarks/README.md):
`describe`, `command`, `parse`, and an optional `prepare`.

Registering one is three lines in a plain dictionary. There are two engines; a
discovery mechanism would be more code than the thing it discovers.

## The rules a comparison must follow

Stated in [methodology](methodology.md), and the framework exists to make them
enforceable rather than aspirational: paired analysis, 95% confidence
intervals, fixed listed seeds, failure counts, comparison at equal time **and**
at equal accuracy, and splits whose boundary is respected.
