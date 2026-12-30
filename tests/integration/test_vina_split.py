"""`vina_split`, which splits a multi-model PDBQT into one file per pose.

It is a separate executable that links none of the engine, so nothing else in
this suite covers it.
"""

from __future__ import annotations

import subprocess

import pdbqt
import pytest
from conftest import EXAMPLE, REPO_ROOT

MULTI_POSE = EXAMPLE / "basic_docking" / "solution" / "1iep_ligand_vina_out.pdbqt"


@pytest.mark.requires_engine
def test_split_writes_one_file_per_pose(vina_split, tmp_path):
    poses = pdbqt.parse(MULTI_POSE)
    assert len(poses) > 1, f"{MULTI_POSE} does not contain several poses to split"

    result = subprocess.run(
        [str(vina_split), "--input", str(MULTI_POSE), "--ligand", str(tmp_path / "pose")],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=REPO_ROOT,
    )

    assert result.returncode == 0, (
        f"vina_split exited {result.returncode}\n{result.stdout}\n{result.stderr}"
    )

    written = sorted(tmp_path.glob("pose*.pdbqt"))
    assert len(written) == len(poses), (
        f"vina_split wrote {len(written)} file(s) for {len(poses)} pose(s)"
    )

    for path in written:
        split_poses = pdbqt.assert_well_formed(path)
        assert len(split_poses) == 1, f"{path.name} holds more than one pose"
        assert split_poses[0].atom_count == poses[0].atom_count, (
            f"{path.name} has a different atom count from the input"
        )


@pytest.mark.requires_engine
def test_split_rejects_a_missing_input(vina_split, tmp_path):
    result = subprocess.run(
        [str(vina_split), "--input", str(tmp_path / "nope.pdbqt")],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=REPO_ROOT,
    )

    assert result.returncode != 0, "vina_split accepted a file that does not exist"
    assert (result.stdout + result.stderr).strip(), "vina_split failed silently"


@pytest.mark.requires_engine
def test_split_version(vina_split):
    result = subprocess.run(
        [str(vina_split), "--version"], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0
    assert result.stdout.strip()
    # Consistent with vina's own version line (#77): one engine, one identity.
    assert result.stdout.startswith("Vynax ")
    assert "(AutoDock Vina 1.2.7)" in result.stdout
