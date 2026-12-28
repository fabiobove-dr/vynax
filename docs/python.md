# Python API

The bindings are **unchanged from AutoDock Vina 1.2.7**. Code written against
upstream's Python API works against Vynax without modification, and that is
checked: `make test-integration` exercises the binding surface on every push.

## Building

```bash
cd build/python
python setup.py build install
```

Requires SWIG and NumPy.

## Minimal example

```python
from vina import Vina

v = Vina(sf_name="vina", cpu=4, seed=42, verbosity=1)

v.set_receptor("example/python_scripting/1iep_receptor.pdbqt")
v.set_ligand_from_file("example/python_scripting/1iep_ligand.pdbqt")

v.compute_vina_maps(center=[15.190, 53.903, 16.917], box_size=[20, 20, 20])

print(v.score())       # energy terms for the input pose
print(v.optimize())    # local refinement

v.dock(exhaustiveness=8, n_poses=9)
v.write_poses("1iep_out.pdbqt", n_poses=5, overwrite=True)
```

`seed=42` is not decoration. Without a fixed seed the run is not reproducible,
and an unreproducible number cannot be compared with anything.

## The tested surface

These are the names the integration suite asserts exist and work. If one of
them disappeared, CI would catch it — which is the point of listing them here
rather than listing everything.

| | |
|---|---|
| `Vina(sf_name, cpu, seed, verbosity)` | construct |
| `set_receptor(rigid, flex)` | load the receptor |
| `set_ligand_from_file(path)` | load one or more ligands |
| `compute_vina_maps(center, box_size)` | precompute grid maps |
| `score()` | energy terms for the current pose |
| `optimize()` | local refinement |
| `dock(exhaustiveness, n_poses)` | global search |
| `write_poses(path, n_poses, overwrite)` | write results |
| `energies(n_poses)` | per-pose terms |

A missing input file raises rather than aborting the interpreter; there is a
test for that too.

## Full reference

Upstream's
[Python scripting tutorial](https://autodock-vina.readthedocs.io/en/latest/docking_python.html)
and
[API documentation](https://autodock-vina.readthedocs.io/en/latest/vina.html)
apply unchanged. They are the work of the Forli Lab at Scripps Research.

## What Vynax does not provide

Receptor and ligand preparation. That is
[Meeko](https://github.com/forlilab/Meeko), which stays a separate tool invoked
over a documented interface — see [licensing](upstream.md#licensing) for why
that boundary matters.
