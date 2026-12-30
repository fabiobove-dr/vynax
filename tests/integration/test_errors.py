"""What the engine does with input it cannot use.

`parse_pdbqt.cpp` is the attack surface: it reads files the user did not write
and may not have inspected. The bar asserted here is low but not negotiable —
a bad file must produce a message naming the problem, and must not crash, hang
or silently produce a pose from nothing.
"""

from __future__ import annotations

import pytest
from conftest import EXAMPLE, box_from_file

BASIC = EXAMPLE / "basic_docking" / "solution"
RECEPTOR = BASIC / "1iep_receptor.pdbqt"
LIGAND = BASIC / "1iep_ligand.pdbqt"
BOX = BASIC / "1iep_receptor.box.txt"

# 134 is SIGABRT, 139 is SIGSEGV. An uncaught C++ exception reaching main
# gives 134 too, which is why the assertion is on the message as well.
CRASH_CODES = {134, 139, -6, -11}


def _assert_failed_cleanly(result, *, expect: str | None = None) -> None:
    assert not result.ok, f"invalid input was accepted\n{result}"
    assert result.returncode not in CRASH_CODES, (
        f"the engine crashed (exit {result.returncode}) instead of reporting the problem\n{result}"
    )
    assert result.output.strip(), f"the engine failed silently\n{result}"
    if expect:
        assert expect.lower() in result.output.lower(), (
            f"the error message does not mention {expect!r}\n{result}"
        )


@pytest.mark.requires_engine
def test_missing_ligand_file(run_vina, tmp_path):
    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        tmp_path / "does_not_exist.pdbqt",
        *box_from_file(BOX),
        "--score_only",
    )
    _assert_failed_cleanly(result)


@pytest.mark.requires_engine
def test_missing_receptor_file(run_vina, tmp_path):
    result = run_vina(
        "--receptor",
        tmp_path / "does_not_exist.pdbqt",
        "--ligand",
        LIGAND,
        *box_from_file(BOX),
        "--score_only",
    )
    _assert_failed_cleanly(result)


@pytest.mark.requires_engine
def test_empty_ligand_file(run_vina, tmp_path):
    empty = tmp_path / "empty.pdbqt"
    empty.write_text("")

    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        empty,
        *box_from_file(BOX),
        "--score_only",
    )
    _assert_failed_cleanly(result)


@pytest.mark.requires_engine
def test_ligand_that_is_not_pdbqt(run_vina, tmp_path):
    """A user pointing at the wrong file is the commonest mistake there is."""
    wrong = tmp_path / "notes.txt"
    wrong.write_text("this is not a molecule\nnor is this line\n")

    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        wrong,
        *box_from_file(BOX),
        "--score_only",
    )
    _assert_failed_cleanly(result)


