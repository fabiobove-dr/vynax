"""Comparing engines at matched cost and at matched quality.

"Which engine is faster" is not a question until you say at what quality, and
"which is more accurate" is not a question until you say at what cost. An
engine can always be made faster by searching less. The honest comparison is
therefore two comparisons, and this module exists to make both of them hard to
get wrong in the direction that flatters whoever is running it.

The failure this module is built around
───────────────────────────────────────

**The fastest low-quality run must not win a matched-quality comparison.**

The naive implementation asks "which engine was quickest" and reports the
answer. An engine configured to search barely at all wins that every time,
having never reached the quality it was supposed to be compared at. So
`time_to_quality` returns `Unreachable` for an engine whose measured points
never attain the target, and a comparison against an unreachable target has no
winner -- it reports which engine could not get there.

**No extrapolation beyond measured support.** A budget grid produces points,
not a curve. Asking what an engine would do at a cost between two measured
points is interpolation and is allowed; asking what it would do beyond the
largest budget anybody ran is invention, and the answer is `Unreachable` with
the measured range attached. A frontier drawn past its data is the most
persuasive wrong picture in this field.

**A requested parameter is not a shared budget.** Vina's `--exhaustiveness`
and AutoDock4's `ga_num_evals` are settings of different searches; equating
them is not a protocol, it is an assumption. Cost here is always *measured* --
CPU seconds or wall seconds that actually elapsed -- never a requested
parameter.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from scientific.metrics import Estimate


class Cost(str, Enum):
    """Which cost a comparison is matched on.

    Wall and CPU time answer different questions and can disagree sharply: an
    engine using eight threads badly has low wall time and high CPU time. Both
    are reported; the one a comparison is matched on is recorded with it.
    """

    WALL_SECONDS = "wall_seconds"
    CPU_SECONDS = "cpu_seconds"


class Phase(str, Enum):
    """Costs that must not be summed into one number.

    Cold setup is paid once per receptor; warm reuse is what a screening
    campaign actually pays; end-to-end is what a user waits for. An engine
    that wins on one can lose on another, and quoting whichever is kindest is
    the easiest misrepresentation available here.
    """

    COLD_SETUP = "cold_setup"
    WARM_REUSE = "warm_reuse"
    END_TO_END = "end_to_end"


@dataclass(frozen=True)
class OperatingPoint:
    """One engine at one budget setting: what it cost, and what it achieved.

    `setting` is whatever knob was turned -- exhaustiveness, ga_num_evals, a
    thread count. It is recorded for traceability and is never compared across
    engines: that is the assumption this module refuses to make.
    """

    engine: str
    setting: str
    phase: Phase
    cost: Estimate
    quality: Estimate
    attempted: int
    failed: int

    @property
    def failure_rate(self) -> float:
        return self.failed / self.attempted if self.attempted else float("nan")


@dataclass(frozen=True)
class Unreachable:
    """A target no measured point attains, with the range that was measured.

    Deliberately not `None`. A caller that forgets to check `None` gets a
    crash; a caller that forgets to check this gets an object that says, in
    every string it produces, that the question was not answered.
    """

    engine: str
    target: float
    measured_low: float
    measured_high: float
    reason: str

    def __str__(self) -> str:
        return (
            f"{self.engine} cannot reach {self.target:g}: {self.reason} "
            f"(measured {self.measured_low:g} to {self.measured_high:g})"
        )


@dataclass(frozen=True)
class MatchedComparison:
    """The result of matching two engines on cost or on quality."""

    matched_on: str
    target: float
    a: OperatingPoint | Unreachable
    b: OperatingPoint | Unreachable
    winner: str | None
    reason: str

    @property
    def decided(self) -> bool:
        return self.winner is not None


def _sorted_by_cost(points: list[OperatingPoint]) -> list[OperatingPoint]:
    return sorted(points, key=lambda point: point.cost.value)


def frontier(
    points: list[OperatingPoint], higher_quality_is_better: bool = True
) -> list[OperatingPoint]:
    """The points not beaten on both axes at once.

    A point is on the frontier if nothing costs less *and* achieves at least
    as much. Everything else is a setting nobody should choose, and showing it
    on a chart invites a reader to compare two engines at points neither would
    be run at.
    """
    best: list[OperatingPoint] = []
    reached = None
    for point in _sorted_by_cost(points):
        value = point.quality.value
        if reached is None or (value > reached if higher_quality_is_better else value < reached):
            best.append(point)
            reached = value
    return best


def quality_at_cost(points: list[OperatingPoint], budget: float) -> OperatingPoint | Unreachable:
    """The best quality this engine reached without exceeding `budget`.

    No interpolation upward: the answer is a point that was actually measured,
    at a cost at or below the budget. Reporting an interpolated quality would
    credit the engine with a result nobody observed.
    """
    if not points:
        return Unreachable("unknown", budget, float("nan"), float("nan"), "no measured points")

    ordered = _sorted_by_cost(points)
    affordable = [point for point in ordered if point.cost.value <= budget]
    if not affordable:
        return Unreachable(
            ordered[0].engine,
            budget,
            ordered[0].cost.value,
            ordered[-1].cost.value,
            f"its cheapest measured setting costs {ordered[0].cost.value:g}",
        )
    return max(affordable, key=lambda point: point.quality.value)


def time_to_quality(points: list[OperatingPoint], target: float) -> OperatingPoint | Unreachable:
    """The cheapest measured point that reached `target` quality.

    **This is where the fastest low-quality run is excluded.** An engine whose
    measured points never attain the target does not win by being quick; it
    returns `Unreachable`, carrying the best quality it actually managed.
    """
    if not points:
        return Unreachable("unknown", target, float("nan"), float("nan"), "no measured points")

    attaining = [point for point in points if point.quality.value >= target]
    if not attaining:
        best = max(points, key=lambda point: point.quality.value)
        qualities = [point.quality.value for point in points]
        return Unreachable(
            best.engine,
            target,
            min(qualities),
            max(qualities),
            f"its best measured quality is {best.quality.value:g}, "
            f"at a cost of {best.cost.value:g}",
        )
    return min(attaining, key=lambda point: point.cost.value)


def at_matched_cost(
    a: list[OperatingPoint], b: list[OperatingPoint], budget: float
) -> MatchedComparison:
    """Which engine achieved more, spending no more than `budget`."""
    left, right = quality_at_cost(a, budget), quality_at_cost(b, budget)
    return _decide(
        "cost",
        budget,
        left,
        right,
        better=lambda point: point.quality.value,
        describe="achieved higher quality within the budget",
    )


def at_matched_quality(
    a: list[OperatingPoint], b: list[OperatingPoint], target: float
) -> MatchedComparison:
    """Which engine reached `target` quality for less.

    An engine that never reached the target cannot win here however fast it
    was. That is the point of the function.
    """
    left, right = time_to_quality(a, target), time_to_quality(b, target)
    return _decide(
        "quality",
        target,
        left,
        right,
        better=lambda point: -point.cost.value,
        describe="reached the target for less",
    )


def _decide(matched_on, target, left, right, better, describe) -> MatchedComparison:
    left_ok = isinstance(left, OperatingPoint)
    right_ok = isinstance(right, OperatingPoint)

    if not left_ok and not right_ok:
        return MatchedComparison(
            matched_on,
            target,
            left,
            right,
            None,
            "neither engine reached this point; there is nothing to compare",
        )
    if not left_ok:
        return MatchedComparison(
            matched_on,
            target,
            left,
            right,
            right.engine,
            f"{left.engine} did not reach it at all: {left.reason}",
        )
    if not right_ok:
        return MatchedComparison(
            matched_on,
            target,
            left,
            right,
            left.engine,
            f"{right.engine} did not reach it at all: {right.reason}",
        )

    # Both reached it. Overlapping intervals mean no difference was measured,
    # and saying which midpoint is higher would be reporting noise.
    if (
        left.cost.overlaps(right.cost)
        if matched_on == "quality"
        else left.quality.overlaps(right.quality)
    ):
        return MatchedComparison(
            matched_on,
            target,
            left,
            right,
            None,
            "their confidence intervals overlap; no difference has been measured",
        )

    winner = left if better(left) > better(right) else right
    return MatchedComparison(
        matched_on,
        target,
        left,
        right,
        winner.engine,
        f"{winner.engine} {describe}",
    )
