# Virtual screening enrichment

Pose recovery and affinity correlation cannot answer the screening question.
An engine can place every pose beautifully and still rank a library in an
order that would waste a campaign.

## The trap this is built around

**Ties.** Docking scores are reported to two decimals, so a library of 50 000
compounds produces large groups with identical scores. Sorting them puts
whatever the input order happened to be at the top — and if the actives were
loaded first, which is how these files are usually assembled, the enrichment
factor measures the file's layout rather than the engine's ranking.

That failure is silent, reproducible, and flattering. The three worst
properties a bug can have.

So every metric here is **permutation invariant** — a test shuffles the input
five ways and asserts nothing moves — and enrichment carries two numbers:

```
EF1% = 0.00 to 20.00 (100 compounds tied across the cutoff)
```

The best and the worst arrangement consistent with the ties. When they
differ, **the ranking does not determine the metric**, and a reader has to see
that rather than be handed the midpoint. A midpoint looks like a measurement.

A tie that lies entirely inside the cutoff is unambiguous and reports one
number. Only a tie *spanning* the boundary splits the bounds.

ROC AUC needs no such pair: the Mann-Whitney form with half credit for ties is
the average-rank policy, and permutation invariant by construction. An
entirely tied library scores 0.5, which is the honest answer.

## The other things that quietly inflate a screening result

**A failed active is not a missing row.** An engine that crashes on the hard
actives and is scored on the rest reports the enrichment of an easier library
than the one it was given. Failures stay in the denominator, ranked last, in
both score directions.

**Labels never choose anything.** Picking the best seed, pose or configuration
by seeing which retrieved more actives is training on the test set with extra
steps. `best_pose_per_compound` ranks by score alone, and the API offers no
way to select by label.

**Unlabelled compounds are not decoys.** A library usually contains compounds
nobody has tested. Counting them inactive invents data; dropping them silently
changes the denominator. They are excluded and reported as coverage.

**Duplicate compound IDs are refused**, not de-duplicated. The same compound
twice has two votes on the result. Collapsing poses is a separate, explicit
step.

**One class is undefined, not zero.** A target with no actives is a question
with no answer. Scoring it zero would drag a macro-average down with a
non-measurement.

**Score direction is stated, never inferred.** Docking affinities are negative
and lower is better; a learned score is usually the reverse. Guessing from the
data works until a scoring function changes convention, and then it silently
inverts every result.

## Averaging is per target

A library with one enormous target and ten small ones is one experiment
repeated, not eleven. Micro-averaging lets the big target decide the headline,
so the unit of replication here is the target, and intervals are computed over
target means.

`hit_rate` — the proportion of targets beating random — uses the
**pessimistic** bound on purpose. A target that only beats random in the best
arrangement of its ties has not been shown to beat random.

## What has not been done

**No screening set is usable yet, and the licence review is why.**

DUD-E is the obvious benchmark, and its review came back empty:
<https://dude.docking.org/terms> contains only `Copyright 2009-2024 The Irwin
Lab and the UC Regents`. No grant, no permitted-use statement. The homepage
says "free to use" in prose, which is not a licence. The registry records it
as `commercial_use: unclear` — deliberately distinct from `unreviewed`,
because somebody looked, so nobody can later discover an overlooked
permission. `dataset fetch dud-e` refuses, with no acknowledgement flag to
override it.

So:

- **Nothing here has run on a real library.** Every test is hand-computed or
  synthetic.
- **DUD-E's decoy bias is recorded but not corrected.** Its decoys are
  property-matched and topologically distinct, which inflates enrichment for
  any method sensitive to topology. The authors published DUDE-Z partly for
  this reason. If DUD-E ever becomes usable here, every report must say so.
- **No per-target results flow into the report layer** (#26) yet, because
  there is nothing to flow.
- **`evaluate_target` is not called by the runner.** Wiring it needs labelled
  input the registry cannot currently supply.
