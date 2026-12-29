"""Does `--seed` actually seed the run?

Determinism given a seed is the premise everything else in this project rests
on. Every benchmark row, every regression baseline and every reproduction
records a seed and assumes that seed produced the numbers beside it. Where
that is not true, the record is worse than missing: it looks reproducible.

Until #57 these tests were split: two of them asserted the opposite, pinning
an inherited bug on the randomization path. The bug is fixed and they now
assert the property, which is what the pinning was for.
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


# ── Fixed in #57 ─────────────────────────────────────────────────────────────
#
# `Vina::randomize` called `generate_seed()` with its default argument of 0,
# which means "pick one for me" and returns `auto_seed()` from the process id
# and the clock. The caller's seed was discarded on this path while
# `global_search` used `m_seed` correctly, so `--randomize_only --seed N` was
# not reproducible although it claimed to be.
#
# These two tests asserted that broken behaviour before the fix, so that the
# fix could be shown to change exactly what it said it would. They now assert
# the property. Divergence from upstream v1.2.7 is recorded in `UPSTREAM.md`.


@pytest.mark.requires_engine
def test_randomize_honours_the_requested_seed(run_vina, tmp_path):
    result = randomize(run_vina, tmp_path / "random.pdbqt")

    assert logged_seed(result.output) == int(SEED), (
        "--randomize_only logged a seed other than the one requested. This is "
        "#57 returning: check that Vina::randomize still reads m_seed."
    )


@pytest.mark.requires_engine
def test_randomize_is_reproducible_across_processes(run_vina, tmp_path):
    """Separate processes, because `auto_seed` mixed in the process id.

    Within one process the old bug was harder to see, and a benchmark runs
    one process per job -- which is the case that mattered.
    """
    seeds, poses = [], []
    for run in range(3):
        out = tmp_path / f"random_{run}.pdbqt"
        seeds.append(logged_seed(randomize(run_vina, out).output))
        poses.append(coordinates(out))

    assert seeds == [int(SEED)] * 3, f"expected the requested seed each time, got {seeds}"
    assert poses[0] == poses[1] == poses[2], (
        "three processes, one seed, three different starting conformers"
    )


@pytest.mark.requires_engine
def test_different_seeds_randomize_differently(run_vina, tmp_path):
    """The other half: honouring the seed must not mean ignoring it.

    A fix that returned a constant conformer would pass every assertion
    above.
    """
    first = tmp_path / "seed_42.pdbqt"
    second = tmp_path / "seed_7.pdbqt"
    randomize(run_vina, first, seed="42")
    randomize(run_vina, second, seed="7")

    assert coordinates(first) != coordinates(second), (
        "two different seeds produced the same starting conformer"
    )
