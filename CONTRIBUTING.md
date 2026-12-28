# Contributing to Vynax

Thanks for considering it. Vynax is a scientific tool, so the bar is slightly
unusual: the hard part is not writing the code, it is proving the code did what
you say it did.

## The three rules

1. **One kind of change per pull request.** Refactoring, optimisation and
   scientific change never travel together. If a PR both restructures a loop
   and changes a scoring term, no benchmark on earth can tell you which one
   moved the number.
2. **Claims need evidence.** A performance claim needs a benchmark. A
   scientific claim needs a benchmark *and* a confidence interval. "It feels
   faster" is not a result.
3. **Never copy GPL code into this repository.** AutoDock4 and other GPL tools
   are reference *executables*, invoked as separate processes. Copying their
   source here would relicense the entire engine. This is not negotiable.

## Before you start

Open an issue first for anything beyond a typo. For scientific or performance
work, the issue is where the acceptance criteria and the benchmark
requirements get agreed — writing them afterwards tends to produce criteria
that the code already happens to meet.

Research that may not be feasible starts as a `research` issue and only becomes
an implementation issue once feasibility is established.

## Workflow

```bash
git clone https://github.com/fabiobove-dr/vynax.git
cd vynax
git remote add upstream https://github.com/forlilab/AutoDock-Vina.git
git checkout develop
git checkout -b feature/short-description
```

Branch from `develop`, never from `main`.

| Prefix | Use |
|---|---|
| `feature/` | New functionality |
| `perf/` | Optimisation with no intended behaviour change |
| `science/` | New or changed scientific models |
| `fix/` | Corrections |
| `benchmark/` | Validation infrastructure |
| `docs/` | Documentation only |
| `upstream/` | Upstream synchronisation |

Pull requests target `develop`. Only release preparation targets `main`.

## Commits

[Conventional Commits](https://www.conventionalcommits.org/). The type is what
feeds `CHANGELOG.md`.

```
perf(scoring): precompute atom-type pair tables once per run

Reduces allocations in cache::populate by 38% on the Astex regression set.
No change to computed energies: numerical regression suite passes bit-exact.

Refs #42
```

Use `feat`, `fix`, `perf`, `refactor`, `docs`, `test`, `build`, `ci`, `chore`.
Add `science` for anything that changes a model or a parameter.

A commit that changes numerical output must say so in its body. Explicitly.

## Modifying upstream files

Files inherited from AutoDock Vina are Apache-2.0 licensed derivative works.
When you change one:

- **Keep** the existing copyright header. Do not edit it, do not reflow it, do
  not move it.
- **Add** a modification notice immediately below it:

```cpp
/*
   ... original Scripps header, untouched ...
*/

/*
   Modified by the Vynax project, 2026.
   https://github.com/fabiobove-dr/vynax
   Changes: <one line on what and why>
*/
```

- **Record** behaviour-affecting changes in the divergence table in
  `UPSTREAM.md`.

New files that are not derived from upstream carry a Vynax header only.

## Scientific changes

Anything that can move a number is a scientific change — including an
optimisation that you believe is numerically neutral, until the regression
suite agrees with you.

A `science/` pull request must state:

- **What** changes, physically, and the literature or reasoning behind it.
- **Which** datasets it was evaluated on, and which split. Tuning on the
  holdout set invalidates the result.
- **The numbers**: before, after, confidence intervals, paired analysis on
  identical complexes, and the failure count.
- **Cost**: what it does to wall-clock time and memory.
- **Legacy mode**: confirmation that the default path is unchanged, or an
  explicit statement that it is not and why that is acceptable.
- **Limitations**: what the change does not do, and where it is known to be
  wrong.

Negative results are welcome and should be merged as documentation. A recorded
dead end is worth more than an unrecorded one.

## Performance changes

A `perf/` pull request must state the hardware, compiler and flags, the
benchmark configuration, repeated runs with fixed seeds, and 95% confidence
intervals. It must also show that the numerical regression suite still passes
bit-exact, or explain in detail why exactness was impossible to preserve.

Do not optimise without a profile. "Obviously faster" is how cache behaviour
gets worse.

## Before you open the pull request

```bash
make format
make lint
make test
make test-regression
```

Until M1 lands these targets do not exist yet; build with the existing
makefiles and run the tests under `tests/` by hand.

Fill in the pull request template honestly, including the parts that make your
change look worse. Reviewers will find them anyway, and a PR that flags its own
weak point gets merged faster than one that hides it.

## Reviews

Expect questions about evidence rather than style. Style is a linter's job.

A maintainer may ask you to split a pull request. This is not a judgement on
the work; it is rule 1, and it is the main reason this project can say
anything true about its own performance.

## Reporting bugs

Use the bug issue template. For a docking result that looks wrong, include the
receptor and ligand files if you can share them, the exact command line, the
seed, the Vynax version (`vina --version`), and what AutoDock Vina 1.2.7 does
with the same input. That last one turns "Vynax is broken" into either "Vynax
is broken" or "docking is hard", and the two need very different fixes.

Security issues go to `SECURITY.md`, not to the issue tracker.

## Contributing to upstream

If your fix is not Vynax-specific, AutoDock Vina should have it too. Because
Vynax is a GitHub fork you can open a pull request against
`forlilab/AutoDock-Vina` directly from a branch here — rebase it on
`upstream/develop` first so the diff is clean for them.

## Licence

By contributing you agree that your contribution is licensed under the Apache
License 2.0, the same licence as the rest of the project.
