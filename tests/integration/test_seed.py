"""Does `--seed` actually seed the run?

Determinism given a seed is the premise everything else in this project rests
on. Every benchmark row, every regression baseline and every reproduction
records a seed and assumes that seed produced the numbers beside it. Where
that is not true, the record is worse than missing: it looks reproducible.

These tests are split by what they are for. `test_the_same_seed_docks_the
_same_way` asserts the property we want and must never break. The two marked
INHERITED BUG assert the opposite, on the one path where it does not hold —
see #57, and the comment on each.
"""

from __future__ import annotations

import re

import pytest
from conftest import EXAMPLE, box_from_file

BASIC = EXAMPLE / "basic_docking" / "solution"
RECEPTOR = BASIC / "1iep_receptor.pdbqt"
LIGAND = BASIC / "1iep_ligand.pdbqt"
BOX = BASIC / "1iep_receptor.box.txt"

SEED = "42"


def logged_seed(output: str) -> int:
    """The seed the engine says it used, from its own log line.

    Both the docking and the randomization paths print `(random seed: N)`.
    Which N that is, and whether it is the one that was asked for, is the
    whole question here.
    """
    found = re.search(r"random seed:\s*(-?\d+)", output)
    if found is None:
        raise AssertionError(f"no seed in the engine's output:\n{output}")
    return int(found.group(1))


def coordinates(path) -> list[str]:
    """The coordinate columns of every atom record, as written."""
    return [
        line[30:54] for line in path.read_text().splitlines() if line.startswith(("ATOM", "HETATM"))
    ]


def randomize(run_vina, out, seed: str = SEED):
    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        LIGAND,
        *box_from_file(BOX),
        "--randomize_only",
        "--seed",
        seed,
        "--out",
        out,
    )
    assert result.ok, f"--randomize_only failed\n{result}"
    return result


@pytest.mark.requires_engine
def test_the_same_seed_docks_the_same_way(run_vina, tmp_path):
    """The property the whole project depends on. This one must not break."""
    outputs = []
    for run in range(3):
        out = tmp_path / f"dock_{run}.pdbqt"
        result = run_vina(
            "--receptor",
            RECEPTOR,
            "--ligand",
            LIGAND,
            *box_from_file(BOX),
            "--exhaustiveness",
            "1",
            "--cpu",
            "1",
            "--seed",
            SEED,
            "--out",
            out,
        )
        assert result.ok, f"docking failed\n{result}"
        assert logged_seed(result.output) == int(SEED), (
            "docking logged a seed other than the one requested"
        )
        outputs.append(coordinates(out))

    assert outputs[0] == outputs[1] == outputs[2], (
        "three processes, one seed, three different poses: determinism is gone"
    )


# ── INHERITED BUG (#57) ───────────────────────────────────────────────────────
#
# `Vina::randomize` calls `generate_seed()` with its default argument of 0
# (`src/lib/vina.cpp:641`). `generate_seed(0)` means "pick one for me" and
# returns `auto_seed()`, which is built from the process id and the clock. So
# the seed the caller asked for is discarded on this path, while
# `global_search` uses `m_seed` correctly (`src/lib/vina.cpp:887`).
#
# The consequence is not that randomization is random -- it is meant to be.
# It is that `--seed N --randomize_only` is **not** reproducible while
# claiming to be, and a benchmark recording seed N beside a starting conformer
# records a seed that did not generate it.
#
# Inherited from AutoDock Vina 1.2.7 -- not introduced by Vynax, and
# deliberately NOT fixed here: the fix changes the output of every
# `--randomize_only` run, which makes it its own pull request with its own
# evidence (#57 asks for exactly that order). Until then these tests exist so
# the behaviour cannot change by accident, in either direction. When the fix
# lands, both of them invert.


@pytest.mark.requires_engine
def test_randomize_discards_the_requested_seed(run_vina, tmp_path):
    """Should be: the logged seed is the one that was asked for."""
    result = randomize(run_vina, tmp_path / "random.pdbqt")

    assert logged_seed(result.output) != int(SEED), (
        "--randomize_only now honours --seed. That is the right behaviour and "
        "#57's fix: invert this test and the one below, and say so in the "
        "pull request."
    )


@pytest.mark.requires_engine
def test_randomize_is_not_reproducible_across_processes(run_vina, tmp_path):
    """Should be: same seed, same starting conformer, every time.

    Separate processes, because `auto_seed` mixes in the process id: within
    one process the bug is harder to see, and a benchmark runs one process
    per job.
    """
    seeds, poses = [], []
    for run in range(3):
        out = tmp_path / f"random_{run}.pdbqt"
        seeds.append(logged_seed(randomize(run_vina, out).output))
        poses.append(coordinates(out))

    assert len(set(seeds)) == 3, (
        f"expected three unrelated auto-seeds, got {seeds}. If they now agree, "
        f"#57 may be fixed -- check the logged seed against --seed."
    )
    assert poses[0] != poses[1] != poses[2], (
        "the conformers agree across processes, which they cannot if each run "
        "drew a different seed. Either #57 is fixed or this test is wrong."
    )
