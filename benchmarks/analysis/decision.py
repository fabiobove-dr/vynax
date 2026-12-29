"""Was the candidate good enough? Declared before the data is seen.

`compare.py` answers "is there a difference". That is not the question a
release asks. A release asks whether the candidate is **acceptable**, and that
needs two things `compare.py` does not have: a margin of what counts as a
meaningful loss, and a rule fixed before anybody looks at the numbers.

Three mistakes this module exists to prevent
────────────────────────────────────────────

**Reading overlap between two marginal intervals as "no difference."** It is
not. Two engines can have heavily overlapping per-engine intervals and a
paired difference that is precise and clearly nonzero -- docking difficulty
varies far more between complexes than between engines, so most of each
marginal interval is variation the pairing cancels. The decision here is made
on the interval of the *paired difference*, and never on whether two marginal
intervals touch.

**Counting repeated seeds as independent complexes.** Running one complex at
eight seeds does not give eight complexes' worth of evidence about docking; it
gives one complex measured eight times. Resampling rows would shrink every
interval by a factor of roughly sqrt(8) for free. So the bootstrap resamples
**independent units** -- complexes, or targets when the claim is about
generalising to new targets -- and carries all of that unit's rows with it.
`effective_n` reports the number of units, not the number of rows, because
that is the sample size the claim actually has.

**Choosing the margin after seeing the result.** A margin picked once the
numbers are in is not a margin, it is a rationalisation. `Protocol` is the
declaration -- endpoint, direction, weighting, margin, alpha -- and `decide`
will not run without one.

The verdicts
────────────

With the difference oriented so that positive is better, interval [lo, hi] and
margin d > 0, in this order:

    hi < -d                 inferior       worse, beyond the margin
    lo > 0                  superior       better, and the interval excludes zero
    -d < lo and hi < d      equivalent     the whole interval is inside the margin
    lo > -d                 non-inferior   not worse by more than the margin
    otherwise               inconclusive   the interval crosses a boundary

`inconclusive` is the important one, and it is not `equivalent`. An interval
running from -3d to +3d is **absence of evidence**: the measurement was too
noisy to say anything, which is a different statement from "these two are the
same" and must never be reported as one.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

import numpy as np

from analysis.compare import ALPHA, MIN_PAIRS, FailureAsymmetry, failure_asymmetry_of

#: Below this many independent units, an interval is wide enough that a
#: non-inferiority claim rests on the bootstrap's own assumptions rather than
#: on the data. The decision is still reported; it is reported with a warning.
SMALL_SAMPLE_UNITS = 20

#: Resamples for the cluster bootstrap. Larger than the pairwise default in
#: `compare.py`: there are fewer independent units than rows, so the quantiles
#: at the ends of the interval are estimated from less.
RESAMPLES = 4000

#: Fixed, because a decision that moves between runs of the same analysis is
#: not a decision.
SEED = 20260101


class Weighting(str, Enum):
    """What one unit of evidence is.

    `unit` gives every complex the same say, whatever number of seeds it was
    run at. `row` weights a complex by how many rows it produced, which makes
    a complex that happened to be run more often count for more -- defensible
    only when the extra runs were not an accident of scheduling.
    """

    UNIT = "unit"
    ROW = "row"


class Verdict(str, Enum):
    SUPERIOR = "superior"
    NON_INFERIOR = "non-inferior"
    EQUIVALENT = "equivalent"
    INFERIOR = "inferior"
    INCONCLUSIVE = "inconclusive"


@dataclass(frozen=True)
class Protocol:
    """The decision rule, written down before the data is looked at.

    Every field is a choice that changes the answer, which is why they are all
    here and all required rather than defaulted into invisibility.
    """

    endpoint: str
    lower_is_better: bool
    #: What counts as a meaningful loss, in the endpoint's own units. There is
    #: no default: a margin is a scientific judgement about the endpoint, and
    #: one supplied by this module would be a number nobody chose.
    margin: float
    weighting: Weighting = Weighting.UNIT
    alpha: float = ALPHA
    #: What the units are, for the record: "complex", "target", whatever the
    #: caller grouped by. Not used in the arithmetic; used in the report, so a
    #: reader knows what the claim generalises over.
    unit: str = "complex"

    def __post_init__(self) -> None:
        if not self.margin > 0:
            raise ValueError(
                f"margin must be positive, not {self.margin!r}. A non-inferiority "
                f"decision without a margin is not a decision: every result is "
                f"either superior or inconclusive, and the question of how much "
                f"worse is too much worse has been skipped rather than answered."
            )
        if not 0 < self.alpha < 1:
            raise ValueError(f"alpha must be between 0 and 1, not {self.alpha!r}")

    def __str__(self) -> str:
        direction = "lower is better" if self.lower_is_better else "higher is better"
        return (
            f"{self.endpoint}: {direction}, margin {self.margin:g}, "
            f"{self.weighting.value}-weighted, unit = {self.unit}, alpha {self.alpha:g}"
        )


@dataclass(frozen=True)
class Decision:
    """A verdict, the interval it came from, and how much evidence there was."""

    protocol: Protocol
    #: Oriented so that positive is better, whatever `lower_is_better` says.
    #: Doing that here rather than in the reader's head is the difference
    #: between a table that can be skimmed and one that can be misread.
    gain: float
    low: float
    high: float
    effective_n: int
    rows: int
    asymmetry: FailureAsymmetry

    @property
    def verdict(self) -> Verdict:
        margin = self.protocol.margin
        if math.isnan(self.low) or self.effective_n < MIN_PAIRS:
            return Verdict.INCONCLUSIVE
        if self.high < -margin:
            return Verdict.INFERIOR
        if self.low > 0:
            return Verdict.SUPERIOR
        if self.low > -margin and self.high < margin:
            return Verdict.EQUIVALENT
        if self.low > -margin:
            return Verdict.NON_INFERIOR
        return Verdict.INCONCLUSIVE

    @property
    def underpowered(self) -> bool:
        return self.effective_n < SMALL_SAMPLE_UNITS

    @property
    def confounded(self) -> bool:
        return self.asymmetry.significant

    def __str__(self) -> str:
        lines = [
            f"{self.protocol.endpoint}: {self.verdict.value.upper()}",
            f"  protocol  {self.protocol}",
            f"  gain      {self.gain:+.4g} [{self.low:+.4g}, {self.high:+.4g}] "
            f"(positive is better)",
            f"  evidence  {self.effective_n} independent unit(s) "
            f"[{self.protocol.unit}] from {self.rows} row(s)",
        ]
        if self.underpowered:
            lines.append(
                f"  WARNING   fewer than {SMALL_SAMPLE_UNITS} independent units: this "
                f"interval rests on the bootstrap's assumptions as much as on the data"
            )
        if self.confounded:
            lines.append(f"  WARNING   {self.asymmetry}")
        if self.verdict is Verdict.INCONCLUSIVE:
            lines.append("  Inconclusive is absence of evidence, not evidence of equivalence.")
        return "\n".join(lines)


# ── pairing, with the unit kept intact ────────────────────────────────────────


@dataclass(frozen=True)
class ClusteredPairs:
    """Per-unit paired values. One entry per independent unit."""

    unit_ids: tuple[str, ...]
    #: For each unit, the rows it contributed: (reference, candidate) pairs.
    pairs: tuple[tuple[tuple[float, float], ...], ...]
    asymmetry: FailureAsymmetry

    @property
    def rows(self) -> int:
        return sum(len(unit) for unit in self.pairs)

    def __len__(self) -> int:
        return len(self.unit_ids)


def _rows(values: Mapping[str, float | None] | Mapping[str, Sequence[float | None]]):
    """Accept one value per key or a list of them, and always yield a list."""
    for key, value in values.items():
        if isinstance(value, (list, tuple)):
            yield key, list(value)
        else:
            yield key, [value]


def pair_within_units(
    a: Mapping[str, Sequence[float | None]],
    b: Mapping[str, Sequence[float | None]],
    cluster_of: Mapping[str, str] | None = None,
) -> ClusteredPairs:
    """Line two engines up, keeping repeated runs inside their own unit.

    Each key maps to the values that key produced -- one per seed, typically.
    Rows are paired positionally within a key, so the callers' seed order has
    to match; that is the runner's fixed job order, and a caller that sorts one
    side and not the other would be comparing seed 1 with seed 7.

    `cluster_of` moves the independent unit up a level: pass a mapping from
    complex to target when the claim is about generalising to **new targets**,
    and the bootstrap will resample targets with all their complexes attached.
    Leaving it out makes the complex the unit, which is the claim "on complexes
    like these".

    A unit's rows are paired only where both engines produced a value. The
    unmatched ones are counted as the failure asymmetry, exactly as in
    `compare.pair`, because pairing's one bias does not go away by being
    nested.
    """
    left, right = dict(_rows(a)), dict(_rows(b))
    grouping = cluster_of or {}

    by_unit: dict[str, list[tuple[float, float]]] = {}
    a_only = b_only = both = 0

    for key in sorted(set(left) | set(right)):
        unit = grouping.get(key, key)
        mine, theirs = left.get(key, []), right.get(key, [])
        for index in range(max(len(mine), len(theirs))):
            first = mine[index] if index < len(mine) else None
            second = theirs[index] if index < len(theirs) else None
            has_a = first is not None and not math.isnan(float(first))
            has_b = second is not None and not math.isnan(float(second))
            if has_a and has_b:
                by_unit.setdefault(unit, []).append((float(first), float(second)))
            elif has_b:
                a_only += 1
            elif has_a:
                b_only += 1
            else:
                both += 1
        by_unit.setdefault(unit, by_unit.get(unit, []))

    populated = {unit: rows for unit, rows in by_unit.items() if rows}
    unit_ids = tuple(sorted(populated))
    return ClusteredPairs(
        unit_ids=unit_ids,
        pairs=tuple(tuple(populated[unit]) for unit in unit_ids),
        asymmetry=failure_asymmetry_of(a_only, b_only, both),
    )


def _gain(unit_rows, lower_is_better: bool) -> float:
    """One unit's difference, oriented so positive is better.

    The unit's value is the mean of its rows' differences. Pairing at the row
    level inside the unit would be tighter when the seeds match across engines,
    and silently wrong when they do not -- so the mean is used, which is right
    either way.
    """
    difference = float(np.mean([candidate - reference for reference, candidate in unit_rows]))
    return -difference if lower_is_better else difference


def _statistic(selected, weighting: Weighting, lower_is_better: bool) -> float:
    gains = [_gain(rows, lower_is_better) for rows in selected]
    if weighting is Weighting.UNIT:
        return float(np.mean(gains))
    weights = np.array([len(rows) for rows in selected], dtype=float)
    return float(np.average(gains, weights=weights))


def decide(protocol: Protocol, paired: ClusteredPairs) -> Decision:
    """Apply a pre-declared rule to clustered paired data.

    The bootstrap resamples **units**, with every row that unit produced
    attached. That is what makes repeated seeds stop inflating the precision:
    drawing a complex draws all eight of its runs together, so the resample
    varies over the thing the claim is about.
    """
    if len(paired) == 0:
        nan = float("nan")
        return Decision(protocol, nan, nan, nan, 0, 0, paired.asymmetry)

    observed = _statistic(paired.pairs, protocol.weighting, protocol.lower_is_better)

    rng = np.random.default_rng(SEED)
    indices = rng.integers(0, len(paired), size=(RESAMPLES, len(paired)))
    draws = np.array(
        [
            _statistic(
                [paired.pairs[index] for index in row],
                protocol.weighting,
                protocol.lower_is_better,
            )
            for row in indices
        ]
    )
    draws = draws[~np.isnan(draws)]

    if draws.size == 0:
        low = high = float("nan")
    else:
        tail = protocol.alpha / 2
        low, high = float(np.quantile(draws, tail)), float(np.quantile(draws, 1 - tail))

    return Decision(
        protocol=protocol,
        gain=observed,
        low=low,
        high=high,
        effective_n=len(paired),
        rows=paired.rows,
        asymmetry=paired.asymmetry,
    )
