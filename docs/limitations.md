# Known limitations

A documentation site that oversells is worse than none for a project built on
credibility. This page is the counterweight to the rest of the site, and it is
maintained as carefully as the claims are.

If you are deciding whether to use Vynax today, read this page first.

## Vynax is pre-alpha and currently has no advantages over AutoDock Vina

The engine is **byte-for-byte identical to AutoDock Vina 1.2.7**. It is not
faster, not more accurate, and offers no capability upstream lacks. What exists
so far is the apparatus for measuring claims, not the claims.

If you need a docking engine today,
[use AutoDock Vina](https://github.com/ccsb-scripps/AutoDock-Vina). Vynax is
worth your attention when it can show evidence, and it cannot yet.

## Inherited defects

These are bugs in AutoDock Vina 1.2.7 that Vynax has found and **not fixed**.
They are not fixed because correcting any of them changes docking output, which
makes it a scientific change requiring its own evidence — and the benchmark
framework that would produce that evidence does not exist yet.

### Macrocycle and glue atoms get the wrong van der Waals radii

The `xs_vdw_radii` and `xs_vinardo_vdw_radii` tables are written in a different
order from the `XS_TYPE_*` constants that index them. Four of the 32 atom types
therefore receive another type's radius:

| Type | Actual radius | Should be |
|---|---|---|
| `G0` (glue pseudo-atom) | 1.9 Å | 0.0 Å |
| `G1` (glue pseudo-atom) | 1.9 Å | 0.0 Å |
| `C_H_CG3` (ring-closure carbon) | 0.0 Å | 1.9 Å |
| `C_P_CG3` (ring-closure carbon) | 0.0 Å | 1.9 Å |

Both the Vina and Vinardo tables carry the same mis-ordering.

These types are assigned to real atoms during **macrocycle docking**, and the
radius feeds `optimal_distance`, on which every Vina scoring term is built. The
values are reachable, not dead parameters.

**How much this changes macrocycle results has not been measured.** Saying
otherwise without the measurement would be the precise failure this project
exists to avoid. Tracked as
[#70](https://github.com/fabiobove-dr/vynax/issues/70). The current behaviour
is pinned by a unit test so that it cannot change unnoticed in either
direction.

### Map files are parsed without error checking

`cache.cpp` and `ad4cache.cpp` read AutoDock grid maps with `atoi` and `atof`,
which return `0` on a malformed field rather than signalling. A truncated or
corrupt map header is therefore read as a grid spacing or point count of zero
instead of being rejected, and the run continues.

The failure is silent, and a silently wrong grid produces a silently wrong
docking result. If you generate maps in a pipeline, check them yourself.

### An automatic seed can be negative, and cannot be passed back

When no `--seed` is given, the engine chooses one from the process id and the
clock. That value can be negative — `random seed: -2003882819` is a real
observation — and a negative number cannot be passed back through `--seed`,
because the option parser reads the leading `-` as the start of another
option.

So a run made without a seed records a seed that cannot be used to repeat it.
Set `--seed` explicitly and the problem does not arise, which is why every
benchmark and test in this project does.

!!! success "Fixed: `--randomize_only` used to ignore `--seed`"

    Until [#57](https://github.com/fabiobove-dr/vynax/issues/57),
    `--randomize_only` drew a fresh automatic seed instead of the one
    supplied: three runs at `--seed 42` produced three different structures.
    The log did report the seed it had actually used, so the information was
    not lost — but a benchmark records the seed it *passed in*, and that seed
    had not generated the conformer beside it.

    This is Vynax's first deliberate divergence from AutoDock Vina 1.2.7.
    Docking output is unaffected, and was verified byte-identical rather than
    assumed. See [Relationship to AutoDock Vina](upstream.md).

!!! success "Fixed: omitting the search space read uninitialised memory"

    Until [#75](https://github.com/fabiobove-dr/vynax/issues/75), running the
    engine with a receptor and a ligand but **no box arguments** was undefined
    behaviour. `src/main/main.cpp` declared the six box parameters
    uninitialised, Boost wrote them only when the option was given, and
    nothing checked that they were — though `--help` labels the section
    *"Search space (required)"*.

    What happened next depended on what was on the stack. Usually the run
    failed. On one CI runner it completed a full docking and wrote nine poses
    with affinities around **1.4 × 10⁸ kcal/mol**, exiting **0** — a
    result-shaped file from a run that measured nothing, which is the worst
    failure mode available to this project.

    The engine now names the missing arguments and exits non-zero before
    anything is constructed or written. Valid input is unchanged.

    Two things worth keeping from the episode. **ASan and UBSan did not catch
    it**: reading uninitialised stack memory is MemorySanitizer's territory,
    and MSan needs an instrumented libc++ and Boost to be usable at all.
    Valgrind found it in one run with no instrumentation. And the test that
    caught it looked like a flaky test — the intermittency *was* the symptom.

### A throwing destructor in the thread pool

`~parallel_for` joins its thread group, and the join can throw. An exception
escaping a destructor during stack unwinding terminates the process. In
practice the paths that would throw are interruption and resource-exhaustion
cases that already mean the run is lost, but the failure mode is abrupt rather
than reported.

## Gaps in what is tested

- **Zinc metalloprotein docking** has no test, though example inputs ship with
  the repository.
- **`--write_maps`** has no test.
- **Branch coverage is 55.3%.** Branches are where untested error paths hide,
  including the map-parsing failures above.
- **`cache.cpp` is 30.7% covered** and is the hottest code in the engine.
- **Windows and macOS are not built in CI.** Upstream's makefiles for both are
  present and unmodified, but nothing checks them.
- The integration tests run at exhaustiveness 1. They exercise code paths and
  say nothing about pose quality.

## Gaps in what is measured

- **No accuracy has been measured.** No RMSD, no success rate, no enrichment.
- **No performance has been measured.** No timing has been published and no
  optimisation has been made.
- **No regression baseline exists.** Builds are compared against each other,
  not against a stored reference.

## Limitations inherited from the method

These are properties of AutoDock Vina's approach rather than defects, and they
apply to Vynax exactly as they apply to upstream.

- **The scoring function is empirical.** It was fitted to a training set and
  its accuracy on a new target is not predictable from first principles.
- **The receptor is rigid** unless side chains are explicitly made flexible,
  and even then only those side chains move. Backbone rearrangement on binding
  is not modelled.
- **Solvation is implicit** and crudely so. Explicit water is available only
  through hydrated docking, which attaches waters to the ligand.
- **The potential is discontinuous at the 8 Å cutoff.** The `gauss2` term is
  still worth about 70% of its peak at 7.999 Å and exactly zero at 8.0 Å. This
  is inherited behaviour, pinned by a test.
- **Search is stochastic.** Results depend on the seed and on exhaustiveness. A
  single run at low exhaustiveness is not a result.
- **Entropy and protonation** are handled approximately or not at all.

## Reporting something this page is missing

If you find a defect, especially one that changes a number, please
[open an issue](https://github.com/fabiobove-dr/vynax/issues/new/choose). A
wrong docking result is a bug rather than a security vulnerability; see
[SECURITY.md](https://github.com/fabiobove-dr/vynax/blob/develop/SECURITY.md)
for the distinction and for how to report the other kind.
