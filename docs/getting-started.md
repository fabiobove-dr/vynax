# First docking

This repeats what `make smoke` does, by hand, so you can see each step.

The complex is **1IEP**: imatinib bound to ABL kinase. The inputs ship with the
repository, already prepared.

## Run it

```bash
make build

./build/cmake/vina \
    --receptor example/python_scripting/1iep_receptor.pdbqt \
    --ligand   example/python_scripting/1iep_ligand.pdbqt \
    --center_x 15.190 --center_y 53.903 --center_z 16.917 \
    --size_x 20 --size_y 20 --size_z 20 \
    --exhaustiveness 8 \
    --seed 42 \
    --cpu 4 \
    --out 1iep_out.pdbqt
```

## What you should see

```
mode |   affinity | dist from best mode
     | (kcal/mol) | rmsd l.b.| rmsd u.b.
-----+------------+----------+----------
   1      -13.22          0          0
   2      ...
```

**−13.22 kcal/mol** for the best pose, on any machine, at this seed. If you get
a different number, something about your build is not what this project
assumes — start with `make check-parity`.

## Why `--seed` is not optional

Vina's search is stochastic. Without a fixed seed the run is not reproducible,
and an unreproducible number cannot be compared with anything — including with
itself tomorrow.

Every test, benchmark and reported result in this project sets `--seed`
explicitly. It is worth making the habit yours too.

## Why `--cpu` does not change the answer

It does not, and that is checked on every push. A result that varied with
thread count would be a bug rather than a trade-off, and it would make every
bit-exact comparison in the project meaningless.

```bash
make check-determinism
```

## Reading the output

The output PDBQT holds one `MODEL` block per pose, best first, each carrying a
`REMARK VINA RESULT` line with the affinity and the RMSD bounds relative to the
best pose.

To split it into one file per pose:

```bash
./build/cmake/vina_split --input 1iep_out.pdbqt --ligand pose
```

## Next

- [Docking workflows](workflows.md) — flexible, macrocycle, hydrated and the rest
- [Command line](cli.md) — every option
- [Known limitations](limitations.md) — read this before trusting a result
