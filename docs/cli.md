# Command line

!!! info "Generated from the engine"

    This page is produced by `scripts/gen-cli-docs.py` from the built binary's
    own `--help_advanced` output, so it cannot drift from the binary it
    documents. Do not edit it by hand.

    Vynax Vynax v1.2.7-31-gea1d6a0-mod (AutoDock Vina 1.2.7)

Every option below is AutoDock Vina 1.2.7's. Vynax has added none and removed
none — see [Relationship to AutoDock Vina](upstream.md).

!!! warning "Always set `--seed`"

    The search is stochastic. Without a fixed seed a run is not reproducible,
    and an unreproducible number cannot be compared with anything. A run that
    omits `--seed` gets an automatic one that
    [may not be passable back](limitations.md#an-automatic-seed-can-be-negative-and-cannot-be-passed-back),
    so it cannot always be repeated from its own log.

## Input
```
  --receptor arg                        rigid part of the receptor (PDBQT)
  --flex arg                            flexible side chains, if any (PDBQT)
  --ligand arg                          ligand (PDBQT)
  --batch arg                           batch directory or ligands (PDBQT)
  --scoring arg (=vina)                 scoring function (ad4, vina or vinardo)
```
## Search space (required)
```
  --maps arg                            affinity maps for the autodock4.2 (ad4)
                                        or vina scoring function
  --center_x arg                        X coordinate of the center (Angstrom)
  --center_y arg                        Y coordinate of the center (Angstrom)
  --center_z arg                        Z coordinate of the center (Angstrom)
  --size_x arg                          size in the X dimension (Angstrom)
  --size_y arg                          size in the Y dimension (Angstrom)
  --size_z arg                          size in the Z dimension (Angstrom)
  --autobox                             set maps dimensions based on input 
                                        ligand(s) (for --score_only and 
                                        --local_only)
```
## Output (optional)
```
  --out arg                             output models (PDBQT), the default is 
                                        chosen based on the ligand file name
  --dir arg                             output directory for batch mode
  --write_maps arg                      output filename (directory + prefix 
                                        name) for maps. Option 
                                        --force_even_voxels may be needed to 
                                        comply with .map format
```
## Advanced options (see the manual)
```
  --score_only                          score only - search space can be 
                                        omitted
  --local_only                          do local search only
  --unbound_energy arg (=nan)           Explicitly set the Unbound System's 
                                        Energy for --score_only jobs
  --no_refine                           when --receptor is provided, do not use
                                        explicit receptor atoms (instead of 
                                        precalculated grids) for: (1) local 
                                        optimization and scoring after docking,
                                        (2) --local_only jobs, and (3) 
                                        --score_only jobs
  --force_even_voxels                   calculated grid maps will have an even 
                                        number of voxels (intervals) in each 
                                        dimension (odd number of grid points)
  --randomize_only                      randomize input, attempting to avoid 
                                        clashes
  --weight_gauss1 arg (=-0.035579)      gauss_1 weight
  --weight_gauss2 arg (=-0.005156)      gauss_2 weight
  --weight_repulsion arg (=0.84024500000000002)
                                        repulsion weight
  --weight_hydrophobic arg (=-0.035069000000000003)
                                        hydrophobic weight
  --weight_hydrogen arg (=-0.58743900000000004)
                                        Hydrogen bond weight
  --weight_rot arg (=0.058459999999999998)
                                        N_rot weight
  --weight_vinardo_gauss1 arg (=-0.044999999999999998)
                                        Vinardo gauss_1 weight
  --weight_vinardo_repulsion arg (=0.80000000000000004)
                                        Vinardo repulsion weight
  --weight_vinardo_hydrophobic arg (=-0.035000000000000003)
                                        Vinardo hydrophobic weight
  --weight_vinardo_hydrogen arg (=-0.59999999999999998)
                                        Vinardo Hydrogen bond weight
  --weight_vinardo_rot arg (=0.058459999999999998)
                                        Vinardo N_rot weight
  --weight_ad4_vdw arg (=0.16619999999999999)
                                        ad4_vdw weight
  --weight_ad4_hb arg (=0.12089999999999999)
                                        ad4_hb weight
  --weight_ad4_elec arg (=0.1406)       ad4_elec weight
  --weight_ad4_dsolv arg (=0.13220000000000001)
                                        ad4_dsolv weight
  --weight_ad4_rot arg (=0.29830000000000001)
                                        ad4_rot weight
  --weight_glue arg (=50)               macrocycle glue weight
```
## Misc (optional)
```
  --cpu arg (=0)                        the number of CPUs to use (the default 
                                        is to try to detect the number of CPUs 
                                        or, failing that, use 1)
  --seed arg (=0)                       explicit random seed
  --exhaustiveness arg (=8)             exhaustiveness of the global search 
                                        (roughly proportional to time): 1+
  --max_evals arg (=0)                  number of evaluations in each MC run 
                                        (if zero, which is the default, the 
                                        number of MC steps is based on 
                                        heuristics)
  --num_modes arg (=9)                  maximum number of binding modes to 
                                        generate
  --min_rmsd arg (=1)                   minimum RMSD between output poses
  --energy_range arg (=3)               maximum energy difference between the 
                                        best binding mode and the worst one 
                                        displayed (kcal/mol)
  --spacing arg (=0.375)                grid spacing (Angstrom)
  --verbosity arg (=1)                  verbosity (0=no output, 1=normal, 
                                        2=verbose)
```
## Configuration file (optional)
```
  --config arg                          the above options can be put here
```
## Information (optional)
```
  --help                                display usage summary
  --help_advanced                       display usage summary with advanced 
                                        options
  --version                             display program version
```

## Configuration files

Any of the options above can go in a file passed with `--config`, one
`key = value` per line. The box files shipped under `example/` are in
exactly that format, and an integration test asserts that `--config`
and the equivalent explicit flags produce the same answer.

```
center_x = 15.190
center_y = 53.903
center_z = 16.917
size_x = 20.000
size_y = 20.000
size_z = 20.000
```
