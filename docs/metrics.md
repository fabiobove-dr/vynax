# Scientific metrics

The numbers that decide whether a scientific change was an improvement.

```bash
make benchmark-metrics   # check the metric layer against its conformance tests
```

Two mistakes in this layer are worth more than all the rest, because both
produce plausible numbers that are wrong in a direction that flatters the
engine. The modules are built around preventing them.

## Never align the pose before measuring it

Docking asks whether the predicted pose is **in the right place**. A metric
that superimposes the pose onto the reference first has thrown that question
away and is answering a different one — whether the two have the same *shape*.

A pose in entirely the wrong pocket has the right shape.

RDKit's `GetBestRMS` aligns. Against RDKit 2026.09.3, with a pose displaced
5 Å from its reference:

```
CalcRMS before GetBestRMS : 5.0
GetBestRMS                : 0.0     ← a 5 Å error, scored perfect
CalcRMS after  GetBestRMS : 0.0     ← the probe is now mutated
```

Both lines are catastrophic. The first turns every wrong pose into a correct
one. The second is worse in practice: `GetBestRMS` **modifies the molecule it
is given**, so every later measurement of that molecule is wrong too, and
nothing in the output says so.

Vynax uses `CalcRMS`, which corrects for symmetry without aligning and without
mutating. A test asserts the `GetBestRMS` behaviour directly, so that nobody
can "simplify" the implementation into it later without a failing test
explaining why not.

## Symmetry correction is still required

The two oxygens of a carboxylate are chemically indistinguishable. A pose that
swaps them is the same pose, and must score 0.0 Å.

Without symmetry correction it scores **1.56 Å** — a correct answer reported as
a near-miss. Symmetric groups are present in most ligands, so this is not a
corner case. Tested on carboxylates and on benzene ring rotation.

## Failures count in the denominator

Silently excluding failures is the most common way a docking benchmark lies,
and it flatters an engine exactly where it is weakest.

An engine that crashes on the hard third of a set and succeeds on the rest
reports **90%** instead of **60%**. Two engines compared that way are not
comparable at all, because each is scored on its own private subset.

```python
success_rate([0.5, 1.0, None, None]).success[2.0].value   # 0.5  -- honest
success_rate([0.5, 1.0]).success[2.0].value               # 1.0  -- flattering
```

`success_rate` takes the number of *attempts*, so a crash that produced no
output at all still counts, and it raises rather than guessing if the counts
disagree.

## What is reported

| | |
|---|---|
| Pose accuracy | Success at **1.0, 2.0 and 2.5 Å**, always all three — the convention varies by paper, so reporting one invites picking the flattering one |
| Top-1 / top-N | Using **the engine's own ranking**, never re-sorted by RMSD: re-sorting measures whether a good pose was generated, not whether the engine knew which one was good |
| Ranking | Spearman and Kendall, with paired bootstrap intervals |
| Affinity | Pearson, RMSE and MAE |

Every number carries a confidence interval, because a number without one
cannot be compared. Proportions use the **Wilson** interval rather than the
normal approximation, which runs past 0 and 1 exactly where docking success
rates live — small samples, proportions near the ends.

If two intervals overlap, no difference has been measured. `Estimate.overlaps`
exists so that a report can say that rather than comparing midpoints.

## Validity: is the pose physically possible?

A pose can have an excellent RMSD and be impossible — bonds at lengths no bond
takes, an aromatic ring bent out of plane, atoms sitting inside the protein.
**Reporting RMSD alone is how a docking engine gets credit for poses no chemist
would accept.**

So the headline number in this project is *accurate **and** valid*, never
accuracy by itself.

