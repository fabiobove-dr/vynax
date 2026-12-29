"""Scientific metrics: pose accuracy, ranking, affinity.

The rule that decides whether these numbers mean anything
─────────────────────────────────────────────────────────

**A complex the engine failed on counts in the denominator.**

Dropping failures is the most common way a docking benchmark lies, and it
flatters an engine exactly where it is weakest: an engine that crashes on the
hard third of a set and succeeds on the rest reports 90% instead of 60%. Two
engines compared that way are not comparable at all, because each is scored on
its own private subset.

So `success_rate` takes the number of attempts, not just the list of RMSDs it
managed to compute, and refuses to guess when they disagree.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass

import numpy as np
from scipy import stats

# Success thresholds in angstroms. 2.0 is the convention, but papers differ,
# so all three are always reported rather than whichever flatters the result.
THRESHOLDS = (1.0, 2.0, 2.5)


@dataclass(frozen=True)
class Estimate:
    """A number with its uncertainty, which is the only useful kind."""

    value: float
    low: float
    high: float
    n: int

    def __str__(self) -> str:
        return f"{self.value:.3f} [{self.low:.3f}, {self.high:.3f}] (n={self.n})"

    def overlaps(self, other: Estimate) -> bool:
        """Whether two intervals touch.

        **Not a test for "no difference."** These are marginal intervals, one
        per engine, and overlap between them is weak evidence of nothing in
        particular: docking difficulty varies far more between complexes than
        between engines, so two engines can overlap heavily and still have a
        paired difference that is precise and clearly nonzero. Comparing two
        engines is `analysis/compare.py`, which works on the interval of the
        difference; deciding whether a candidate is acceptable is
        `analysis/decision.py`.

        This is here for the narrow case of describing two intervals, such as
        a success rate at 1 A against one at 2 A on the same data.
        """
        return self.low <= other.high and other.low <= self.high


@dataclass(frozen=True)
class PoseAccuracy:
    attempted: int
    measured: int
    failed: int
    success: dict[float, Estimate]

    @property
    def failure_rate(self) -> float:
        return self.failed / self.attempted if self.attempted else 0.0


def wilson_interval(successes: int, trials: int, confidence: float = 0.95) -> Estimate:
    """Wilson score interval for a proportion.

    Not the textbook normal approximation: that one produces intervals running
    past 0 or 1, and is worst precisely where docking success rates live --
    small samples and proportions near the ends.
    """
    if trials == 0:
        return Estimate(float("nan"), float("nan"), float("nan"), 0)

    z = stats.norm.ppf(1 - (1 - confidence) / 2)
    proportion = successes / trials
    denominator = 1 + z**2 / trials
    centre = (proportion + z**2 / (2 * trials)) / denominator
    spread = (
        z * math.sqrt(proportion * (1 - proportion) / trials + z**2 / (4 * trials**2)) / denominator
    )
    return Estimate(proportion, max(0.0, centre - spread), min(1.0, centre + spread), trials)


def success_rate(
    rmsds: list[float | None],
    attempted: int | None = None,
    thresholds: tuple[float, ...] = THRESHOLDS,
) -> PoseAccuracy:
    """Fraction of attempts whose pose was within each threshold.

    `rmsds` may contain None for a complex that produced no measurable pose.
    Pass `attempted` when some complexes produced no row at all -- a crash
    before any output still counts as an attempt.
    """
    measured = [value for value in rmsds if value is not None]
    total = attempted if attempted is not None else len(rmsds)

    if total < len(rmsds):
        raise ValueError(
            f"attempted={attempted} is fewer than the {len(rmsds)} results given. "
            f"A benchmark cannot have more results than attempts; one of the two "
            f"counts is wrong, and guessing which would silently change the "
            f"denominator of every rate below."
        )

    return PoseAccuracy(
        attempted=total,
        measured=len(measured),
        failed=total - len(measured),
        success={
            threshold: wilson_interval(sum(1 for value in measured if value <= threshold), total)
            for threshold in thresholds
        },
    )


def top_n_success(
    ranked_rmsds: list[list[float | None]],
    n: int,
    attempted: int | None = None,
    thresholds: tuple[float, ...] = THRESHOLDS,
) -> PoseAccuracy:
    """Success when any of the engine's top `n` poses is counted.

    Each inner list is one complex's poses **in the order the engine ranked
    them**, best first. Sorting them by RMSD here would measure whether a good
    pose was generated, not whether the engine knew which one was good -- and
    those are different claims. The ordering is the engine's; this function
    does not reorder it.
    """
    best: list[float | None] = []
    for poses in ranked_rmsds:
        considered = [value for value in poses[:n] if value is not None]
        best.append(min(considered) if considered else None)
    return success_rate(best, attempted=attempted, thresholds=thresholds)


def paired_bootstrap_ci(
    x: np.ndarray,
    y: np.ndarray,
    statistic,
    confidence: float = 0.95,
    resamples: int = 2000,
    seed: int = 20260101,
) -> tuple[float, float]:
    """Paired bootstrap over complexes, with a fixed seed.

    Resampling pairs rather than each variable separately keeps the pairing,
    which is the whole point of comparing on identical complexes. The seed is
    fixed because an interval that moves between runs is not reportable.
    """
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(x), size=(resamples, len(x)))
    with warnings.catch_warnings():
        # A resample can draw the same complex every time, making one array
        # constant and its correlation undefined. That is a property of
        # bootstrapping a small set, not a problem: those resamples produce
        # NaN and are dropped below. Letting the warning through would bury
        # the run's real output under thousands of lines.
        warnings.simplefilter("ignore", stats.ConstantInputWarning)
        warnings.simplefilter("ignore", stats.NearConstantInputWarning)
        values = np.array([statistic(x[index], y[index]) for index in indices])
    values = values[~np.isnan(values)]
    if values.size == 0:
        return float("nan"), float("nan")
    alpha = (1 - confidence) / 2
    return float(np.quantile(values, alpha)), float(np.quantile(values, 1 - alpha))


def _paired(predicted, observed) -> tuple[np.ndarray, np.ndarray]:
    """Keep only pairs where both values exist, and say how many were dropped.

    Dropping is correct here -- a correlation needs both numbers -- but the
    count must survive into the Estimate's `n`, so a reader can see the
    correlation was computed on 40 of 85 complexes.
    """
    pairs = [
        (a, b)
        for a, b in zip(predicted, observed, strict=True)
        if a is not None and b is not None and not (math.isnan(a) or math.isnan(b))
    ]
    if not pairs:
        return np.array([]), np.array([])
    x, y = zip(*pairs, strict=True)
    return np.asarray(x, dtype=float), np.asarray(y, dtype=float)


def _correlation(predicted, observed, kind: str) -> Estimate:
    x, y = _paired(predicted, observed)
    if x.size < 3:
        return Estimate(float("nan"), float("nan"), float("nan"), int(x.size))

    functions = {
        "spearman": lambda a, b: stats.spearmanr(a, b).statistic,
        "kendall": lambda a, b: stats.kendalltau(a, b).statistic,
        "pearson": lambda a, b: stats.pearsonr(a, b).statistic,
    }
    statistic = functions[kind]
    low, high = paired_bootstrap_ci(x, y, statistic)
    return Estimate(float(statistic(x, y)), low, high, int(x.size))


def spearman(predicted, observed) -> Estimate:
    """Rank correlation. For ranking power, this is the one that matters:
    docking is used to order candidates, not to predict absolute affinity."""
    return _correlation(predicted, observed, "spearman")


def kendall(predicted, observed) -> Estimate:
    return _correlation(predicted, observed, "kendall")


def pearson(predicted, observed) -> Estimate:
    return _correlation(predicted, observed, "pearson")


def rmse(predicted, observed) -> Estimate:
    x, y = _paired(predicted, observed)
    if x.size == 0:
        return Estimate(float("nan"), float("nan"), float("nan"), 0)
    statistic = lambda a, b: float(np.sqrt(np.mean((a - b) ** 2)))  # noqa: E731
    low, high = paired_bootstrap_ci(x, y, statistic)
    return Estimate(statistic(x, y), low, high, int(x.size))


def mae(predicted, observed) -> Estimate:
    x, y = _paired(predicted, observed)
    if x.size == 0:
        return Estimate(float("nan"), float("nan"), float("nan"), 0)
    statistic = lambda a, b: float(np.mean(np.abs(a - b)))  # noqa: E731
    low, high = paired_bootstrap_ci(x, y, statistic)
    return Estimate(statistic(x, y), low, high, int(x.size))
