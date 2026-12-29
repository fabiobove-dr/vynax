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

## What has not been done

**No published result has been reproduced.** #22 asks for Vina's success rate
on the Astex Diverse Set to be reproduced within its confidence interval, and
that is the criterion that would turn this from code into a metric layer.

It is blocked on the dataset, not on the code: Astex is distributed under the
CCDC's own agreement, which Vynax will not scrape around. Until somebody
accepts that agreement and places the archive, the metrics are tested against
constructed cases with known answers — which catches the two mistakes above,
but does not prove the layer reproduces a real number.

See [datasets](datasets.md) for how to obtain it.
