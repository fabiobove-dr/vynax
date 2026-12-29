# Docking workflows

The engine is **byte-for-byte identical to AutoDock Vina 1.2.7**, so upstream's
tutorials are correct for Vynax exactly as they stand. They are linked here
rather than paraphrased: a rewrite would be a worse copy that drifts out of
step, and these were written by the people who wrote the engine.

!!! info "Attribution"

    The tutorials below are the work of the
    [Forli Lab at Scripps Research](https://forlilab.org/) and are part of the
    AutoDock Vina documentation. The source is in this repository under
    `docs/source/`, carried over from upstream unmodified.

| Workflow | Tutorial | Covered by Vynax's tests |
|---|---|---|
| Basic (rigid receptor) | [Basic docking](https://autodock-vina.readthedocs.io/en/latest/docking_basic.html) | yes |
| Flexible side chains | [Flexible docking](https://autodock-vina.readthedocs.io/en/latest/docking_flexible.html) | yes |
| Macrocycles | [Docking with macrocycles](https://autodock-vina.readthedocs.io/en/latest/docking_macrocycle.html) | yes — but see [limitations](limitations.md#macrocycle-and-glue-atoms-get-the-wrong-van-der-waals-radii) |
| Multiple ligands | [Multiple ligands](https://autodock-vina.readthedocs.io/en/latest/docking_multiple_ligands.html) | yes |
| Batch | [Docking in batch](https://autodock-vina.readthedocs.io/en/latest/docking_in_batch.html) | yes |
| Hydrated | [Hydrated docking](https://autodock-vina.readthedocs.io/en/latest/docking_hydrated.html) | yes |
| Zinc metalloproteins | [Docking with zinc](https://autodock-vina.readthedocs.io/en/latest/docking_zinc.html) | **no** |
| Python scripting | [Python scripting](https://autodock-vina.readthedocs.io/en/latest/docking_python.html) | yes |

## What Vynax adds

Nothing to the workflows themselves, yet. What it adds is a check that they
still run: `make test-integration` exercises every row marked *yes* above, end
to end, asserting that the run completes, that the output is well-formed, that
poses are ranked best-first, and that arguments are still plumbed through.

Those tests assert **structure, never numbers**. A test asserting an energy
belongs in the regression suite, where the number's provenance is recorded.

## Preparing input

Vynax does not ship receptor and ligand preparation. That is
[Meeko](https://github.com/forlilab/Meeko)'s job, and it stays a separate tool
invoked over a documented interface — which is also what keeps the licensing
boundary clean. See [Relationship to AutoDock Vina](upstream.md#licensing).

The repository's `example/` directory ships prepared PDBQT files and
precomputed maps for every workflow above, which is what the integration tests
use.

## A note on reproducibility

Every example in those tutorials, and every run you intend to report, should
set `--seed` explicitly. Vina is deterministic given a seed, and Vynax
[verifies that](verification.md#results-do-not-depend-on-thread-count) on every
push, including across thread counts.

`--randomize_only` used to be an exception, ignoring the seed it was given.
That was Vynax's first [divergence from upstream](upstream.md) to fix. A run
that omits `--seed` altogether still gets an automatic one that
[may not be passable back](limitations.md#an-automatic-seed-can-be-negative-and-cannot-be-passed-back).
