"""Is the difference between two engines real, or is it noise?

This module exists to say "indistinguishable" out loud. Everything else in
`benchmarks/` produces numbers; this is the layer that refuses to call a
number an improvement until it has earned the word.

Four things it will not let a comparison get away with
──────────────────────────────────────────────────────

**Reporting a midpoint.** When the interval of the paired difference contains
zero, no difference has been shown. The verdict for that case is
`indistinguishable`, and no amount of staring at the point estimates changes
it.

Note that this is the interval of the *difference*, not two per-engine
intervals compared by eye. Those are a different thing and overlap between
them means almost nothing here: docking difficulty varies far more between
complexes than between engines, so most of each marginal interval is variation
the pairing cancels, and two engines can overlap heavily while their paired
difference is precise and clearly nonzero. `decision.py` has the full
treatment.

**Unpaired comparison.** Docking difficulty varies far more between complexes
than between engines, so comparing engine means over different sets measures
which set was easier. Everything here is paired on the complex, and a complex
either engine did not complete is not a pair.

**Hiding the failure asymmetry.** Pairing drops complexes, and it drops them
asymmetrically: the engine that crashes more has its hardest cases removed
from its own score. That is the one bias pairing *introduces*, so the
discordant failures are counted and tested in their own right, and a
comparison whose failures are lopsided is marked `confounded` however clean
its interval looks.

**Testing many things and reporting the winner.** Twenty metrics at alpha = 0.05
produce one "significant" result from pure noise. p-values are corrected
across the whole family of comparisons before any verdict is read off them.

The arithmetic is deliberately dull: paired bootstrap for the interval,
Wilcoxon signed-rank for the p-value, Benjamini-Hochberg across metrics,
exact binomial for the failure asymmetry. Nothing here is novel, which is the
point -- a novel statistic is one more thing a reader has to take on trust.

Convention: `a` is the reference engine and `b` the candidate. The effect is
always `mean(b - a)`, so it reads as "what changed when we switched to b".

The package is `analysis` and not `statistics` because `benchmarks/` is on the
test path: a package of that name shadows the standard library's `statistics`
for everything that imports it afterwards, and the failure that produces is a
third-party library quietly getting an empty module.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

import numpy as np
from scientific.metrics import Estimate, paired_bootstrap_ci
from scipy import stats

#: Significance level, for both the paired test and the failure asymmetry.
ALPHA = 0.05

#: Below six pairs a two-sided Wilcoxon signed-rank test cannot reach
#: p <= 0.05 whatever the data: its smallest attainable p is 2 / 2**n, which
#: is 0.0625 at n = 5. Rather than report an interval from five complexes as
#: though a test had been passed, the verdict is held at indistinguishable.
MIN_PAIRS = 6


class Verdict(str, Enum):
    """The three things a comparison is allowed to conclude.

    There is no "trend towards", no "approaching significance", and no fourth
    value for a difference that is real but small: effect size is reported as
    a number with an interval, and the reader decides whether it matters.
    """

    IMPROVEMENT = "improvement"
    REGRESSION = "regression"
    INDISTINGUISHABLE = "indistinguishable"


@dataclass(frozen=True)
class FailureAsymmetry:
    """Who failed where, and whether the imbalance could be chance.

    `a_only` is the count of complexes the reference failed and the candidate
    completed; `b_only` the reverse. Those are the discordant pairs, and they
    are the ones pairing throws away. The concordant failures (`both`) cost
    the comparison power but bias it towards neither engine.

    The test is the exact binomial on the discordant pairs -- McNemar's test,
    in its exact form, because the counts here are usually small.
    """

    a_only: int
    b_only: int
    both: int
    p_value: float

    @property
    def discordant(self) -> int:
        return self.a_only + self.b_only

    @property
    def significant(self) -> bool:
        return self.p_value <= ALPHA

    def __str__(self) -> str:
        return (
            f"failures: reference only {self.a_only}, candidate only {self.b_only}, "
            f"both {self.both} (p={self.p_value:.3g})"
        )


@dataclass(frozen=True)
class Paired:
    """Complexes both engines completed, and the failures that were dropped."""

    complex_ids: tuple[str, ...]
    a: np.ndarray
    b: np.ndarray
    asymmetry: FailureAsymmetry

    def __len__(self) -> int:
        return len(self.complex_ids)


@dataclass(frozen=True)
class Comparison:
    """One metric, compared. Read `verdict`, not `effect.value`.

    `q_value` is None until `correct()` has run over the family of
    comparisons; a verdict read before then uses the uncorrected p-value and
    is therefore the optimistic one.
    """

    metric: str
    effect: Estimate
    p_value: float
    asymmetry: FailureAsymmetry
    lower_is_better: bool
    q_value: float | None = None

    @property
    def significance(self) -> float:
        """The p-value that counts: corrected if the correction has run."""
        return self.p_value if self.q_value is None else self.q_value

    @property
    def confounded(self) -> bool:
        """Whether the failure asymmetry makes the paired result untrustworthy.

        A confounded comparison still reports its effect and its verdict --
        suppressing them would be its own kind of dishonesty -- but the flag
        travels with them, because the pairing removed the hard cases from one
        engine and not the other.
        """
        return self.asymmetry.significant

    @property
    def verdict(self) -> Verdict:
        """Improvement, regression, or indistinguishable.

        Both conditions must hold before a difference is named: the confidence
        interval must exclude zero *and* the corrected p-value must be at or
        below alpha. Either alone is the more sensitive test; requiring both
        is the conservative one, and this layer exists to be conservative.
        """
        if self.effect.n < MIN_PAIRS:
            return Verdict.INDISTINGUISHABLE
        if math.isnan(self.effect.low) or self.effect.low <= 0 <= self.effect.high:
            return Verdict.INDISTINGUISHABLE
        if math.isnan(self.significance) or self.significance > ALPHA:
            return Verdict.INDISTINGUISHABLE
        better = self.effect.value < 0 if self.lower_is_better else self.effect.value > 0
        return Verdict.IMPROVEMENT if better else Verdict.REGRESSION

    def __str__(self) -> str:
        direction = "lower is better" if self.lower_is_better else "higher is better"
        flag = "  [CONFOUNDED by failure asymmetry]" if self.confounded else ""
        return (
            f"{self.metric}: {self.verdict.value}{flag}\n"
            f"  effect (candidate - reference) {self.effect}  [{direction}]\n"
            f"  p={self.p_value:.3g}"
            + (f"  q={self.q_value:.3g}" if self.q_value is not None else "  (uncorrected)")
            + f"\n  {self.asymmetry}"
        )


def _has_value(value: float | None) -> bool:
    return value is not None and not math.isnan(value)


def failure_asymmetry_of(a_only: int, b_only: int, both: int) -> FailureAsymmetry:
    """Test the discordant failures. Shared, because nesting the pairing by
    unit does not make pairing's one bias go away."""
    discordant = a_only + b_only
    p_value = (
        1.0
        if discordant == 0
        # Exact McNemar: the counts here are usually small.
        else float(stats.binomtest(a_only, discordant, 0.5).pvalue)
    )
    return FailureAsymmetry(a_only=a_only, b_only=b_only, both=both, p_value=p_value)