@pytest.mark.requires_engine
def test_truncated_ligand_file(run_vina, tmp_path):
    """Half a molecule: the header parses, the body stops mid-record. This is
    what a failed download or a full disk leaves behind."""
    lines = LIGAND.read_text().splitlines(keepends=True)
    truncated = tmp_path / "truncated.pdbqt"
    truncated.write_text("".join(lines[: len(lines) // 2]))

    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        truncated,
        *box_from_file(BOX),
        "--score_only",
    )
    _assert_failed_cleanly(result)


# Fixed in #75. With no box arguments the engine used to read six uninitialised
# doubles, so what happened next depended on what was on the stack: usually the
# run failed, which is why this test passed locally for two pull requests, but
# on one CI runner the garbage was accepted and the engine completed a full
# docking, wrote nine poses with affinities around 1.4e+08 kcal/mol, and exited
# 0. The intermittency was the symptom, not a flaky test.
#
# The box is now validated before the engine is constructed, so nothing is
# written on this path. The two tests below cover the halves separately: that
# it is refused, and that it says which arguments are missing rather than only
# that something is.
@pytest.mark.requires_engine
def test_missing_search_space(run_vina):
    result = run_vina("--receptor", RECEPTOR, "--ligand", LIGAND)
    _assert_failed_cleanly(result, expect="size")


@pytest.mark.requires_engine
def test_a_partial_search_space_names_what_is_missing(run_vina):
    """Naming them matters: the usual cause is one forgotten argument."""
    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        LIGAND,
        "--center_x",
        "15.19",
        "--center_y",
        "53.903",
        "--center_z",
        "16.917",
        "--size_x",
        "20",
        "--size_y",
        "20",
    )
    _assert_failed_cleanly(result, expect="--size_z")

    # Against the "Missing:" line, not the whole output: the engine prints the
    # full option list alongside the error, so every argument's name appears
    # somewhere regardless.
    missing = next(line for line in result.output.splitlines() if "ERROR: The search space" in line)
    assert "--size_z" in missing
    assert "--size_x" not in missing, "the error named an argument that was supplied"


@pytest.mark.requires_engine
def test_autobox_does_not_excuse_a_missing_box_for_full_docking(run_vina):
    """`--autobox` substitutes for the box only with --score_only/--local_only.

    Anywhere else it is accepted and then ignored, which before #75 meant the
    uninitialised values were used while the log said "autobox".
    """
    result = run_vina("--receptor", RECEPTOR, "--ligand", LIGAND, "--autobox")
    _assert_failed_cleanly(result, expect="size")


@pytest.mark.requires_engine
def test_negative_box_size(run_vina):
    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        LIGAND,
        "--center_x",
        "15.19",
        "--center_y",
        "53.903",
        "--center_z",
        "16.917",
        "--size_x",
        "-20",
        "--size_y",
        "20",
        "--size_z",
        "20",
        "--score_only",
    )
    _assert_failed_cleanly(result)


@pytest.mark.requires_engine
def test_unknown_argument_is_rejected(run_vina):
    result = run_vina("--this_flag_does_not_exist")
    _assert_failed_cleanly(result)


@pytest.mark.requires_engine
def test_no_arguments_prints_usage(run_vina):
    """With nothing to do the engine should say what it wants, not exit 0
    having done nothing."""
    result = run_vina()
    assert result.output.strip(), "running with no arguments printed nothing"
    assert result.returncode not in CRASH_CODES, f"crashed with no arguments\n{result}"


@pytest.mark.requires_engine
def test_help_and_version_succeed(run_vina):
    for flag in ("--help", "--help_advanced", "--version"):
        result = run_vina(flag)
        assert result.ok, f"{flag} exited {result.returncode}\n{result}"
        assert result.output.strip(), f"{flag} printed nothing"


@pytest.mark.requires_engine
def test_the_version_names_vynax(run_vina):
    """The version line is the identity of the binary that produced a result.

    A result whose header names the wrong engine is unattributable, so this is
    the opposite of cosmetic (#77).
    """
    assert run_vina("--version").output.strip().startswith("Vynax ")


@pytest.mark.requires_engine
def test_the_version_does_not_claim_to_be_an_upstream_release(run_vina):
    """`git describe` follows Vynax's tags. Before #77 the string was
    "AutoDock Vina " + that, so tagging Vynax v0.1.0 made every log header
    assert an upstream release that has never existed -- and inverted the real
    relationship, since Vynax 0.1.0 is built on AutoDock Vina 1.2.7.

    The upstream name may appear only inside the parenthesised baseline.
    """
    reported = run_vina("--version").output.strip()
    before_baseline = reported.split("(")[0]
    assert "AutoDock Vina" not in before_baseline, reported


@pytest.mark.requires_engine
def test_the_version_records_the_upstream_baseline(run_vina):
    """Both numbers, in one greppable line: a reader has to be able to tell
    which AutoDock Vina a Vynax version means."""
    assert "(AutoDock Vina 1.2.7)" in run_vina("--version").output
