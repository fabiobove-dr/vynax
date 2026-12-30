"""Tests for matched-cost and matched-quality comparison (#62).

The synthetic cases are the ones the issue names: crossed speed/quality
curves, a fast engine that fails on the hard cases, and a target outside the
observed range.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis.frontier import (
    Cost,
    MatchedComparison,
    OperatingPoint,
    Phase,
    Unreachable,
    at_matched_cost,
    at_matched_quality,
    frontier,
    quality_at_cost,
    time_to_quality,
)
from scientific.metrics import Estimate


def point(
    engine: str,
    setting: str,
    cost: float,
    quality: float,
    cost_width: float = 0.05,
    quality_width: float = 0.01,
    attempted: int = 20,
    failed: int = 0,
) -> OperatingPoint:
    return OperatingPoint(
        engine=engine,
        setting=setting,
        phase=Phase.END_TO_END,
        cost=Estimate(cost, cost - cost_width, cost + cost_width, attempted),
        quality=Estimate(quality, quality - quality_width, quality + quality_width, attempted),
        attempted=attempted,
        failed=failed,
    )


#: A fast engine that plateaus low, and a slower one that goes higher. Their
#: curves cross: neither is "better" without naming cost or quality.
FAST = [
    point("fast", "e1", 1.0, 0.40),
    point("fast", "e2", 2.0, 0.55),
    point("fast", "e4", 4.0, 0.60),
]
GOOD = [point("good", "e8", 6.0, 0.72), point("good", "e16", 12.0, 0.81)]


class TestTheFastestLowQualityRunCannotWin:
    """The failure this module is built around."""

    def test_a_fast_engine_that_never_reaches_the_target_does_not_win(self):
        result = at_matched_quality(FAST, GOOD, 0.70)
        assert result.winner == "good"
        assert "did not reach it at all" in result.reason

    def test_it_loses_even_though_it_is_faster_everywhere_it_ran(self):
        """Every one of `fast`'s points costs less than every one of
        `good`'s. Speed alone still does not win a matched-quality
        comparison."""
        assert max(p.cost.value for p in FAST) < min(p.cost.value for p in GOOD)
        assert at_matched_quality(FAST, GOOD, 0.70).winner == "good"

    def test_time_to_quality_refuses_rather_than_returning_its_cheapest(self):
        answer = time_to_quality(FAST, 0.70)
        assert isinstance(answer, Unreachable)
        assert "0.6" in str(answer)


class TestCrossedCurves:
    """Neither engine is better; which one wins depends on where you ask."""

    def test_the_fast_engine_wins_on_a_budget_the_other_cannot_meet(self):
        result = at_matched_cost(FAST, GOOD, 4.0)
        assert result.winner == "fast"
        assert "did not reach it at all" in result.reason

    def test_the_good_engine_wins_at_a_quality_the_other_cannot_reach(self):
        assert at_matched_quality(FAST, GOOD, 0.70).winner == "good"

    def test_at_a_generous_budget_the_better_engine_wins(self):
        assert at_matched_cost(FAST, GOOD, 12.0).winner == "good"


class TestNoExtrapolation:
    """A frontier drawn past its data is the most persuasive wrong picture
    in this field."""

    def test_a_quality_beyond_the_measured_range_is_unreachable(self):
        answer = time_to_quality(GOOD, 0.99)
        assert isinstance(answer, Unreachable)
        assert answer.measured_high == 0.81

    def test_a_budget_below_the_cheapest_setting_is_unreachable(self):
        answer = quality_at_cost(GOOD, 1.0)
        assert isinstance(answer, Unreachable)
        assert "cheapest measured setting" in answer.reason

    def test_unreachable_is_not_none(self):
        """A caller that forgets to check None gets a crash; one that forgets
        to check this gets an object that says the question was unanswered."""
        answer = time_to_quality(FAST, 0.99)
        assert answer is not None
        assert "cannot reach" in str(answer)

    def test_neither_reaching_it_has_no_winner(self):
        result = at_matched_quality(FAST, GOOD, 0.99)
        assert result.winner is None
        assert result.decided is False
        assert "nothing to compare" in result.reason

    def test_an_affordable_point_is_one_that_was_measured(self):
        """Not an interpolated quality at exactly the budget: that would
        credit the engine with a result nobody observed."""
        answer = quality_at_cost(FAST, 3.0)
        assert isinstance(answer, OperatingPoint)
        assert answer.cost.value == 2.0


class TestOverlappingIntervalsDecideNothing:
    def test_two_engines_within_noise_have_no_winner(self):
        a = [point("a", "x", 5.0, 0.700, quality_width=0.05)]
        b = [point("b", "y", 5.0, 0.710, quality_width=0.05)]
        result = at_matched_cost(a, b, 6.0)
        assert result.winner is None
        assert "overlap" in result.reason

    def test_a_clear_separation_does_decide(self):
        a = [point("a", "x", 5.0, 0.50, quality_width=0.01)]
        b = [point("b", "y", 5.0, 0.80, quality_width=0.01)]
        assert at_matched_cost(a, b, 6.0).winner == "b"


class TestFailuresTravelWithThePoint:
    def test_a_fast_engine_that_times_out_on_hard_cases_reports_it(self):
        """A point computed over the easy half of a set is not comparable
        with one computed over all of it."""
        timing_out = point("fast", "e1", 1.0, 0.85, attempted=20, failed=12)
        assert timing_out.failure_rate == pytest.approx(0.6)

    def test_an_engine_with_no_attempts_has_no_failure_rate(self):
        import math

        assert math.isnan(point("x", "s", 1.0, 0.5, attempted=0).failure_rate)


class TestFrontier:
    def test_dominated_points_are_dropped(self):
        """A setting that costs more and achieves less is one nobody should
        choose, and showing it invites comparing engines at points neither
        would be run at."""
        points = [
            point("e", "a", 1.0, 0.40),
            point("e", "b", 2.0, 0.35),  # costs more, achieves less
            point("e", "c", 3.0, 0.60),
        ]
        assert [p.setting for p in frontier(points)] == ["a", "c"]

    def test_the_frontier_is_ordered_by_cost(self):
        costs = [p.cost.value for p in frontier(FAST + GOOD)]
        assert costs == sorted(costs)

    def test_an_empty_set_has_an_empty_frontier(self):
        assert frontier([]) == []


class TestCostAndPhaseAreRecorded:
    def test_wall_and_cpu_are_different_questions(self):
        """An engine using eight threads badly has low wall time and high CPU
        time. A comparison records which it matched on."""
        assert Cost.WALL_SECONDS.value != Cost.CPU_SECONDS.value

    def test_phases_are_not_summed(self):
        assert {p.value for p in Phase} == {"cold_setup", "warm_reuse", "end_to_end"}

    def test_a_comparison_records_what_it_matched_on(self):
        result = at_matched_cost(FAST, GOOD, 4.0)
        assert isinstance(result, MatchedComparison)
        assert result.matched_on == "cost"
        assert result.target == 4.0


class TestInterleavedOrdering:
    """The fixed order runs every repetition of a condition together, so
    drift over a long run is charged to whichever complexes and settings ran
    late rather than spread across all of them."""

    def _experiment(self, order_seed):
        import dataclasses

        from runner.config import Experiment

        repo = Path(__file__).resolve().parents[2]
        base = Experiment.load(repo / "benchmarks/configurations/smoke.yaml", repo)
        return dataclasses.replace(base, seeds=[1, 2, 3], cpus=[1, 2, 4], order_seed=order_seed)

    def test_the_default_order_groups_each_conditions_repetitions(self):
        """complex, then seed, then thread count: the nested-loop order."""
        jobs = self._experiment(None).jobs()
        assert [(j.seed, j.cpu) for j in jobs] == [
            (seed, cpu) for seed in (1, 2, 3) for cpu in (1, 2, 4)
        ]

    def test_interleaving_breaks_that_grouping(self):
        jobs = self._experiment(11).jobs()
        assert [(j.seed, j.cpu) for j in jobs] != [
            (seed, cpu) for seed in (1, 2, 3) for cpu in (1, 2, 4)
        ]

    def test_it_is_reproducible(self):
        """A run that reorders between invocations cannot be compared with
        itself."""
        first = [j.key for j in self._experiment(11).jobs()]
        second = [j.key for j in self._experiment(11).jobs()]
        assert first == second

    def test_a_different_seed_gives_a_different_order(self):
        assert [j.key for j in self._experiment(11).jobs()] != [
            j.key for j in self._experiment(12).jobs()
        ]

    def test_no_job_is_lost_or_duplicated(self):
        plain = sorted(j.key for j in self._experiment(None).jobs())
        shuffled = sorted(j.key for j in self._experiment(11).jobs())
        assert plain == shuffled

    def test_the_order_seed_is_recorded_in_the_manifest(self):
        """An order nobody can reconstruct is an order nobody can check."""
        assert self._experiment(11).to_dict()["order_seed"] == 11