def pair(a: Mapping[str, float | None], b: Mapping[str, float | None]) -> Paired:
    """Line two engines up complex by complex.

    A complex missing from a mapping and a complex mapped to None mean the
    same thing: that engine produced no usable number for it. Both are
    failures, and both are counted -- the alternative is that an engine which
    crashes before writing any row silently leaves the denominator.
    """
    everything = sorted(set(a) | set(b))

    ids: list[str] = []
    left: list[float] = []
    right: list[float] = []
    a_only = b_only = both = 0

    for complex_id in everything:
        value_a, value_b = a.get(complex_id), b.get(complex_id)
        has_a, has_b = _has_value(value_a), _has_value(value_b)
        if has_a and has_b:
            ids.append(complex_id)
            left.append(float(value_a))
            right.append(float(value_b))
        elif has_b:
            a_only += 1
        elif has_a:
            b_only += 1
        else:
            both += 1

    return Paired(
        complex_ids=tuple(ids),
        a=np.asarray(left, dtype=float),
        b=np.asarray(right, dtype=float),
        asymmetry=failure_asymmetry_of(a_only, b_only, both),
    )


def _wilcoxon(differences: np.ndarray) -> float:
    """Signed-rank p-value, or 1.0 when there is nothing to test.

    Not a t-test: RMSD distributions are bounded below, long-tailed and
    nowhere near normal, and the sample sizes are small enough that the
    central limit theorem is not going to rescue it.
    """
    if differences.size < MIN_PAIRS or not np.any(differences):
        return 1.0
    return float(stats.wilcoxon(differences).pvalue)


def compare_metric(
    metric: str,
    a: Mapping[str, float | None],
    b: Mapping[str, float | None],
    *,
    lower_is_better: bool,
    confidence: float = 0.95,
    resamples: int = 2000,
) -> Comparison:
    """Compare one metric between a reference engine and a candidate.

    The returned comparison carries an uncorrected p-value. Pass the whole
    family through `correct()` before reading any verdict: a benchmark that
    looks at eight metrics and reports the one that cleared 0.05 has measured
    nothing.
    """
    paired = pair(a, b)
    differences = paired.b - paired.a

    if len(paired) == 0:
        effect = Estimate(float("nan"), float("nan"), float("nan"), 0)
    else:
        low, high = paired_bootstrap_ci(
            paired.a,
            paired.b,
            lambda x, y: float(np.mean(y - x)),
            confidence=confidence,
            resamples=resamples,
        )
        effect = Estimate(float(np.mean(differences)), low, high, len(paired))

    return Comparison(
        metric=metric,
        effect=effect,
        p_value=_wilcoxon(differences),
        asymmetry=paired.asymmetry,
        lower_is_better=lower_is_better,
    )


def correct(comparisons: list[Comparison], alpha: float = ALPHA) -> list[Comparison]:
    """Benjamini-Hochberg across the family, returning comparisons with q-values.

    False discovery rate rather than Bonferroni: a benchmark reports a dozen
    related metrics at once, Bonferroni over those is so conservative that a
    real regression goes unreported, and an unreported regression is the
    failure mode this project cares about most.

    The input order is preserved, so a caller can zip the result against its
    own labels.
    """
    if not comparisons:
        return []

    finite = [i for i, c in enumerate(comparisons) if not math.isnan(c.p_value)]
    if not finite:
        return list(comparisons)

    q_values = stats.false_discovery_control([comparisons[i].p_value for i in finite], method="bh")
    corrected = {i: float(q) for i, q in zip(finite, q_values, strict=True)}

    return [
        Comparison(
            metric=c.metric,
            effect=c.effect,
            p_value=c.p_value,
            asymmetry=c.asymmetry,
            lower_is_better=c.lower_is_better,
            q_value=corrected.get(i, float("nan")),
        )
        for i, c in enumerate(comparisons)
    ]


def within(rmsds: Mapping[str, float | None], threshold: float) -> dict[str, float | None]:
    """Turn RMSDs into success indicators, so a success *rate* can be compared.

    The paired machinery above works on any per-complex number, and a
    proportion is the mean of a 0/1 variable, so comparing success rates needs
    no second code path -- only this.
    """
    return {
        key: float(value <= threshold) if _has_value(value) else None
        for key, value in rmsds.items()
    }
