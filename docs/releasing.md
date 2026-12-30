# Releasing

!!! warning "No release has been made"

    Vynax has never cut a release, and **it currently cannot cut a final one**:
    `scripts/release.sh` refuses to assemble `vX.Y.Z` without a benchmark
    report, and the benchmark framework is milestone M2. That refusal is the
    process working, not a gap in it.

    A pre-release (`vX.Y.Z-rc1`) can be assembled today, and its notes will say
    in full that no benchmark exists.

## The one rule

> A release without reproducible benchmarks does not ship.

The project's stated KPI is that every release carries a reproducible
benchmark. A KPI enforced by good intentions is an aspiration; this one is
enforced by a script that exits non-zero.

## How to release

```bash
# 1. Check it would work, before creating anything
make docker-run CMD="bash scripts/release.sh --version v0.1.0"

# 2. Only once that passes
git tag -a v0.1.0 -m "Vynax v0.1.0"
git push origin v0.1.0
```

The tag push triggers `.github/workflows/release.yml`, which runs the same
script in the same container and publishes what it assembles.

Dry-run the whole thing from the Actions tab with **workflow_dispatch**, which
assembles and uploads the artifacts without publishing or consuming a version
number.

## What the preflight checks

Everything below must pass before anything is built.

| Check | Why |
|---|---|
| Working tree clean | A release that cannot be rebuilt from a commit is not a release |
| `CHANGELOG.md` has a section for the version | The notes come from it; a missing section means nobody wrote them |
| The binary does not misreport itself | See below |
| **Benchmark report exists** | Final releases only — the rule above |

Then, after the build:

| Check | |
|---|---|
| Determinism | identical output across 1, 2, 4 and 8 threads |
| Parity | byte-identical to the upstream makefile build |

## What the binary says it is

```
Vynax v0.1.0-rc1 (AutoDock Vina 1.2.7)
```

Both numbers, one greppable line. Vynax's version comes from `git describe`;
the baseline is a compile-time constant, because `git describe` follows
**Vynax's** tags and says nothing about upstream.

This was [#77](https://github.com/fabiobove-dr/vynax/issues/77), and it blocked
the first release. The string used to be upstream's name prefixed to Vynax's
`git describe`, so tagging `v0.1.0` made the binary announce itself as
`AutoDock Vina v0.1.0` — a release upstream has never made — in the header of
every log and every output file. That string is exactly what a reader uses to
attribute a result, and it inverted the real relationship: Vynax 0.1.0 is built
*on* AutoDock Vina 1.2.7.

The preflight asserts the positive on the artifact about to be shipped: it must
name Vynax, and it must record its baseline. The earlier check only looked for
the exact version being tagged, so a wrong string in any other shape passed it.

`vina_split` reports the same shape. One engine, one identity.

**The commit SHA is deliberately not in the version line.** The benchmark
framework keys runs by the binary's SHA-256, not its version string, because
two builds of the same tag are not the same engine — a version string could not
carry that distinction even if it tried, and the tag already identifies the
source in git.

## What a release contains

| Artifact | |
|---|---|
| `vynax-X.Y.Z-source.tar.gz` | source archive from the tagged commit |
| `vina-vX.Y.Z-linux-x86_64` | static binary |
| `vina_split-vX.Y.Z-linux-x86_64` | static binary |
| `vynax-vX.Y.Z-sbom.cdx.json` | CycloneDX 1.5 SBOM |
| `KNOWN-LIMITATIONS.md` | the [limitations page](limitations.md), verbatim |
| `BENCHMARK-REPORT.md` | required for a final release |
| `RELEASE-NOTES.md` | changelog section plus provenance |
| `SHA256SUMS` | over everything above |

Static binaries so they run on a machine that is not the build machine, which
is what upstream's release link does too.

### Provenance

Every release records the Vynax version, the exact commit, the upstream
baseline it derives from, what the binary reports as its version, and the build
timestamp. A version number alone does not let anyone reproduce a result.

### The SBOM

`scripts/sbom.py` reads what the binary is **actually** linked against (`ldd`)
and asks dpkg which package each library came from, so it describes the build
that happened rather than what the build files say should happen.

It is deliberately not syft or cyclonedx-cli. The dependency set here is Boost
plus the C++ runtime, discovering it is a dozen lines, and a new third-party
tool in the release path would need its own issue, a licence review and an
entry in `THIRD_PARTY_NOTICES.md` under
[AGENTS.md §8](https://github.com/fabiobove-dr/vynax/blob/develop/AGENTS.md).

Limitation worth knowing: it describes a **Debian** build, because it asks
dpkg. On another distribution the components come back as `unknown`.

## Versioning

Vynax's version line is **independent of AutoDock Vina's**. Vynax 0.1.0 is
built on AutoDock Vina 1.2.7, and both numbers appear in every release.

Semantic versioning, with one project-specific rule: **a change to numerical
output is at least a minor bump, and says so in the release notes**, whatever
the diff looks like. A patch release never changes a docking result.

## Pre-releases

A tag with a suffix — `v0.1.0-rc1`, `-alpha1`, `-beta2` — is marked as a
pre-release on GitHub and may ship without a benchmark report. When it does,
the release notes carry:

> **This pre-release ships without one.** No performance or accuracy
> measurement has been made, so nothing here is a claim about either. Do not
> quote this release as evidence of anything.

This is the one exemption, and it is loud on purpose. A quiet exemption would
make the rule above decorative.

## What is not here

- **PyPI publishing.** Upstream's `pypi-build.yml` published to the package
  name `vina` on every release, which in a fork is a loaded gun pointed at
  upstream's namespace. It was deleted (#68) and is recorded in `UPSTREAM.md`.
  Publishing bindings waits on the name verification issue
  ([#6](https://github.com/fabiobove-dr/vynax/issues/6)).
- **macOS and Windows binaries.** Upstream's makefiles for both are present and
  unmodified, but nothing builds or tests them in CI, so shipping a binary
  nobody has run would be a claim the project cannot support.
- **Signed artifacts.** Checksums only, for now.
