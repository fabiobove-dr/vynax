# Vynax

A fork of [AutoDock Vina](https://github.com/ccsb-scripps/AutoDock-Vina) 1.2.7
whose purpose is not to be faster, but to make claims about molecular docking
that can be checked.

!!! warning "Pre-alpha — no advantages over upstream yet"

    The engine is **byte-for-byte identical to AutoDock Vina 1.2.7**. It is not
    faster, not more accurate, and offers nothing upstream lacks. What exists
    so far is the apparatus for measuring claims, not the claims.

    If you need a docking engine today, use AutoDock Vina. Come back when
    Vynax can show evidence.

## The one idea

> Every claimed improvement must be measurable, reproducible and independently
> verifiable.

Measurement comes before optimisation; optimisation comes before new science.
A speed-up nobody can reproduce is not a speed-up, and an accuracy improvement
measured on the set it was tuned on is not an improvement at all.

That principle has consequences that show up everywhere in this project:

- A pull request does exactly **one kind of thing** — refactor, optimisation,
  or scientific change, never a mixture — because a mixture makes the effect
  impossible to attribute.
- The benchmark framework is **independent of the engine**: it drives any
  docking executable through an adapter, so a comparison does not depend on
  Vynax's own code being right.
- Datasets are **split** into regression, development, validation and holdout.
  Touching the holdout set during development invalidates the result, and no
  amount of good faith repairs it afterwards.
- **Failures are reported.** A run that crashed, timed out or produced no pose
  is a data point, not a row to drop. Silently excluding failures is the
  commonest way docking benchmarks lie.

## Where to start

<div class="grid cards" markdown>

- **[What is verified](verification.md)**

    What the project can currently demonstrate about itself, with the commands
    to reproduce each claim — and an explicit list of what is *not* checked.

- **[Known limitations](limitations.md)**

    The inherited defects Vynax has found and not fixed, the gaps in testing,
    and the limits of the method itself.

- **[Installation](installation.md)**

    Build from source, or use the pinned container when a result has to be
    comparable to someone else's.

- **[Docking workflows](workflows.md)**

    Rigid, flexible, macrocycle, multi-ligand, batch, hydrated and zinc —
    linked to upstream's tutorials, which remain correct for Vynax.

</div>

## Current state

| | |
|---|---|
| Engine output | identical to AutoDock Vina 1.2.7 |
| Build | CMake + Ninja, verified bit-identical to upstream's makefile |
| Determinism | verified across 1, 2, 4 and 8 threads |
| Sanitizers | ASan, UBSan and TSan clean |
| Tests | 41 unit, 37 integration |
| Coverage | 76.7% of lines, 55.3% of branches |
| Accuracy measured | **no** |
| Performance measured | **no** |

The roadmap is in
[ROADMAP.md](https://github.com/fabiobove-dr/vynax/blob/develop/ROADMAP.md).

## Credit

Vynax exists because of AutoDock Vina, and says so in more than a footnote.

- **Oleg Trott** wrote AutoDock Vina. ([Trott & Olson, 2010](https://doi.org/10.1002/jcc.21334))
- **Jerome Eberhardt, Diogo Santos-Martins, Andreas F. Tillack and Stefano
  Forli** developed version 1.2. ([Eberhardt et al., 2021](https://doi.org/10.1021/acs.jcim.1c00203))

Please cite both when you use Vynax. See
[Relationship to AutoDock Vina](upstream.md) for what Vynax has and has not
changed.