The checks are [PoseBusters](https://github.com/maabuu/posebusters)', not ours.
Reimplementing twenty geometric and chemical tests would be twenty chances to
be subtly wrong in Vynax's own favour, and the point of an independent
benchmark is that its verdicts can be checked against somebody else's.

### What is checked

| Group | Checks | What a failure means |
|---|---|---|
| Was there anything to assess | `mol_pred_loaded`, `sanitization`, `inchi_convertible` | The file could not be read or the molecule makes no chemical sense — a parser problem, not a bad pose |
| Chemistry | `all_atoms_connected`, `no_radicals` | The molecule came apart, or has unpaired electrons |
| Ligand geometry | `bond_lengths`, `bond_angles`, `internal_steric_clash`, `aromatic_ring_flatness`, `non-aromatic_ring_non-flatness`, `double_bond_flatness`, `internal_energy` | The conformer itself is impossible, before the protein is considered |
| The pose in the pocket | `protein-ligand_maximum_distance`, `minimum_distance_to_protein`, `minimum_distance_to_*cofactors`, `minimum_distance_to_waters`, `volume_overlap_with_*` | The ligand is outside the site, or occupying the same space as something else |

Per-check failure rates are reported worst-first, not just the overall verdict.
Failures concentrated in `internal_energy` and failures concentrated in
`minimum_distance_to_protein` point at completely different fixes, and a single
`valid` flag cannot tell them apart.

### A pose that would not load is not an invalid pose

The loading checks are kept separable from the rest. Collapsing a broken file
into "physically invalid" would make a parser bug look like an engine producing
bad chemistry — a different problem with a different fix.

Unassessed poses still count in the denominator of the validity rate, for the
same reason failures count everywhere else here: an engine assessed only on the
poses it managed to produce is being scored on its own private subset.

### `redock` is refused

PoseBusters' `redock` configuration is the one most people reach for, and it
adds a column named `rmsd_≤_2å` — PoseBusters computing its own RMSD, by its
own definition.

Vynax already has an RMSD, built specifically to avoid the alignment mistake
described at the top of this page. Two RMSD definitions arriving in one report
is exactly the ambiguity that lets a benchmark quietly answer a different
question than the one asked, so `ValidityChecker` accepts only `dock` and
`mol`. Validity here, accuracy there, and the combined verdict computed from
the two where a reader can watch it happen.

### Both must hold on the same pose

This is the part that is easy to get wrong and flattering when you do.

Consider a complex whose rank 1 pose is 0.3 Å away and physically impossible,
and whose rank 2 pose is valid and 6 Å away. Accuracy alone says 100%. Validity
alone says 100%. **There is no single pose anybody could be handed.**

`accurate_and_valid` therefore masks the invalid poses and keeps the engine's
own ranking, rather than computing two rates and multiplying them. Masking and
not filtering matters too: an invalid rank 1 still occupies rank 1, so a complex
rescued only by its rank 3 pose fails top-1, exactly as it should.

## What has not been done

**No published result has been reproduced.** #22 asks for Vina's success rate
on the Astex Diverse Set to be reproduced within its confidence interval, and
that is the criterion that would turn this from code into a metric layer.

**No baseline validity rate exists for Vina 1.2.7.** #23 asks for one, and it
is blocked on the same thing: there is no dataset to establish it against, and
a validity rate measured on constructed molecules says nothing about docking.
The machinery is tested and the number is missing.

**Nothing yet converts a run's PDBQT output into molecules to assess.** Both
layers take RDKit molecules; the pipeline that reads an engine's poses and
pairs them with reference ligands arrives with the report layer (#26).

It is blocked on the dataset, not on the code: Astex is distributed under the
CCDC's own agreement, which Vynax will not scrape around. Until somebody
accepts that agreement and places the archive, the metrics are tested against
constructed cases with known answers — which catches the two mistakes above,
but does not prove the layer reproduces a real number.

See [datasets](datasets.md) for how to obtain it.

---

# Performance metrics

```bash
make benchmark-performance OUTPUT=benchmarks/results/<run>
```

## Percentiles, not means

The mean docking time is close to meaningless. Docking time distributions have
a long right tail — most complexes finish quickly, a few take many times
longer — so the mean sits between the two populations and describes neither.

A change that halves the tail and a change that adds a fixed cost to every job
move the mean in confusingly similar ways. As p50 and p99 they look as
different as they are, so p50, p95 and p99 are what gets reported.

## Measured, not estimated

`subprocess.run` reports an exit code and nothing else, so a runner built on it
can only time the engine with a stopwatch. Wall-clock alone cannot tell a
slower engine from a busier machine.

Each job is therefore launched and reaped by hand with `os.wait4`, which
returns the kernel's `rusage` for **that** child:

| | |
|---|---|
| `cpu_user_seconds`, `cpu_system_seconds` | the work actually done |
| `max_rss_kb` | peak resident memory, from `VmHWM` — absent if the process was too short to sample |
| `minor_faults`, `major_faults` | paging |
| `voluntary_switches`, `involuntary_switches` | whether it was competing for the CPU |

The context-switch counts are not padding. A run whose involuntary switches
climbed was descheduled, and its wall-clock time is a measurement of the
machine rather than of the code. `cpu per wall second` makes the same point in
one number: at `--cpu 1` it should sit just under 1.0.

!!! note "Why peak RSS does not come from `rusage` at all"
    Two separate traps, and both were hit.

    `getrusage(RUSAGE_CHILDREN)`, differenced across a job, gives correct CPU
    time and a **wrong** peak RSS: `ru_maxrss` there is a maximum over every
    child reaped so far, not a sum, so after job 40 it reports the largest of
    jobs 1–40.

    `wait4`'s per-child `ru_maxrss` has the other problem. The child's peak is
    inherited from the parent at spawn and **not reset by `exec`**, so what
    comes back is `max(parent's peak RSS, child's own peak)`. On Linux 6.14,
    with the parent holding 300 MB:

    ```
    parent rss        318672 kB
    /bin/true child   318672 kB     ← it allocated nothing
    ```

    `posix_spawn`, plain `fork` + `exec` and `preexec_fn` all behave this way.
    Left alone it puts a silent floor under every memory figure in the project,
    varying with whatever the runner happened to be holding — which is worse
    than no memory column, because it looks like a measurement.

    So peak RSS comes from `VmHWM` in `/proc/<pid>/status`, sampled on the poll
    that already happens. `VmHWM` is itself a kernel-maintained high-water
    mark, so one read gives the peak up to that moment and the error is bounded
    by what the process grew in its last 10 ms. Both traps have a regression
    test.

## Phases stay separate

`prepare`, `engine` and `parse` are reported as three distributions and never
as a total. **A 2× speed-up in docking paid for by doubling map generation is
not a speed-up**, and a single number is precisely what hides that.

The engine does not timestamp its own internal phases, so map generation and
search are not split here and are not pretended to be. Splitting them for real
needs the two-step `--write_maps` then `--maps` workflow.

## Parallel efficiency

Set `cpu: [1, 2, 4, 8]` in the configuration. The runner then docks the same
complex at the same seed at every core count, and speed-up is computed **per
complex**, against that complex's own one-core time:

```
  4 cores  speed-up  3.58x of  4.00x ideal  efficiency  89.5%  (n=4)
```

Pairing matters here for the same reason it matters everywhere else in this
project: docking time varies far more between complexes than between core
counts, so comparing the mean at eight cores with the mean at one measures
which complexes landed in each group.

Vina is deterministic across thread counts, so the paired runs must produce
identical poses. That is what makes this purely a timing comparison. If it ever
stops being true, that is a bug and not a trade-off — see
`make check-determinism`.

## Cost per 1000 ligands

Reported in CPU-hours and wall-clock hours, over **attempts** rather than
successes. An engine that crashes quickly on the hard third of a set and is
costed only on the rest looks cheap for the wrong reason.

There is no default price. `--cost-per-cpu-hour` takes a rate somebody is
actually paying, because a plausible cloud price baked into the project would
end up quoted as though it had been measured.

## Hardware counters

`vynax-bench run --perf` collects instructions, cycles, cache references and
cache misses. It is **off by default**: everything else here is outside the
engine's path, and `perf` is not.

Availability is probed once before the run, by running `perf stat`, not by
looking for the binary — `perf` is present and unusable in most containers,
where `perf_event_paranoid` denies the counters. When it is unavailable the run
says so once and continues without them; the manifest records which of the two
happened, because a result set with no counters and one whose counters were
silently skipped otherwise look identical.

A counter `perf` reports as `<not counted>` is left out rather than recorded as
zero. Zero instructions is a claim; a missing key is the truth.

## Perturbation

The parent polls for the child's exit every 10 ms, so a measured wall-clock
time may overshoot by up to that, and a timeout may fire up to 10 ms late.
Nothing else is added to the engine's path: no tracing, no preloaded library,
no instrumentation inside the process. With `--perf`, perf's own cost lands in
the counters and is reported inclusive rather than corrected — a correction
nobody can check is worse than a number everybody knows is inclusive.

## What is not measured

**Allocation counts.** `perf` does not count `malloc` calls; getting them needs
valgrind or an interposed allocator, which perturbs the engine far more than
anything here and belongs with the memory profiling work in
[#28](https://github.com/fabiobove-dr/vynax/issues/28). Peak RSS and page fault
counts are what this layer offers instead.

**Energy.** Hardware-dependent and best-effort, and deliberately out of scope.
