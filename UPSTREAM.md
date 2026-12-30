# Upstream provenance

Vynax is a fork of [AutoDock Vina](https://github.com/forlilab/AutoDock-Vina).
This file records where the code came from, what the frozen baseline is, and
every way Vynax diverges from it.

It is the authoritative answer to the question *"is this behaviour Vina's or
yours?"*.

## Baseline

| Property | Value |
|---|---|
| Upstream repository | `https://github.com/forlilab/AutoDock-Vina` |
| Upstream default branch | `develop` |
| Baseline tag | `v1.2.7` |
| Baseline commit | `8eb40404f4f45608acb3b01427587ac049f27c1f` |
| Baseline date | 2025-02-25 |
| Baseline license | Apache License 2.0 |

The baseline is **frozen**. `main` and `develop` were both created from
`8eb4040` with no modifications, so `git diff 8eb4040..HEAD` is always the
complete, reviewable set of Vynax changes.

Verified at fork time, in `debian:bookworm` with GCC 12.2.0 and Boost 1.74:
the baseline builds unmodified (`-O3 -DNDEBUG -std=c++11 -static -pthread`),
reports `AutoDock Vina v1.2.7`, and docks
`example/python_scripting/1iep_{receptor,ligand}.pdbqt` at
`--exhaustiveness 8 --seed 42 --cpu 4` to a best pose of −13.22 kcal/mol.
This is a smoke check, not a baseline measurement; the measured baseline is
M3's job (#50).

Upstream commits made after `v1.2.7` are deliberately *not* included. They are
reachable as `upstream/develop` and are integrated only through explicit pull
requests (see *Upstream integration* below).

## Remotes

```bash
git remote add upstream https://github.com/forlilab/AutoDock-Vina.git
git fetch upstream --tags
```

| Remote | URL | Role |
|---|---|---|
| `origin` | `github.com/fabiobove-dr/vynax` | Vynax |
| `upstream` | `github.com/forlilab/AutoDock-Vina` | Reference, read-only |

## Branches

| Branch | Responsibility |
|---|---|
| `main` | Stable, released |
| `develop` | Integration of new work |
| `feature/*` | New functionality |
| `perf/*` | Optimisation, no intended behaviour change |
| `science/*` | New or changed scientific models |
| `fix/*` | Corrections |
| `benchmark/*` | Validation infrastructure |
| `upstream/*` | Upstream synchronisation pull requests |

## Divergence from baseline

Only changes that affect what the software *does* are listed. Documentation,
governance files, CI configuration and benchmark infrastructure are additive
and do not alter docking behaviour; they are tracked in `CHANGELOG.md`.

### Scientific behaviour

| Area | Status | Milestone | Notes |
|---|---|---|---|
| Vina scoring function | Unchanged | — | Numerically identical to `v1.2.7` |
| AD4 scoring function | Unchanged | — | Numerically identical to `v1.2.7` |
| Vinardo scoring function | Unchanged | — | Numerically identical to `v1.2.7` |
| Monte Carlo search | Unchanged | — | Numerically identical to `v1.2.7` |
| BFGS local optimisation | Unchanged | — | Numerically identical to `v1.2.7` |
| Hydrated docking | Unchanged | M6 | Validation planned, no change yet |
| Ligand randomization (`--randomize_only`) | **Changed** | M3 | Honours `--seed`; upstream discarded it (#57, PR #92) |
| Missing search space | **Changed** | M3 | Refused; upstream read uninitialised stack (#75, PR #93) |
| Covalent docking | Not present upstream | M7 | Research, not implemented |

**Current state: Vynax produces bit-identical results to AutoDock Vina 1.2.7
for every documented input except `--randomize_only` with an explicit
`--seed`.** Any further deviation is recorded in this table with the pull
request that introduced it, the benchmark evidence, and whether it is
reachable in legacy mode.

The one deviation is a bug fix, not a scientific change. Upstream's
`Vina::randomize` called `generate_seed()` with its default argument of 0,
which means "choose one for me", so an explicit seed was discarded and
`--randomize_only --seed N` produced a different conformer on every run while
appearing reproducible. Vynax uses `m_seed`, which is what `global_search`
already used.

Docking output is unaffected and was verified so rather than assumed: the
pre-fix and post-fix engines produce byte-identical `--out` files for the
same input and seed (`md5 bc54f85888837d3ebb01258701c4e6d4`, exhaustiveness
8, seed 42, 1 cpu). A caller who passes no seed still gets an automatic one,
recorded in the log exactly as before.

There is no legacy mode for this. The old behaviour cannot be reproduced on
request because it was not a behaviour anybody chose -- it drew a fresh seed
from the process id and the clock, so "reproducing" it is a contradiction.

The second deviation is also a bug fix, and also has no legacy mode for the
same reason. Upstream declared the six search-space parameters uninitialised
and never checked that they had been supplied, so a run without a box read
whatever was on the stack. Usually it failed; on one CI runner it wrote nine
poses at 1.4e8 kcal/mol and exited 0. Vynax refuses the run and names the
missing arguments. Valid input is untouched: both `make check-parity` and
`make check-determinism` pass bit-identically, and valgrind reports no
uninitialised read for the command line that previously produced one.

The third is not a deviation in what the engine computes, but in what it says
it is. `git describe` follows Vynax's tags while the version string was
hardcoded to upstream's name, so tagging Vynax v0.1.0 would have made the
binary announce itself as "AutoDock Vina v0.1.0" -- a release upstream has
never made -- in the header of every log and every output file it writes.
That string is exactly what a reader uses to attribute a result, and it
inverted the real relationship: Vynax 0.1.0 is built on AutoDock Vina 1.2.7,
and the old string said the opposite. It now reads:

```
Vynax v0.1.0-rc1 (AutoDock Vina 1.2.7)
```

No legacy mode: reproducing the old string means reproducing the false claim.
Both `make check-parity` and `make check-determinism` pass, with identical
docking output on four configurations -- the change is confined to the line
that names the binary.

The first two deviations were checked against `upstream/develop` (`728bdfc`)
before being written, and neither is fixed there.

### Modified upstream files

| File | Change | Behaviour-affecting | PR |
|---|---|---|---|
| `README.md` | Replaced with Vynax README; upstream content and citations preserved | No | #1 |
| `src/lib/vina.cpp` | `Vina::randomize` reads `m_seed` instead of calling `generate_seed()` with its zero default | Yes, `--randomize_only` only | #92 |
| `src/main/main.cpp` | The six search-space parameters are initialised and validated before use | Yes, invalid input only | #93 |
| `src/main/main.cpp` | Version line names Vynax and records the upstream baseline, instead of prefixing upstream's name to Vynax's `git describe` | Yes, the version line only | #99 |
| `src/split/split.cpp` | Same, for `vina_split` | Yes, the version line only | #99 |
| `src/lib/atom_constants.h` | Both radius tables can be built in their constants' order behind `VYNAX_FIX_MACROCYCLE_RADII`; **OFF by default, so the default build is unchanged** | No, unless the option is ON | #100 |
| `build/makefile_common` | Defines `UPSTREAM_VERSION`, so the upstream makefile build reports the same identity as the CMake build | Yes, the version line only | #99 |

Both removed files are preserved in git history at the baseline commit, and
either can be recovered with `git show 8eb4040:<path>` if upstream's approach
turns out to be worth adopting.

Every entry here must correspond to a file carrying the modification notice
described in `NOTICE`.

### Optional divergence

`VYNAX_FIX_MACROCYCLE_RADII` is the only build option that changes what the
engine computes. It is OFF by default and the default build reproduces
AutoDock Vina 1.2.7 exactly; an ON build does not, on macrocycles.

Four XS atom types read another type's van der Waals radius, because upstream's
radius tables are written in a different order from the `XS_TYPE_*` constants
that index them. Exactly four values move, and no others:

| Type | Index | Default | Corrected |
|---|---|---|---|
| `XS_TYPE_G0` | 21 | 1.9 / 2.0 | 0.0 |
| `XS_TYPE_G1` | 24 | 1.9 / 2.0 | 0.0 |
| `XS_TYPE_C_H_CG3` | 28 | 0.0 | 1.9 / 2.0 |
| `XS_TYPE_C_P_CG3` | 29 | 0.0 | 1.9 / 2.0 |

Checked against `upstream/develop` on 2026-12-30: **not fixed there either.**

The default does not move until somebody measures what correcting it does to
macrocycle docking -- a paired before/after run on a macrocycle dataset, with
non-macrocycle complexes verified bit-identical and failures counted. No such
dataset is available, so the option exists to make that measurement possible,
not to claim it was made.

### Added files

Added files are not derivative works of AutoDock Vina and carry Vynax
copyright only. They are not listed individually; `git diff --diff-filter=A
8eb4040..HEAD` is the inventory.

### Removed files

| File | Reason | PR |
|---|---|---|
| `.github/workflows/pypi-build.yml` | Publishes to PyPI as the package `vina`, authenticating with `secrets.PYPI_FORLILAB`, on any published release. In a fork that is a loaded gun pointed at upstream's package namespace: a release here, with a PyPI token present, would push Vynax-built wheels to **upstream's** package. Vynax's own release process is #51. | #68 |
| `.github/workflows/compile-binaries.yaml` | Builds and attaches upstream release binaries on triggers that name `master`, a branch this fork does not have. Superseded by `build.yml` for CI and by #51 for releases. | #68 |

## Upstream integration

Upstream is checked weekly by `.github/workflows/upstream-check.yml`.

Integration is **never** an automatic merge. New upstream commits are brought
in through a pull request on an `upstream/*` branch, and that pull request must
state:

1. The upstream commit range being integrated.
2. Whether any integrated commit touches scoring, search, or I/O.
3. The scientific regression result before and after, on the regression set.
4. Whether the baseline tag in this file moves as a result.

A pull request that changes numerical output and an upstream synchronisation
pull request are never the same pull request.

## Contributing back

Fixes that are not Vynax-specific should be offered to upstream. Because Vynax
is a GitHub fork, a pull request against `forlilab/AutoDock-Vina` can be opened
directly from a branch here. Keep such branches rebased on `upstream/develop`,
not on `develop`, so the diff stays reviewable for upstream maintainers.

## License obligations

Apache 2.0 section 4 requires that a derivative work:

- Carries a copy of the License — `LICENSE`, unmodified from upstream.
- Carries prominent notices stating that files were changed — per-file notices
  plus this document.
- Retains all copyright, patent, trademark and attribution notices from the
  source — original headers are kept intact in every derived file.
- Includes the contents of any upstream `NOTICE` file — upstream `v1.2.7` ships
  no `NOTICE` file; attribution is provided in ours regardless.

See `THIRD_PARTY_NOTICES.md` for dependency licensing.
