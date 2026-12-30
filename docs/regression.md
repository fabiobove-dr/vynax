# Numerical regression

```bash
make test-regression
```

This is the test that turns *"this change does not affect results"* from an
opinion into a build failure when it stops being true.

25 cases, fixed seeds, five minutes. Rigid, flexible, macrocyclic,
multi-ligand and batch docking; Vina, Vinardo and AD4 scoring from the
precomputed maps the examples ship; plus `--score_only`, `--local_only` and
`--randomize_only`, the three modes with no Monte Carlo in them, which isolate
the scoring function from the search.

## What "exact" means here, precisely

Vina writes coordinates and energies to **three decimals**. So this suite
compares the engine's *reported* numbers exactly — not the doubles it
computed. A change that moves a coordinate by less than 0.0005 Å, or an energy
by less than 0.0005 kcal/mol, passes unseen.

That is a real limit, stated rather than papered over: identical reported
output does not prove identical computation. Distinguishing the two is
[#60](https://github.com/fabiobove-dr/vynax/issues/60)'s job.

**Measured sensitivity.** Perturbing one van der Waals radius by `1e-5` —
`1.7` to `1.70001` for `O_A` — changes 3 of 4 sampled cases:

```
basic-vina-s42           DIFFERS
flex-vina-s42            DIFFERS
macro-vina-s42           DIFFERS
score-only-vina          ok
```

`score_only` is unmoved because it scores one pose without searching, so
nothing amplifies a change that small. Everything the search touches moves.
That is the shape of this suite's reach: blind below the third decimal on a
single scored pose, and very sharp once a search runs.

**The tolerance is exact and has no knob.** A loose tolerance silently absorbs
exactly the drift this exists to catch, and the first thing anyone does with a
tolerance is widen it until the suite is quiet.

## What is stored

Energies and RMSD bounds in full; geometry as a SHA-256 of the coordinate
columns, per pose. Storing thirty thousand numbers per case would make the
baseline unreadable; storing none would let a pose move without its energy
changing, which is exactly the drift this suite exists for. A digest mismatch
reports *"a pose moved without its score changing"*, which is the interesting
sentence.

## Three comparisons that are not against the baseline

A baseline alone has a blind spot: a change and a re-recorded baseline arrive
in the same commit, and the suite is quiet. These three compare cases against
**each other**, so re-recording cannot hide them.

- **`--cpu 1` and `--cpu 8` must be identical.** AGENTS.md §7: if output
  varies with thread count, that is a bug, not a trade-off.
- **`--randomize_only` with `--seed 42` and `--seed 7` must differ.** Pins the
  fix from [#92](https://github.com/fabiobove-dr/vynax/issues/92): before it,
  `Vina::randomize` drew a fresh seed and ignored `--seed` entirely. With only
  baselines, that regression would simply be re-recorded twice.
- **Every case has a baseline and every baseline a case.** A case with no
  baseline is untested; a baseline with no case is a number nobody checks.

## Provenance

A baseline without provenance is not a baseline. The same source compiled by a
different compiler is a different engine, and a file of numbers with no record
of which binary produced them cannot say whether a later difference is a
regression or a different machine.

```
engine_sha256    7d493cdf786c616250f927d5b61cf0083cc0db1cf319b281cfe07151738afbb2
engine_version   Vynax v1.2.7-35-g000150c (AutoDock Vina 1.2.7)
compiler         c++ (Debian 12.2.0-14+deb12u1) 12.2.0
platform         Linux 6.14.0-37-generic x86_64
source_commit    000150c1c64d88da8b024a89f1a7028eb1931884
source_dirty     False
```

The binary is identified by its **SHA-256**, not its version string: two
builds of the same tag are not the same engine.

Two checks on the provenance itself, both of which caught me while building
this:

- **`source_dirty` must be false.** Numbers recorded from uncommitted work
  cannot be reproduced by anyone, including the person who recorded them.
- **`engine_version` must not carry `-mod`.** A clean tree when the baseline
  is *written* is not enough — the binary may have been compiled earlier, from
  modified sources, and its own `git describe` says so. The two can disagree,
  and when they do the numbers came from a build nobody else can make.

**Ordering matters.** The binary must be compiled *before* the baseline file
exists, or `git describe` sees the file about to be written and stamps the
binary `-mod`:

```bash
rm -f tests/regression/baseline.json
make build                               # clean tree -> clean version string
python3 scripts/generate-baseline.py
```

## Re-recording

```bash
python3 scripts/generate-baseline.py --force
```

Refused without `--force`, with a message, because **re-recording a baseline is
how a regression becomes the new normal**. It is never the automatic answer to
a failure. Use it only when the change that moved these numbers is deliberate,
is a `science/` or `fix/` pull request, and says in its description what moved
and why.

`--verify` re-runs and compares without writing anything, which is how to check
a build that is not the one you are about to commit:

```bash
python3 scripts/generate-baseline.py --verify --engine build/other/vina
```

## What this suite does not do

- **Pose accuracy against crystal structures.** A different question entirely,
  and the scientific suite's.
- **Cross-compiler agreement.** The baseline is recorded by one compiler in
  the pinned container. Whether GCC and Clang produce identical output is
  untested here; `make check-parity` compares two builds of the *same*
  compiler. If they differ, that is a finding worth its own issue, and nobody
  has looked.
- **Sub-millesimal drift**, as above.
