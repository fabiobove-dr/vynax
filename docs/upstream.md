# Relationship to AutoDock Vina

Vynax is a fork, not a rewrite, and the distinction is kept visible on purpose.

## The baseline is frozen

| | |
|---|---|
| Upstream | [ccsb-scripps/AutoDock-Vina](https://github.com/ccsb-scripps/AutoDock-Vina) |
| Baseline tag | `v1.2.7` |
| Baseline commit | `8eb40404f4f45608acb3b01427587ac049f27c1f` |
| Baseline date | 2025-02-25 |

That commit does not move except through a deliberate, benchmarked pull
request. "Update to latest upstream" is never a side effect of anything else —
if the baseline moved silently, every comparison made against it would quietly
stop meaning what it said.

Upstream's `develop` branch is 31 commits ahead of the baseline. Those commits
are tracked and will be evaluated individually, not merged wholesale.

## What has changed

**Nothing in the engine.** `src/lib`, `src/main` and `src/split` are
byte-for-byte upstream, and CI compares a CMake build against a build from
upstream's own makefile on every push to keep it that way.

What has been added lives outside the engine: a CMake build, a container, a
test suite, static analysis, sanitizers, coverage, and this site. The full
divergence table is in
[UPSTREAM.md](https://github.com/fabiobove-dr/vynax/blob/develop/UPSTREAM.md).

Two upstream CI workflows were **removed**: `pypi-build.yml` and
`compile-binaries.yaml`. The first published to PyPI under the package name
`vina` on every release, which in a fork is a loaded gun pointed at upstream's
namespace. Both are recoverable with `git show 8eb4040:<path>`.

## Defects found, not fixed

Vynax has found defects in the inherited code and deliberately left them in
place, because correcting any of them changes docking output and that requires
evidence the project cannot yet produce. They are listed on the
[known limitations](limitations.md#inherited-defects) page, and each is pinned
by a test so it cannot change unnoticed.

This is not a criticism of upstream. These are the kinds of thing a test suite
and a static analyser find on any codebase of this age — which is rather the
point of adding them.

## Licensing

Vynax is Apache-2.0, as AutoDock Vina is, and keeping it that way constrains
what the project may do.

**GPL code is never copied into this repository.** AutoDock4, AutoGrid4, Open
Babel and the GPL tooling are invoked as **separate executables** over
documented interfaces. That process boundary is what keeps the engine
Apache-2.0. Porting an AutoDock4 routine into `src/` would be a licensing
incident, not a feature.

Meeko is LGPL-2.1 and is likewise used as a separate tool, never vendored.

Every file inherited from upstream keeps its original Scripps copyright header
untouched, with a Vynax modification notice added below it when the file
changes.

## Citing

Cite upstream. Vynax has contributed no science of its own.

- Trott, O. & Olson, A. J. *AutoDock Vina: improving the speed and accuracy of
  docking with a new scoring function, efficient optimization, and
  multithreading.* J. Comput. Chem. 31, 455–461 (2010).
  [doi:10.1002/jcc.21334](https://doi.org/10.1002/jcc.21334)
- Eberhardt, J., Santos-Martins, D., Tillack, A. F. & Forli, S. *AutoDock Vina
  1.2.0: New Docking Methods, Expanded Force Field, and Python Bindings.*
  J. Chem. Inf. Model. 61, 3891–3898 (2021).
  [doi:10.1021/acs.jcim.1c00203](https://doi.org/10.1021/acs.jcim.1c00203)

If you use Vynax specifically, cite those two and note the Vynax commit SHA.
[CITATION.cff](https://github.com/fabiobove-dr/vynax/blob/develop/CITATION.cff)
has both in machine-readable form.

## Not affiliated

Vynax is an independent fork. It is not endorsed by, affiliated with, or
supported by Scripps Research or the Forli Lab. Problems with Vynax should be
reported [here](https://github.com/fabiobove-dr/vynax/issues), not to upstream.
