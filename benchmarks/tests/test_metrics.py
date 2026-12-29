"""Tests for the scientific metrics (#22).

The ones that matter are about the denominator.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("scipy", reason="metrics need scipy")

from scientific.metrics import (
    kendall,
    mae,
    pearson,
    rmse,
    spearman,
    success_rate,
    top_n_success,
    wilson_interval,
)


class TestFailuresCountInTheDenominator:
    """Silently excluding failures is the most common way a docking
    benchmark lies, and it flatters an engine exactly where it is weakest."""

    def test_a_failed_complex_lowers_the_success_rate(self):
        accuracy = success_rate([0.5, 1.0, None, None])
        assert accuracy.attempted == 4
        assert accuracy.failed == 2
        assert accuracy.success[2.0].value == pytest.approx(0.5)

    def test_a_crash_before_any_output_still_counts(self):
        """Two complexes produced no row at all. They are still attempts."""
        accuracy = success_rate([0.5, 1.0], attempted=4)
        assert accuracy.attempted == 4
        assert accuracy.failed == 2
        assert accuracy.success[2.0].value == pytest.approx(0.5)

    def test_dropping_them_would_have_doubled_the_rate(self):
        """The number the engine would report if failures were dropped."""
        honest = success_rate([0.5, 1.0, None, None]).success[2.0].value
        flattering = success_rate([0.5, 1.0]).success[2.0].value
        assert honest == pytest.approx(0.5)
        assert flattering == pytest.approx(1.0)

    def test_inconsistent_counts_are_refused_rather_than_guessed(self):
        """Guessing would silently change the denominator of every rate."""
        with pytest.raises(ValueError, match="fewer than"):
            success_rate([0.5, 1.0, 1.5], attempted=2)


class TestThresholds:
    def test_all_three_thresholds_are_reported(self):
        accuracy = success_rate([0.8, 2.2, 2.4, 9.0])
        assert accuracy.success[1.0].value == pytest.approx(0.25)
        assert accuracy.success[2.0].value == pytest.approx(0.25)
        assert accuracy.success[2.5].value == pytest.approx(0.75)

    def test_the_boundary_is_inclusive(self):
        assert success_rate([2.0]).success[2.0].value == pytest.approx(1.0)


class TestTopN:
    def test_top_1_uses_the_engines_own_ranking(self):
        """The engine put a 4 Å pose first. Top-1 must not rescue it by
        looking at the better pose it ranked second: that would measure
        whether a good pose was generated, not whether the engine knew."""
        assert top_n_success([[4.0, 0.5]], 1).success[2.0].value == pytest.approx(0.0)

    def test_top_5_finds_the_good_pose_further_down(self):
        assert top_n_success([[4.0, 0.5]], 5).success[2.0].value == pytest.approx(1.0)

    def test_a_complex_with_no_poses_is_a_failure_not_an_absence(self):
        accuracy = top_n_success([[0.5], []], 1)
        assert accuracy.attempted == 2
        assert accuracy.failed == 1


class TestIntervals:
    def test_wilson_stays_inside_zero_and_one(self):
        """The normal approximation runs past the ends exactly here -- small
        samples, proportions near 0 or 1 -- which is where docking lives."""
        for successes, trials in [(0, 5), (5, 5), (1, 3)]:
            estimate = wilson_interval(successes, trials)
            assert 0.0 <= estimate.low <= estimate.high <= 1.0

    def test_a_small_sample_gives_a_wide_interval(self):
        narrow = wilson_interval(50, 100)
        wide = wilson_interval(5, 10)
        assert (wide.high - wide.low) > (narrow.high - narrow.low)

    def test_overlapping_intervals_are_detectable(self):
        """If they overlap, no difference has been measured. The caller needs
        to be able to ask that rather than compare midpoints."""
        assert wilson_interval(5, 10).overlaps(wilson_interval(6, 10))
        assert not wilson_interval(0, 100).overlaps(wilson_interval(100, 100))

    def test_no_trials_gives_nan_not_zero(self):
        """Zero successes out of zero attempts is unknown, not a 0% success
        rate, and the difference matters when a whole dataset failed."""
        assert math.isnan(wilson_interval(0, 0).value)


class TestCorrelations:
    def test_spearman_is_one_for_a_monotonic_relationship(self):
        assert spearman([1, 2, 3, 4], [10, 20, 30, 40]).value == pytest.approx(1.0)

    def test_spearman_is_minus_one_when_reversed(self):
        assert spearman([1, 2, 3, 4], [40, 30, 20, 10]).value == pytest.approx(-1.0)

    def test_kendall_agrees_in_sign(self):
        assert kendall([1, 2, 3, 4], [10, 20, 30, 40]).value > 0

    def test_missing_predictions_are_excluded_but_counted(self):
        """A correlation needs both numbers, so pairing drops the incomplete
        ones -- but n must show the reader it was computed on fewer."""
        estimate = spearman([1, 2, None, 4], [10, 20, 30, 40])
        assert estimate.n == 3

    def test_too_few_points_gives_nan_rather_than_a_number(self):
        assert math.isnan(spearman([1, 2], [1, 2]).value)

    def test_bootstrap_intervals_are_reproducible(self):
        """An interval that moves between runs is not reportable."""
        first = spearman([1, 2, 3, 4, 5, 6], [1, 2, 3, 4, 6, 5])
        second = spearman([1, 2, 3, 4, 5, 6], [1, 2, 3, 4, 6, 5])
        assert (first.low, first.high) == (second.low, second.high)


class TestAffinity:
    def test_rmse_and_mae_are_zero_for_a_perfect_prediction(self):
        assert rmse([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]).value == pytest.approx(0.0)
        assert mae([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]).value == pytest.approx(0.0)

    def test_rmse_punishes_a_large_error_more_than_mae(self):
        predicted, observed = [0.0, 0.0, 0.0, 9.0], [0.0, 0.0, 0.0, 0.0]
        assert rmse(predicted, observed).value > mae(predicted, observed).value

    def test_pearson_is_one_for_a_linear_relationship(self):
        assert pearson([1, 2, 3, 4], [2, 4, 6, 8]).value == pytest.approx(1.0)
