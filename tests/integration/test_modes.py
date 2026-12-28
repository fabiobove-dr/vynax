"""The engine's non-docking modes, batch mode, and the AD4 scoring path."""

from __future__ import annotations

import shutil

import pdbqt
import pytest
from conftest import EXAMPLE, box_from_file

BASIC = EXAMPLE / "basic_docking" / "solution"
RECEPTOR = BASIC / "1iep_receptor.pdbqt"
LIGAND = BASIC / "1iep_ligand.pdbqt"
BOX = BASIC / "1iep_receptor.box.txt"

HYDRATED = EXAMPLE / "hydrated_docking" / "solution"


@pytest.mark.requires_engine
def test_score_only_reports_an_affinity_without_searching(run_vina):
    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        LIGAND,
        *box_from_file(BOX),
        "--score_only",
    )

    assert result.ok, f"--score_only failed\n{result}"
    assert "Estimated Free Energy of Binding" in result.output, (
        f"--score_only printed no affinity\n{result}"
    )


@pytest.mark.requires_engine
def test_local_only_refines_without_a_global_search(run_vina, tmp_path):
    out = tmp_path / "local.pdbqt"

    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        LIGAND,
        *box_from_file(BOX),
        "--local_only",
        "--seed",
        "42",
        "--out",
        out,
    )

    assert result.ok, f"--local_only failed\n{result}"
    pdbqt.assert_well_formed(out)


@pytest.mark.requires_engine
def test_randomize_only_moves_the_ligand(run_vina, tmp_path):
    out = tmp_path / "random.pdbqt"

    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        LIGAND,
        *box_from_file(BOX),
        "--randomize_only",
        "--seed",
        "42",
        "--out",
        out,
    )

    assert result.ok, f"--randomize_only failed\n{result}"
    randomized = pdbqt.assert_well_formed(out)
    original = pdbqt.parse(LIGAND)[0]

    assert randomized[0].atom_count == original.atom_count, (
        "randomizing changed the number of atoms"
    )
    moved = [a[1:] != b[1:] for a, b in zip(randomized[0].atoms, original.atoms, strict=True)]
    assert any(moved), "--randomize_only left every coordinate unchanged"


@pytest.mark.slow
@pytest.mark.requires_engine
def test_batch_mode_writes_one_output_per_ligand(run_vina, standard_args, tmp_path):
    """Batch mode is easy to break without noticing: nothing fails, there are
    simply fewer files than ligands."""
    ligands = tmp_path / "ligands"
    ligands.mkdir()
    multi = EXAMPLE / "mulitple_ligands_docking" / "solution"
    for name in ("5x72_ligand_p59.pdbqt", "5x72_ligand_p69.pdbqt"):
        shutil.copy(multi / name, ligands / name)

    out_dir = tmp_path / "batch_out"
    out_dir.mkdir()

    result = run_vina(
        "--receptor",
        multi / "5x72_receptor.pdbqt",
        "--batch",
        *sorted(ligands.glob("*.pdbqt")),
        *box_from_file(multi / "5x72_receptor.box.txt"),
        *standard_args,
        "--dir",
        out_dir,
    )

    assert result.ok, f"batch docking failed\n{result}"

    written = sorted(out_dir.glob("*.pdbqt"))
    assert len(written) == 2, (
        f"batch mode wrote {len(written)} file(s) for 2 ligands: {[p.name for p in written]}"
    )
    for path in written:
        pdbqt.assert_well_formed(path)


@pytest.mark.slow
@pytest.mark.requires_engine
def test_ad4_scoring_with_precomputed_maps(run_vina, standard_args, tmp_path):
    """The AD4 path takes maps instead of a box, and is the one hydrated
    docking runs on. It shares almost no code with the Vina path above."""
    maps = HYDRATED / "1uw6_receptor.maps.fld"
    if not maps.is_file():
        pytest.skip(f"{maps} is not in the checkout")

    out = tmp_path / "ad4.pdbqt"
    result = run_vina(
        "--ligand",
        HYDRATED / "1uw6_ligand.pdbqt",
        "--maps",
        str(maps).removesuffix(".maps.fld"),
        "--scoring",
        "ad4",
        *standard_args,
        "--out",
        out,
    )

    assert result.ok, f"ad4 docking with maps failed\n{result}"
    poses = pdbqt.assert_well_formed(out)
    pdbqt.assert_ranked_by_affinity(poses)


@pytest.mark.requires_engine
@pytest.mark.parametrize("scoring", ["vina", "vinardo"])
def test_scoring_functions_are_selectable(run_vina, scoring):
    """Both Vina scoring functions must at least be reachable from the CLI."""
    result = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        LIGAND,
        *box_from_file(BOX),
        "--scoring",
        scoring,
        "--score_only",
    )

    assert result.ok, f"--scoring {scoring} failed\n{result}"
    assert "Estimated Free Energy of Binding" in result.output


@pytest.mark.requires_engine
def test_config_file_is_equivalent_to_explicit_arguments(run_vina, tmp_path):
    """`--config` takes the same box files example/ ships. If it drifts from
    the explicit flags, every documented recipe silently stops matching."""
    explicit = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        LIGAND,
        *box_from_file(BOX),
        "--score_only",
    )
    via_config = run_vina(
        "--receptor",
        RECEPTOR,
        "--ligand",
        LIGAND,
        "--config",
        BOX,
        "--score_only",
    )

    assert explicit.ok and via_config.ok, f"explicit:\n{explicit}\n\nconfig:\n{via_config}"

    def affinity(text: str) -> str:
        for line in text.splitlines():
            if "Estimated Free Energy of Binding" in line:
                return line.strip()
        raise AssertionError("no affinity line found")

    assert affinity(explicit.output) == affinity(via_config.output)


@pytest.mark.slow
@pytest.mark.requires_engine
def test_hydrated_docking_handles_explicit_waters(run_vina, standard_args, tmp_path):
    """Hydrated docking attaches explicit water (W) atoms to the ligand and
    lets the search decide which survive. The W type is the one atom type that
    exists only for this workflow, so nothing else in the suite reaches it."""
    ligand = HYDRATED / "1uw6_ligand.pdbqt"
    waters = [line for line in ligand.read_text().splitlines() if line.rstrip().endswith(" W")]
    assert waters, f"{ligand.name} carries no W atoms, so this is not a hydrated ligand"

    out = tmp_path / "hydrated.pdbqt"
    result = run_vina(
        "--ligand",
        ligand,
        "--maps",
        str(HYDRATED / "1uw6_receptor"),
        "--scoring",
        "ad4",
        *standard_args,
        "--out",
        out,
    )

    assert result.ok, f"hydrated docking failed\n{result}"
    poses = pdbqt.assert_well_formed(out)
    pdbqt.assert_ranked_by_affinity(poses)
