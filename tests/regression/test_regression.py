"""Every output number, against the stored baseline, exactly.

This is the test that turns "this change does not affect results" from an
opinion into a build failure when it stops being true.

What "exact" means here, precisely
──────────────────────────────────

Vina writes coordinates and energies to **three decimals**. So this suite
compares the engine's *reported* numbers exactly -- not the doubles it
computed. A change that moves a coordinate by less than 0.0005 A, or an energy
by less than 0.0005 kcal/mol, passes unseen.

That is a real limit and it is stated rather than papered over: identical
reported output does not prove identical computation. Distinguishing the two
is #60's job. What this suite does catch is every change large enough for
anyone to read, which is every change that has ever been argued about.

The tolerance is exact and has no knob. A loose tolerance silently absorbs
exactly the drift this exists to catch, and the first thing anyone does with a
tolerance is widen it until the suite is quiet.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from cases import BASELINE_FILE, load, run

CASES = load()
BASELINE = json.loads(BASELINE_FILE.read_text()) if BASELINE_FILE.exists() else None


def _engine() -> Path:
    import os
    import shutil

    override = os.environ.get("VYNAX_VINA")
    if override:
        return Path(override)
    built = Path(__file__).resolve().parents[2] / "build" / "cmake" / "vina"
    if built.exists():
        return built
    found = shutil.which("vina")
    if not found:
        pytest.skip("no vina binary; run `make build`")
    return Path(found)


pytestmark = pytest.mark.skipif(
    BASELINE is None, reason="no baseline; run scripts/generate-baseline.py"
)


@pytest.fixture(scope="session")
def engine() -> Path:
    return _engine()


@pytest.fixture(scope="session")
def observed(engine) -> dict:
    """Run every case once, and share the results.

    Per-test runs would multiply a five-minute suite by the number of
    assertions each case deserves.
    """
    return {case.id: run(case, engine).to_dict() for case in CASES}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_case_matches_the_baseline(case, observed):
    expected = BASELINE["cases"].get(case.id)
    assert expected is not None, (
        f"{case.id} has no baseline. A new case needs one recorded deliberately: "
        f"scripts/generate-baseline.py --force"
    )
    actual = observed[case.id]

    assert actual["returncode"] == expected["returncode"], (
        f"{case.id}: exit {actual['returncode']}, baseline {expected['returncode']}"
    )

    assert len(actual["poses"]) == len(expected["poses"]), (
        f"{case.id}: {len(actual['poses'])} pose(s), baseline "
        f"{len(expected['poses'])}. The search found a different number of "
        f"results, which is a bigger change than any single number moving."
    )

    for index, (got, want) in enumerate(zip(actual["poses"], expected["poses"], strict=True), start=1):
        for field in ("affinity", "rmsd_lower", "rmsd_upper"):
            assert got[field] == want[field], (
                f"{case.id}, pose {index}: {field} is {got[field]}, "
                f"baseline {want[field]}, deviation {got[field] - want[field]:+.3f}"
            )
        assert got["atoms"] == want["atoms"], (
            f"{case.id}, pose {index}: {got['atoms']} atoms, baseline {want['atoms']}"
        )
        assert got["coordinates"] == want["coordinates"], (
            f"{case.id}, pose {index}: coordinates differ from the baseline while "
            f"its energies ({got['affinity']}) do not. A pose moved without its "
            f"score changing."
        )

    assert actual["reported"] == expected["reported"], (
        f"{case.id}: reported energies differ.\n"
        f"  got      {actual['reported']}\n"
        f"  baseline {expected['reported']}"
    )


def test_results_do_not_depend_on_thread_count(observed):
    """`--cpu 1` and `--cpu 8` are the same case run two ways.

    Comparing them against each other, rather than only against their own
    baselines, catches thread dependence introduced *at the same time* as a
    re-recorded baseline -- which is the moment it would otherwise slip
    through. AGENTS.md section 7: if output varies with `--cpu`, that is a bug,
    not a trade-off.
    """
    one, eight = observed["basic-vina-cpu1"], observed["basic-vina-cpu8"]
    assert one == eight, "the same docking gave different results at 1 and 8 threads"


def test_randomize_only_honours_the_seed(observed):
    """Two seeds, two conformers. Pins the fix from #92.

    Before it, `Vina::randomize` called `generate_seed()` with its zero
    default, so every run drew a fresh seed and `--seed` was ignored. A
    baseline alone would not notice that coming back: both cases would simply
    be re-recorded. Only comparing the two seeds to each other does.
    """
    first = observed["randomize-only-s42"]["poses"][0]["coordinates"]
    second = observed["randomize-only-s7"]["poses"][0]["coordinates"]
    assert first != second, (
        "--randomize_only produced the same conformer for --seed 42 and "
        "--seed 7, so the seed is being ignored again (#92)"
    )


def test_the_baseline_records_its_provenance():
    """A baseline without provenance cannot say whether a later difference is
    a regression or a different machine."""
    provenance = BASELINE["provenance"]
    for field in ("engine_sha256", "compiler", "platform", "recorded_at", "source_commit"):
        assert provenance.get(field), f"baseline provenance has no {field}"
    assert len(provenance["engine_sha256"]) == 64


def test_the_baseline_was_not_recorded_from_a_dirty_tree():
    """Numbers recorded from uncommitted work cannot be reproduced by anyone,
    including the person who recorded them."""
    assert not BASELINE["provenance"]["source_dirty"], (
        "the baseline was recorded from a working tree with uncommitted changes"
    )


def test_the_baseline_was_not_recorded_from_a_modified_build():
    """The tree being clean when the baseline was written is not enough.

    The binary itself may have been compiled earlier, from modified sources,
    and its `git describe` says so with a `-mod` suffix. Those two facts can
    disagree, and when they do the numbers came from a build nobody else can
    make.
    """
    assert "-mod" not in BASELINE["provenance"]["engine_version"], (
        "the baseline was recorded from a binary built from a modified tree: "
        f"{BASELINE['provenance']['engine_version']}"
    )


def test_every_case_has_a_baseline_and_every_baseline_a_case():
    """A case with no baseline is untested; a baseline with no case is a
    number nobody checks any more."""
    assert {case.id for case in CASES} == set(BASELINE["cases"])
