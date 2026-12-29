"""Tests for the statistics layer (#25).

Every test here is synthetic data with a known answer, because that is the
only way to check a layer whose job is to be right about uncertainty. The
cases that matter are the ones where the layer must say *no*: a null effect
it must call indistinguishable, a tiny sample it must not pronounce on, and
an effect that is real but confounded by who failed where.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("scipy", reason="the statistics layer needs scipy")

import numpy as np
from analysis.compare import (
    ALPHA,
    MIN_PAIRS,
    Verdict,
    compare_metric,
    correct,
    pair,
    within,
)


def spread(values, prefix: str = "c") -> dict[str, float | None]:
    return {f"{prefix}{index:03d}": value for index, value in enumerate(values)}


class TestTheNullCase:
    """The one it has to get right. Everything else is a bonus."""

    def test_identical_engines_are_indistinguishable(self):
        rng = np.random.default_rng(1)
        values = rng.gamma(2.0, 1.0, size=120)
        reference = spread(values)
        candidate = spread(values)

        result = compare_metric("rmsd", reference, candidate, lower_is_better=True)
        assert result.verdict is Verdict.INDISTINGUISHABLE
        assert result.effect.value == pytest.approx(0.0)

    def test_pure_noise_is_indistinguishable(self):
        """Two engines drawn from the same distribution, different draws."""
        rng = np.random.default_rng(2)
        reference = spread(rng.gamma(2.0, 1.0, size=200))
        candidate = spread(rng.gamma(2.0, 1.0, size=200))

        result = compare_metric("rmsd", reference, candidate, lower_is_better=True)
        assert result.verdict is Verdict.INDISTINGUISHABLE

    def test_the_interval_contains_zero_under_the_null(self):
        rng = np.random.default_rng(3)
        reference = spread(rng.normal(2.0, 0.5, size=200))
        candidate = spread(rng.normal(2.0, 0.5, size=200))

        result = compare_metric("rmsd", reference, candidate, lower_is_better=True)
        assert result.effect.low <= 0 <= result.effect.high


class TestARealEffectIsFound:
    """Conservative is not the same as useless."""

    def test_a_large_consistent_improvement_is_reported(self):
        rng = np.random.default_rng(4)
        base = rng.gamma(2.0, 1.0, size=100)
        reference = spread(base)
        candidate = spread(base * 0.5)  # every pose, half the error

        result = compare_metric("rmsd", reference, candidate, lower_is_better=True)
        assert result.verdict is Verdict.IMPROVEMENT
        assert result.effect.high < 0

    def test_the_same_effect_the_other_way_round_is_a_regression(self):
        rng = np.random.default_rng(4)
        base = rng.gamma(2.0, 1.0, size=100)
        result = compare_metric("rmsd", spread(base * 0.5), spread(base), lower_is_better=True)
        assert result.verdict is Verdict.REGRESSION

    def test_direction_follows_lower_is_better(self):
        """The same numbers, read as a success rate instead of an RMSD."""
        rng = np.random.default_rng(5)
        base = rng.uniform(0.0, 1.0, size=100)
        reference, candidate = spread(base), spread(base + 0.2)

        assert (
            compare_metric("rate", reference, candidate, lower_is_better=False).verdict
            is Verdict.IMPROVEMENT
        )
        assert (
            compare_metric("rmsd", reference, candidate, lower_is_better=True).verdict
            is Verdict.REGRESSION
        )


class TestSmallSamples:
    """Five complexes cannot settle anything, and must not pretend to."""

    def test_below_the_minimum_no_verdict_is_given(self):
        reference = spread([5.0, 5.0, 5.0, 5.0, 5.0])
        candidate = spread([0.1, 0.1, 0.1, 0.1, 0.1])
        result = compare_metric("rmsd", reference, candidate, lower_is_better=True)

        assert result.effect.n < MIN_PAIRS
        assert result.verdict is Verdict.INDISTINGUISHABLE

    def test_the_same_effect_one_complex_larger_is_reported(self):
        """The boundary is a property of the test, not of the data."""
        reference = spread([5.0] * MIN_PAIRS)
        candidate = spread([0.1] * MIN_PAIRS)
        assert (
            compare_metric("rmsd", reference, candidate, lower_is_better=True).verdict
            is Verdict.IMPROVEMENT
        )

    def test_no_overlapping_complexes_at_all(self):
        result = compare_metric("rmsd", {"a": 1.0}, {"b": 1.0}, lower_is_better=True)
        assert result.effect.n == 0
        assert result.verdict is Verdict.INDISTINGUISHABLE


class TestPairing:
    """Pairing is where a comparison is quietly made meaningless."""

    def test_only_complexes_both_engines_completed_are_paired(self):
        paired = pair(
            {"a": 1.0, "b": 2.0, "c": None, "d": 4.0},
            {"a": 1.5, "b": None, "c": 3.0, "d": 4.5},
        )
        assert paired.complex_ids == ("a", "d")
        assert list(paired.a) == [1.0, 4.0]

    def test_a_missing_key_and_an_explicit_none_mean_the_same(self):
        """A crash before any row is written is still a failure."""
        with_none = pair({"a": 1.0, "b": None}, {"a": 1.0, "b": 2.0})
        without_key = pair({"a": 1.0}, {"a": 1.0, "b": 2.0})
        assert with_none.asymmetry == without_key.asymmetry

    def test_a_nan_is_a_failure_not_a_value(self):
        paired = pair({"a": float("nan")}, {"a": 1.0})
        assert len(paired) == 0
        assert paired.asymmetry.a_only == 1


class TestFailureAsymmetry:
    """Pairing removes the hard cases from whichever engine failed on them."""

    def test_balanced_failures_are_not_flagged(self):
        reference = {f"c{i}": (None if i < 5 else 1.0) for i in range(60)}
        candidate = {f"c{i}": (None if 5 <= i < 10 else 1.0) for i in range(60)}
        result = compare_metric("rmsd", reference, candidate, lower_is_better=True)
        assert result.asymmetry.a_only == 5
        assert result.asymmetry.b_only == 5
        assert not result.confounded

    def test_lopsided_failures_confound_the_comparison(self):
        """The reference crashed on twenty complexes the candidate solved.

        The paired numbers may look clean; they were computed on the subset
        the reference survived, which is the subset it finds easy.
        """
        reference = {f"c{i}": (None if i < 20 else 1.0) for i in range(60)}
        candidate = dict.fromkeys(reference, 1.0)
        result = compare_metric("rmsd", reference, candidate, lower_is_better=True)

        assert result.asymmetry.a_only == 20
        assert result.asymmetry.b_only == 0
        assert result.confounded

    def test_concordant_failures_do_not_confound(self):
        """Both engines failed on the same complexes: fewer data, no bias."""
        shared = {f"c{i}": (None if i < 20 else 1.0) for i in range(60)}
        result = compare_metric("rmsd", shared, dict(shared), lower_is_better=True)
        assert result.asymmetry.both == 20
        assert result.asymmetry.discordant == 0
        assert not result.confounded

    def test_the_effect_is_still_reported_when_confounded(self):
        """Suppressing it would be its own dishonesty. The flag travels with it."""
        reference = {f"c{i}": (None if i < 20 else 3.0) for i in range(60)}
        candidate = dict.fromkeys(reference, 1.0)
        result = compare_metric("rmsd", reference, candidate, lower_is_better=True)
        assert result.confounded
        assert result.effect.value == pytest.approx(-2.0)
        assert "CONFOUNDED" in str(result)


class TestMultipleComparison:
    """Twenty metrics at alpha 0.05 yield one 'finding' from noise alone."""

    def test_correction_raises_p_values(self):
        rng = np.random.default_rng(6)
        comparisons = [
            compare_metric(
                f"m{i}",
                spread(rng.normal(2.0, 0.5, size=80)),
                spread(rng.normal(2.0, 0.5, size=80)),
                lower_is_better=True,
            )
            for i in range(20)
        ]
        corrected = correct(comparisons)
        assert all(c.q_value >= c.p_value - 1e-12 for c in corrected)

    def test_a_family_of_null_metrics_yields_no_findings(self):
        rng = np.random.default_rng(7)
        comparisons = [
            compare_metric(
                f"m{i}",
                spread(rng.normal(2.0, 0.5, size=80)),
                spread(rng.normal(2.0, 0.5, size=80)),
                lower_is_better=True,
            )
            for i in range(20)
        ]
        assert all(c.verdict is Verdict.INDISTINGUISHABLE for c in correct(comparisons))

    def test_a_real_effect_survives_correction(self):
        rng = np.random.default_rng(8)
        base = rng.gamma(2.0, 1.0, size=100)
        real = compare_metric("real", spread(base), spread(base * 0.5), lower_is_better=True)
        noise = [
            compare_metric(
                f"m{i}",
                spread(rng.normal(2.0, 0.5, size=80)),
                spread(rng.normal(2.0, 0.5, size=80)),
                lower_is_better=True,
            )
            for i in range(19)
        ]
        corrected = correct([real, *noise])
        assert corrected[0].metric == "real"
        assert corrected[0].verdict is Verdict.IMPROVEMENT
        assert corrected[0].q_value <= ALPHA

    def test_order_is_preserved(self):
        names = ["b", "a", "c"]
        comparisons = [
            compare_metric(name, spread([1.0] * 10), spread([1.0] * 10), lower_is_better=True)
            for name in names
        ]
        assert [c.metric for c in correct(comparisons)] == names

    def test_an_empty_family_corrects_to_nothing(self):
        assert correct([]) == []


class TestSuccessRatesUseTheSameMachinery:
    def test_within_turns_rmsds_into_indicators(self):
        assert within({"a": 1.0, "b": 3.0, "c": None}, 2.0) == {"a": 1.0, "b": 0.0, "c": None}

    def test_a_success_rate_difference_can_be_compared(self):
        rng = np.random.default_rng(9)
        reference = spread(rng.gamma(2.0, 1.2, size=150))
        candidate = {key: value * 0.4 for key, value in reference.items()}

        result = compare_metric(
            "success@2A",
            within(reference, 2.0),
            within(candidate, 2.0),
            lower_is_better=False,
        )
        assert result.verdict is Verdict.IMPROVEMENT
        assert 0.0 < result.effect.value <= 1.0


class TestReportability:
    def test_the_interval_does_not_move_between_runs(self):
        """An interval that wanders is not reportable, so the seed is fixed."""
        rng = np.random.default_rng(10)
        reference = spread(rng.gamma(2.0, 1.0, size=50))
        candidate = spread(rng.gamma(2.0, 1.0, size=50))
        first = compare_metric("rmsd", reference, candidate, lower_is_better=True)
        second = compare_metric("rmsd", reference, candidate, lower_is_better=True)
        assert (first.effect.low, first.effect.high) == (second.effect.low, second.effect.high)

    def test_the_summary_names_the_verdict_and_the_failures(self):
        reference = spread([3.0] * 20)
        candidate = spread([1.0] * 20)
        text = str(compare_metric("rmsd", reference, candidate, lower_is_better=True))
        assert "improvement" in text
        assert "failures:" in text
        assert "lower is better" in text
