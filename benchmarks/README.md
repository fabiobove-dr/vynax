# The benchmark framework

Independent of the Vynax engine, on purpose. It drives any docking executable
through an adapter, so a comparison does not depend on Vynax's own code being
correct — which it would, if the benchmark lived inside the thing it measures.

If the runner only worked with Vynax, a Vynax bug and a Vynax improvement would
look the same.

That independence is tested, not asserted: `TestIndependence` checks the runner
imports nothing from the engine, and the framework has been run with `src/`,
`build/` and the `Makefile` deleted, driving a docking binary copied in as a
black box.

## Current state

**The runner exists. The benchmarks do not.** This is milestone M2's first
piece: execution, provenance, failure recording and resumption. Metrics,
statistical analysis, datasets and reporting are separate issues
([#21](https://github.com/fabiobove-dr/vynax/issues/21)–[#26](https://github.com/fabiobove-dr/vynax/issues/26)).

Nothing here can yet produce a number worth quoting.

## Using it

```bash
make benchmark-engines    # what the runner can drive, and what is built
make benchmark-smoke      # exercise the runner end to end

python3 benchmarks/runner/cli.py run \
    --config benchmarks/configurations/smoke.yaml \
    --engine vynax \
    --output benchmarks/results/smoke

python3 benchmarks/runner/cli.py summary --output benchmarks/results/smoke
```

`--binary` points an adapter at any executable, which is how an engine the
runner has never heard of gets measured.

### Resuming

A CASF-2016 run is hours long and will be interrupted. Re-running the same
`--output` continues where it stopped; `--no-resume` starts over.

Results are one JSON object per line, appended as each job finishes, so what
has been done is what is in the file and an interrupted run loses at most the
job that was in flight.

## Writing an adapter

Four methods. The runner knows nothing about what any engine means.

```python
from runner.adapter import Adapter, Job, Outcome, Pose, Result

class MyEngineAdapter(Adapter):
    name = "my-engine"

    def describe(self) -> dict:
        """Identify the engine well enough to attribute a result to it.

        Include the binary's SHA-256. A version string can be stale and a path
        means nothing on another machine, but two runs with the same binary
        hash ran the same code.
        """

    def command(self, job: Job, workdir: Path) -> list[str]:
        """The argument vector. Must set the seed explicitly."""

    def parse(self, job, workdir, returncode, stdout, stderr) -> Result:
        """Poses, or a recorded failure with its cause."""

    def prepare(self, job: Job, workdir: Path) -> None:
        """Optional: maps, format conversion. Default does nothing."""

    def available(self) -> bool:
        """False if the engine cannot run here, so an absent binary is
        reported as absent rather than as a column of bad results."""
```

Register it in `benchmarks/engines/registry.py` — a plain dictionary, because
there are two engines and adding one is three lines. A discovery mechanism
would be more code than the thing it discovers.

### Outcomes

```
ok             poses produced
crash          died on a signal
timeout        still working when the budget ran out
no_pose        exited cleanly, produced nothing usable
parse_error    produced output the adapter cannot read
missing_input  the input files are not there
```

**All six are recorded. None is ever dropped.** A crash, a timeout and an empty
result are three different things, and collapsing them into "failed" is how a
docking benchmark comes to flatter an engine exactly where it is weakest.

**Nothing is ever silently retried.** A retry hides a determinism bug, and
determinism is the precondition for every other claim this project makes.

## Provenance

Every run records, automatically:

| | |
|---|---|
| Hardware | CPU model, core count, memory, **frequency governor** |
| Toolchain | from `/etc/vynax-toolchain`, or a warning that there is none |
| Engine | path, **binary SHA-256**, reported version string |
| Experiment | name, version, dataset, dataset version, seeds, exhaustiveness |
| Timings | prepare, engine, parse — separately |

The governor is in there because it silently changes timings: a laptop on
`powersave` and a server on `performance` produce different numbers from
identical code, and the difference looks like an optimisation. The runner warns
when it is not `performance`, and when it is not running in the pinned
container.

A field a human fills in by hand is a field that is wrong by the third run, so
nothing here is entered by hand.

### What the runner cannot yet separate

AutoDock Vina does not timestamp its own phases, so the runner reports **which**
phases ran, not how long each took. The `timings_seconds` it records are its own
wall clock around prepare, engine and parse.

Separating map generation from docking for real needs the two-step
`--write_maps` then `--maps` workflow. That matters because a 2× speed-up in
docking that doubles map generation is not a speed-up — which is exactly what a
fabricated breakdown would hide, so none is fabricated.

## Configurations

Versioned YAML. A result is attributable only if the configuration that
produced it is: "we ran Astex" means nothing six months later, "we ran
astex-redock v1 with these seeds" can be checked.

```yaml
name: smoke
version: 1
dataset: repository examples
dataset_version: "example/ at the current commit"
seeds: [42, 7]          # never empty: a run without a seed is not a measurement
exhaustiveness: 4
cpu: 2
timeout_seconds: 600
complexes:
  - id: 1iep
    receptor: example/python_scripting/1iep_receptor.pdbqt
    ligand: example/python_scripting/1iep_ligand.pdbqt
    center: [15.190, 53.903, 16.917]
    size: [20.0, 20.0, 20.0]
```

Validated before anything runs. A CASF-2016 run is hours long, and discovering
a typo in a box at the end of it wastes the hours.

## Tests

```bash
python3 -m pytest benchmarks/tests/ -q
```

20 tests, a tenth of a second, **no engine required** — which is itself the
point: a suite that needed the engine would quietly make the independence claim
false.

## Still to come

| | |
|---|---|
| [#20](https://github.com/fabiobove-dr/vynax/issues/20) | AutoDock4 / AutoGrid4 adapters — external executables only, never vendored |
| [#21](https://github.com/fabiobove-dr/vynax/issues/21) | Dataset registry with provenance, checksums and licence status |
| [#22](https://github.com/fabiobove-dr/vynax/issues/22) | RMSD, pose accuracy, ranking, affinity correlation |
| [#23](https://github.com/fabiobove-dr/vynax/issues/23) | PoseBusters physical validity |
| [#24](https://github.com/fabiobove-dr/vynax/issues/24) | Timing, memory, parallel efficiency |
| [#25](https://github.com/fabiobove-dr/vynax/issues/25) | Confidence intervals and paired comparison |
| [#26](https://github.com/fabiobove-dr/vynax/issues/26) | Reports and the public dashboard |
