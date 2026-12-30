"""Virtual screening: did the engine put the known actives near the top?

Pose recovery and affinity correlation cannot answer this. An engine can place
every pose beautifully and still rank a library in an order that would waste a
screening campaign.

The trap this module is built around
────────────────────────────────────

**Ties.** Docking scores are reported to two decimals, so a library of 50 000
compounds produces large groups with identical scores. Sorting them puts
whatever the input order happened to be at the top, and if the actives were
loaded first -- which they usually are, because that is how these files are
assembled -- the enrichment factor measures the file's layout rather than the
engine's ranking.

That failure is silent, reproducible, and flattering. So:

- Every metric here is **permutation invariant**. A test shuffles the input
  and asserts the numbers do not move.
- `EnrichmentFactor` carries an **optimistic and a pessimistic** value: the
  best and worst arrangement consistent with the ties. When they differ, the
  ranking does not determine the metric, and a reader has to see that rather
  than be handed the midpoint.
- A tie that spans the cutoff is exactly where the two diverge, which is why
  the pair is reported rather than an average.

ROC AUC uses the Mann-Whitney form with a half credit for ties, which is the
average-rank policy and permutation invariant by construction.

The other things that quietly inflate a screening result
────────────────────────────────────────────────────────

**A failed active is not a missing row.** An engine that crashes on the hard
actives and is scored on the rest reports the enrichment of an easier library
than the one it was given. Failures stay in the denominator, ranked last.

**Labels never choose anything.** Picking the best seed, the best pose or the
best configuration by looking at which choice retrieved more actives is
training on the test set with extra steps. `best_pose_per_compound` ranks by
score only, and the API offers no way to select by label.

**Unlabelled compounds are not decoys.** A library usually contains compounds
nobody has tested. Counting them as inactive invents data; dropping them
silently changes the denominator. They are excluded from the metric and
reported as coverage.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from enum import Enum

import numpy as np

from scientific.metrics import Estimate, wilson_interval


class Label(str, Enum):
    ACTIVE = "active"
    DECOY = "decoy"
    #: Nobody has tested it. Not a decoy: counting it as one invents data.
    UNKNOWN = "unknown"


class Direction(str, Enum):
    """Which way is better. Stated, never inferred.

    Docking affinities are negative and lower is better; a machine-learning
    score is usually higher-is-better. Guessing from the sign of the data
    works until a scoring function changes convention, and then it silently
    reverses every result.
    """

    LOWER_IS_BETTER = "lower_is_better"
    HIGHER_IS_BETTER = "higher_is_better"


@dataclass(frozen=True)
class Scored:
    """One compound's result for one target.

    `score is None` means the engine produced nothing: a crash, a timeout, no
    pose. It is kept, and ranked last.
    """

    compound_id: str
    label: Label
    score: float | None


@dataclass(frozen=True)
class EnrichmentFactor:
    """Enrichment at a fraction of the library, bounded by the ties.

    `optimistic` is the best arrangement consistent with the tied scores,
    `pessimistic` the worst. If they differ, the engine's ranking does not
    determine the answer.
    """

    fraction: float
    optimistic: float
    pessimistic: float
    actives_in_library: int
    cutoff_rank: int
    tied_at_cutoff: int

    @property
    def determined(self) -> bool:
        return math.isclose(self.optimistic, self.pessimistic)

    def __str__(self) -> str:
        percent = self.fraction * 100
        if self.determined:
            return f"EF{percent:g}% = {self.optimistic:.2f}"
        return (
            f"EF{percent:g}% = {self.pessimistic:.2f} to {self.optimistic:.2f} "
            f"({self.tied_at_cutoff} compounds tied across the cutoff)"
        )


@dataclass(frozen=True)
class Coverage:
    """What the metric was actually computed over.

    Reported beside every number, because the most effective way to inflate a
    screening result is to quietly compute it over a subset.
    """

    scored: int
    failed: int
    unlabelled: int
    actives: int
    decoys: int

    @property
    def evaluated(self) -> int:
        return self.actives + self.decoys

    def __str__(self) -> str:
        return (
            f"{self.evaluated} labelled ({self.actives} active, {self.decoys} decoy); "
            f"{self.failed} produced no score; {self.unlabelled} unlabelled and excluded"
        )


def best_pose_per_compound(rows: list[Scored], direction: Direction) -> list[Scored]:
    """One row per compound, keeping its best score.

    Best **by score**, never by label. Choosing the pose that happens to be an
    active's is training on the test set with extra steps.

    A compound whose every pose failed is kept with `score=None`.
    """
    best: dict[str, Scored] = {}
    for row in rows:
        current = best.get(row.compound_id)
        if current is None:
            best[row.compound_id] = row
            continue
        if row.score is None:
            continue
        if current.score is None or _is_better(row.score, current.score, direction):
            best[row.compound_id] = row
    return list(best.values())


def _is_better(candidate: float, incumbent: float, direction: Direction) -> bool:
    if direction is Direction.LOWER_IS_BETTER:
        return candidate < incumbent
    return candidate > incumbent


def check_unique(rows: list[Scored]) -> None:
    """Refuse duplicate compound identifiers.

    A library with the same compound twice has two votes on the result, and
    silently de-duplicating would change the denominator without saying so.
    Collapsing poses is `best_pose_per_compound`'s job, and it is explicit.
    """
    counts = Counter(row.compound_id for row in rows)
    repeated = [identifier for identifier, count in counts.items() if count > 1]
    if repeated:
        raise ValueError(
            f"{len(repeated)} compound id(s) appear more than once "
            f"(e.g. {repeated[0]!r}). Collapse poses with best_pose_per_compound "
            f"first; silently de-duplicating here would change the denominator "
            f"of every rate without saying so."
        )


def coverage_of(rows: list[Scored]) -> Coverage:
    labelled = [row for row in rows if row.label is not Label.UNKNOWN]
    return Coverage(
        scored=sum(1 for row in rows if row.score is not None),
        failed=sum(1 for row in rows if row.score is None),
        unlabelled=sum(1 for row in rows if row.label is Label.UNKNOWN),
        actives=sum(1 for row in labelled if row.label is Label.ACTIVE),
        decoys=sum(1 for row in labelled if row.label is Label.DECOY),
    )


def _ordered_groups(rows: list[Scored], direction: Direction) -> list[list[Scored]]:
    """Tie groups, best first, failures last.

    Grouping rather than sorting is what makes everything below permutation
    invariant: compounds with equal scores are one group, and no order within
    it is ever assumed.
    """
    scored = [row for row in rows if row.score is not None]
    failed = [row for row in rows if row.score is None]

    groups: dict[float, list[Scored]] = defaultdict(list)
    for row in scored:
        groups[row.score].append(row)

    keys = sorted(groups, reverse=direction is Direction.HIGHER_IS_BETTER)
    ordered = [groups[key] for key in keys]
    if failed:
        # An engine that crashed on a compound did not rank it well. Last,
        # and still in the denominator.
        ordered.append(failed)
    return ordered


def enrichment_factor(
    rows: list[Scored], fraction: float, direction: Direction
) -> EnrichmentFactor:
    """Enrichment at the top `fraction` of the library, bounded by ties.

    The cutoff rank is `ceil(fraction * N)`, stated rather than left to
    rounding: at 1% of 155 compounds the difference between 1 and 2 is a
    factor of two in the result.
    """
    labelled = [row for row in rows if row.label is not Label.UNKNOWN]
    total = len(labelled)
    actives = sum(1 for row in labelled if row.label is Label.ACTIVE)

    if total == 0 or actives == 0 or actives == total:
        # One class is not a screening problem: enrichment over a library
        # that is all actives, or has none, is undefined rather than zero.
        return EnrichmentFactor(fraction, float("nan"), float("nan"), actives, 0, 0)

    cutoff = max(1, math.ceil(fraction * total))
    groups = _ordered_groups(labelled, direction)

    seen = 0
    certain_actives = 0
    tied_at_cutoff = 0
    actives_in_tie = 0

    for group in groups:
        if seen + len(group) <= cutoff:
            certain_actives += sum(1 for row in group if row.label is Label.ACTIVE)
            seen += len(group)
            continue
        if seen < cutoff:
            # This group straddles the cutoff: how many of its actives land
            # inside depends on an order the scores do not determine.
            room = cutoff - seen
            actives_here = sum(1 for row in group if row.label is Label.ACTIVE)
            tied_at_cutoff = len(group)
            actives_in_tie = min(room, actives_here)
        break

    baseline = actives / total
    best = (certain_actives + actives_in_tie) / cutoff / baseline
    worst = certain_actives / cutoff / baseline
    return EnrichmentFactor(fraction, best, worst, actives, cutoff, tied_at_cutoff)


def roc_auc(rows: list[Scored], direction: Direction) -> float:
    """Mann-Whitney form, with half credit for ties.

    Half credit is the average-rank policy, and it makes this permutation
    invariant by construction -- which is why ROC AUC needs no optimistic and
    pessimistic pair while enrichment does.
    """
    labelled = [row for row in rows if row.label is not Label.UNKNOWN]
    actives = [row for row in labelled if row.label is Label.ACTIVE]
    decoys = [row for row in labelled if row.label is Label.DECOY]
    if not actives or not decoys:
        return float("nan")

    def rank_value(row: Scored) -> float:
        if row.score is None:
            return math.inf  # ranked last whichever way is better
        return row.score if direction is Direction.LOWER_IS_BETTER else -row.score

    wins = 0.0
    for active in actives:
        a = rank_value(active)
        for decoy in decoys:
            d = rank_value(decoy)
            if a < d:
                wins += 1.0
            elif a == d:
                wins += 0.5
    return wins / (len(actives) * len(decoys))


def average_precision(rows: list[Scored], direction: Direction) -> float:
    """Area under precision-recall, with tied scores sharing their position.

    Within a tie group the expected precision is used rather than an arbitrary
    order, which keeps this permutation invariant too.
    """
    labelled = [row for row in rows if row.label is not Label.UNKNOWN]
    actives = sum(1 for row in labelled if row.label is Label.ACTIVE)
    if not actives or actives == len(labelled):
        return float("nan")

    seen = 0
    found = 0
    total = 0.0
    for group in _ordered_groups(labelled, direction):
        group_actives = sum(1 for row in group if row.label is Label.ACTIVE)
        for index in range(1, len(group) + 1):
            # Expected position of each active within the tie group.
            rank = seen + index
            expected_found = found + group_actives * index / len(group)
            if index <= group_actives:
                total += expected_found / rank
        seen += len(group)
        found += group_actives
    return total / actives


def precision_recall_at(
    rows: list[Scored], budget: int, direction: Direction
) -> tuple[float, float]:
    """Precision and recall at a declared budget of compounds to test."""
    labelled = [row for row in rows if row.label is not Label.UNKNOWN]
    actives = sum(1 for row in labelled if row.label is Label.ACTIVE)
    if not labelled or not actives:
        return float("nan"), float("nan")

    budget = min(budget, len(labelled))
    seen = 0
    retrieved = 0.0
    for group in _ordered_groups(labelled, direction):
        group_actives = sum(1 for row in group if row.label is Label.ACTIVE)
        if seen + len(group) <= budget:
            retrieved += group_actives
            seen += len(group)
            continue
        room = budget - seen
        # Expected number from the straddling group, not the best case.
        retrieved += group_actives * room / len(group)
        break
    return retrieved / budget, retrieved / actives


@dataclass(frozen=True)
class TargetResult:
    target: str
    coverage: Coverage
    auc: float
    average_precision: float
    enrichment: dict[float, EnrichmentFactor]


def evaluate_target(
    target: str,
    rows: list[Scored],
    direction: Direction,
    fractions: tuple[float, ...] = (0.01, 0.05),
) -> TargetResult:
    check_unique(rows)
    return TargetResult(
        target=target,
        coverage=coverage_of(rows),
        auc=roc_auc(rows, direction),
        average_precision=average_precision(rows, direction),
        enrichment={
            fraction: enrichment_factor(rows, fraction, direction) for fraction in fractions
        },
    )


def macro_average(results: list[TargetResult], metric) -> Estimate:
    """Average over targets, not over compounds.

    A library with one enormous target and ten small ones is one experiment
    repeated, not eleven. Micro-averaging lets the big target decide the
    headline.

    Targets whose metric is undefined -- one class, no actives -- are excluded
    and the count says so, rather than being scored zero.
    """
    values = [metric(result) for result in results]
    usable = [value for value in values if not math.isnan(value)]
    if not usable:
        return Estimate(float("nan"), float("nan"), float("nan"), 0)

    array = np.asarray(usable, dtype=float)
    mean = float(array.mean())
    if len(usable) == 1:
        return Estimate(mean, float("nan"), float("nan"), 1)

    # Normal interval on the target means: the unit of replication is the
    # target, which is what makes this comparable across datasets.
    error = float(array.std(ddof=1) / math.sqrt(len(usable)))
    return Estimate(mean, mean - 1.96 * error, mean + 1.96 * error, len(usable))


def hit_rate(results: list[TargetResult], fraction: float) -> Estimate:
    """Proportion of targets whose pessimistic enrichment exceeds 1.

    Pessimistic on purpose: a target that only beats random in the best
    arrangement of its ties has not been shown to beat random.
    """
    usable = [
        result for result in results if not math.isnan(result.enrichment[fraction].pessimistic)
    ]
    better = sum(1 for result in usable if result.enrichment[fraction].pessimistic > 1.0)
    return wilson_interval(better, len(usable))
