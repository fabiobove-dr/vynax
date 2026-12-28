"""The Python bindings, which are a second entry point into the same engine.

The CLI and the bindings share `src/lib` but not the code that drives it, so a
regression in one is invisible from the other. Upstream ships these bindings
unchanged and Vynax has not touched them; these tests exist so that a change
to the engine cannot break them unnoticed.

Skipped when the bindings are not built, with a message saying how. They are
built in CI, so the skip is a local convenience and never a silent gap there.
"""

from __future__ import annotations

import sys

import pytest
from conftest import EXAMPLE, REPO_ROOT

BASIC = EXAMPLE / "basic_docking" / "solution"


def _import_vina():
    """Import the bindings, adding the build output to the path if needed."""
    try:
        import vina

        return vina
    except ImportError:
        pass

    for candidate in sorted((REPO_ROOT / "build" / "python" / "build").glob("lib.*")):
        sys.path.insert(0, str(candidate))
        try:
            import vina

            return vina
        except ImportError:
            sys.path.pop(0)

    return None


vina_module = _import_vina()

pytestmark = pytest.mark.skipif(
    vina_module is None,
    reason="Python bindings are not built — run `cd build/python && python setup.py build`",
)


@pytest.fixture
def docker():
    v = vina_module.Vina(sf_name="vina", cpu=2, seed=42, verbosity=0)
    v.set_receptor(str(BASIC / "1iep_receptor.pdbqt"))
    v.set_ligand_from_file(str(BASIC / "1iep_ligand.pdbqt"))
    return v


@pytest.mark.requires_engine
def test_module_exposes_the_documented_surface():
    """The names upstream's own example script uses. If any disappears, every
    published Vina scripting recipe stops working."""
    for name in ("Vina",):
        assert hasattr(vina_module, name), f"vina.{name} is missing"

    for method in (
        "set_receptor",
        "set_ligand_from_file",
        "compute_vina_maps",
        "score",
        "optimize",
        "dock",
        "write_poses",
        "energies",
    ):
        assert hasattr(vina_module.Vina, method), f"Vina.{method} is missing"


@pytest.mark.requires_engine
def test_score_returns_the_energy_terms(docker):
    docker.compute_vina_maps(center=[15.190, 53.903, 16.917], box_size=[20, 20, 20])

    energies = docker.score()

    assert len(energies) > 0, "score() returned no terms"
    assert all(e == e for e in energies), f"score() returned NaN: {energies}"


@pytest.mark.requires_engine
def test_optimize_returns_energies(docker):
    docker.compute_vina_maps(center=[15.190, 53.903, 16.917], box_size=[20, 20, 20])

    energies = docker.optimize()

    assert len(energies) > 0
    assert all(e == e for e in energies), f"optimize() returned NaN: {energies}"


@pytest.mark.slow
@pytest.mark.requires_engine
def test_dock_and_write_poses(docker, tmp_path):
    import pdbqt

    docker.compute_vina_maps(center=[15.190, 53.903, 16.917], box_size=[20, 20, 20])
    docker.dock(exhaustiveness=1, n_poses=3)

    out = tmp_path / "python_out.pdbqt"
    docker.write_poses(str(out), n_poses=3, overwrite=True)

    poses = pdbqt.assert_well_formed(out)
    assert len(poses) <= 3
    pdbqt.assert_ranked_by_affinity(poses)


@pytest.mark.requires_engine
def test_missing_file_raises_rather_than_crashing(tmp_path):
    """A wrong path from Python must raise, not abort the interpreter."""
    v = vina_module.Vina(sf_name="vina", cpu=1, seed=42, verbosity=0)

    with pytest.raises(Exception):  # noqa: B017 — the binding's type is upstream's choice
        v.set_receptor(str(tmp_path / "does_not_exist.pdbqt"))
