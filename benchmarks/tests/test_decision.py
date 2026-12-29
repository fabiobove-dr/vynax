"""Non-inferiority decisions and clustered resampling (#61).

Three claims these tests exist to pin, each of which is a way a docking
benchmark overstates what it measured:

  overlapping marginal intervals are not "no difference"
  repeated seeds are not extra complexes
  a wide interval is absence of evidence, not evidence of equivalence
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BENCHMARKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCHMARKS))

pytest.importorskip("scipy", reason="the decision layer needs scipy")

import numpy as np  # noqa: E402
from analysis.compare import compare_metric  # noqa: E402
from analysis.decision import (  # noqa: E402
    SMALL_SAMPLE_UNITS,
    Protocol,
    Verdict,
    Weighting,
    decide,
    pair_within_units,
)


def protocol(margin: float = 0.25, **kwargs) -> Protocol:
    settings = {"endpoint": "rmsd", "lower_is_better": True, "margin": margin}
    settings.update(kwargs)
    return Protocol(**settings)


def verdict_for(a, b, margin: float = 0.25, **kwargs) -> Verdict:
    return decide(protocol(margin, **kwargs), pair_within_units(a, b)).verdict


class TestTheProtocolIsDeclaredFirst:
    def test_a_margin_of_zero_is_refused(self):
        """Without one, every result is superior or inconclusive."""
        with pytest.raises(ValueError, match="margin must be positive"):
            protocol(margin=0.0)

    def test_a_negative_margin_is_refused(self):
        with pytest.raises(ValueError, match="margin must be positive"):
            protocol(margin=-1.0)

    def test_an_impossible_alpha_is_refused(self):
        with pytest.raises(ValueError, match="alpha"):
            protocol(alpha=1.5)

    def test_the_protocol_prints_every_choice_that_changes_the_answer(self):
        text = str(protocol(margin=0.3, unit="target"))
        assert "lower is better" in text
        assert "margin 0.3" in text
        assert "unit = target" in text
        assert "alpha 0.05" in text


class TestOverlappingMarginalIntervalsAreNotNoDifference:
    """#25's guidance, corrected. This is the issue's headline example."""

    def build(self):
        """Thirty complexes of wildly differing difficulty, and a constant gain.

        Each engine's own spread runs from 0.5 to 8 A, so their marginal
        intervals overlap almost completely. The candidate is better on every
        single complex, by exactly the same amount.
        """
        rng = np.random.default_rng(3)
        difficulty = rng.uniform(0.5, 8.0, size=40)
        reference = {f"c{i:03d}": [float(value)] for i, value in enumerate(difficulty)}
        candidate = {key: [v - 0.5 for v in values] for key, values in reference.items()}
        return reference, candidate

    def test_the_marginal_intervals_overlap_almost_entirely(self):
        from scientific.metrics import Estimate

        reference, candidate = self.build()
        flat_a = [values[0] for values in reference.values()]
        flat_b = [values[0] for values in candidate.values()]

        def marginal(values):
            array = np.asarray(values)
            spread = 1.96 * array.std(ddof=1) / np.sqrt(array.size)
            return Estimate(array.mean(), array.mean() - spread, array.mean() + spread, array.size)

        assert marginal(flat_a).overlaps(marginal(flat_b))

    def test_the_paired_difference_is_nevertheless_decisive(self):
        reference, candidate = self.build()
        decision = decide(protocol(margin=0.1), pair_within_units(reference, candidate))

        assert decision.verdict is Verdict.SUPERIOR
        assert decision.gain == pytest.approx(0.5)
        assert decision.low > 0

    def test_the_unpaired_comparison_would_have_missed_it(self):
        """Why pairing is not a refinement but the whole measurement."""
        reference, candidate = self.build()
        shuffled = dict(zip(reference, list(candidate.values())[::-1], strict=True))
        paired = decide(protocol(margin=0.1), pair_within_units(reference, candidate))
        scrambled = decide(protocol(margin=0.1), pair_within_units(reference, shuffled))

        assert paired.high - paired.low < (scrambled.high - scrambled.low) / 10


class TestRepeatedSeedsAreNotExtraComplexes:
    """Counting them as independent would shrink every interval for free."""

    def build(self, seeds: int):
        rng = np.random.default_rng(11)
        reference, candidate = {}, {}
        for index in range(12):
            base = float(rng.uniform(1.0, 6.0))
            reference[f"c{index:03d}"] = [base + float(rng.normal(0, 0.05)) for _ in range(seeds)]
            candidate[f"c{index:03d}"] = [
                base - 0.3 + float(rng.normal(0, 0.05)) for _ in range(seeds)
            ]
        return reference, candidate

    def test_the_effective_sample_size_counts_units_not_rows(self):
        reference, candidate = self.build(seeds=8)
        decision = decide(protocol(), pair_within_units(reference, candidate))

        assert decision.effective_n == 12
        assert decision.rows == 96
        assert "12 independent unit(s)" in str(decision)

    def test_duplicating_every_seed_row_does_not_narrow_the_interval(self):
        """The test the issue asks for by name."""
        reference, candidate = self.build(seeds=4)
        doubled_a = {key: values * 2 for key, values in reference.items()}
        doubled_b = {key: values * 2 for key, values in candidate.items()}

        once = decide(protocol(), pair_within_units(reference, candidate))
        twice = decide(protocol(), pair_within_units(doubled_a, doubled_b))

        assert twice.effective_n == once.effective_n
        assert twice.rows == once.rows * 2
        width_once = once.high - once.low
        width_twice = twice.high - twice.low
        assert width_twice == pytest.approx(width_once, rel=0.15)

    def test_more_complexes_do_narrow_the_interval(self):
        """The contrast that makes the previous test mean something."""
        few = decide(protocol(), pair_within_units(*self.build(seeds=4)))

        rng = np.random.default_rng(11)
        reference, candidate = {}, {}
        for index in range(120):
            base = float(rng.uniform(1.0, 6.0))
            reference[f"c{index:03d}"] = [base]
            candidate[f"c{index:03d}"] = [base - 0.3 + float(rng.normal(0, 0.05))]
        many = decide(protocol(), pair_within_units(reference, candidate))

        assert many.effective_n == 120
        assert (many.high - many.low) < (few.high - few.low)

    def test_clustering_by_target_reduces_the_units_further(self):
        """A claim about new targets has fewer units than one about complexes."""
        reference, candidate = self.build(seeds=2)
        by_target = {key: f"t{index // 4}" for index, key in enumerate(sorted(reference))}

        per_complex = decide(protocol(), pair_within_units(reference, candidate))
        per_target = decide(
            protocol(unit="target"),
            pair_within_units(reference, candidate, cluster_of=by_target),
        )

        assert per_complex.effective_n == 12
        assert per_target.effective_n == 3
        assert per_target.rows == per_complex.rows


class TestTheVerdicts:
    def constant(self, gain: float, units: int = 40, spread: float = 0.02):
        rng = np.random.default_rng(5)
        reference = {f"c{i:03d}": [float(rng.uniform(1.0, 5.0))] for i in range(units)}
        candidate = {
            key: [values[0] - gain + float(rng.normal(0, spread))]
            for key, values in reference.items()
        }
        return reference, candidate

    def test_a_clear_gain_is_superior(self):
        assert verdict_for(*self.constant(0.8), margin=0.25) is Verdict.SUPERIOR

    def test_a_small_loss_inside_the_margin_is_non_inferior_or_equivalent(self):
        """Worse, but not by enough to matter, and measured precisely."""
        assert verdict_for(*self.constant(-0.05), margin=0.25) in (
            Verdict.NON_INFERIOR,
            Verdict.EQUIVALENT,
        )

    def test_a_tight_null_is_equivalent(self):
        """The whole interval sits inside the margin."""
        decision = decide(protocol(margin=0.5), pair_within_units(*self.constant(0.0)))
        assert decision.verdict is Verdict.EQUIVALENT
        assert decision.low > -0.5 and decision.high < 0.5

    def test_a_meaningful_loss_is_inferior(self):
        """The test the issue asks for by name."""
        decision = decide(protocol(margin=0.25), pair_within_units(*self.constant(-1.0)))
        assert decision.verdict is Verdict.INFERIOR
        assert decision.high < -0.25

    def test_a_wide_null_is_inconclusive_and_not_equivalent(self):
        """The distinction that matters most: absence of evidence.

        The point estimate is zero and the interval runs far past the margin
        in both directions. Calling that 'equivalent' claims a measurement
        nobody made.
        """
        decision = decide(
            protocol(margin=0.1),
            pair_within_units(*self.constant(0.0, units=40, spread=3.0)),
        )
        assert decision.verdict is Verdict.INCONCLUSIVE
        assert decision.low < -0.1 < 0.1 < decision.high
        assert "absence of evidence" in str(decision)

    def test_direction_is_oriented_so_positive_is_better(self):
        """The same numbers read as a success rate rather than an RMSD."""
        reference, candidate = self.constant(0.8)
        lower = decide(protocol(margin=0.25), pair_within_units(reference, candidate))
        higher = decide(
            protocol(margin=0.25, lower_is_better=False),
            pair_within_units(reference, candidate),
        )
        assert lower.gain == pytest.approx(-higher.gain)
        assert lower.verdict is Verdict.SUPERIOR
        assert higher.verdict is Verdict.INFERIOR


class TestEvidenceIsReported:
    def test_too_few_units_is_inconclusive_however_large_the_effect(self):
        reference = {f"c{i}": [5.0] for i in range(4)}
        candidate = {f"c{i}": [0.1] for i in range(4)}
        assert verdict_for(reference, candidate) is Verdict.INCONCLUSIVE

    def test_a_small_sample_is_flagged_even_when_it_decides(self):
        rng = np.random.default_rng(7)
        reference = {f"c{i}": [float(rng.uniform(1, 5))] for i in range(8)}
        candidate = {key: [values[0] - 2.0] for key, values in reference.items()}
        decision = decide(protocol(), pair_within_units(reference, candidate))

        assert decision.verdict is Verdict.SUPERIOR
        assert decision.underpowered
        assert f"fewer than {SMALL_SAMPLE_UNITS} independent units" in str(decision)

    def test_a_large_sample_is_not_flagged(self):
        rng = np.random.default_rng(7)
        reference = {f"c{i}": [float(rng.uniform(1, 5))] for i in range(40)}
        candidate = {key: [values[0] - 2.0] for key, values in reference.items()}
        assert not decide(protocol(), pair_within_units(reference, candidate)).underpowered

    def test_nothing_paired_is_inconclusive_rather_than_an_error(self):
        decision = decide(protocol(), pair_within_units({"a": [1.0]}, {"b": [1.0]}))
        assert decision.effective_n == 0
        assert decision.verdict is Verdict.INCONCLUSIVE


class TestFailureAsymmetryStillTravels:
    """Nesting the pairing by unit does not make pairing's one bias go away."""

    def test_lopsided_failures_confound_a_decision_too(self):
        reference = {f"c{i}": [None if i < 20 else 3.0] for i in range(60)}
        candidate = {key: [1.0] for key in reference}
        decision = decide(protocol(), pair_within_units(reference, candidate))

        assert decision.asymmetry.a_only == 20
        assert decision.confounded
        assert "failures:" in str(decision)

    def test_balanced_failures_are_not_flagged(self):
        reference = {f"c{i}": [None if i < 5 else 3.0] for i in range(60)}
        candidate = {f"c{i}": [None if 5 <= i < 10 else 1.0] for i in range(60)}
        assert not decide(protocol(), pair_within_units(reference, candidate)).confounded


class TestWeighting:
    def test_unit_weighting_gives_every_complex_the_same_say(self):
        reference = {"a": [10.0] * 20, "b": [10.0]}
        candidate = {"a": [10.0] * 20, "b": [8.0]}
        unit = decide(protocol(margin=0.5), pair_within_units(reference, candidate))
        row = decide(
            protocol(margin=0.5, weighting=Weighting.ROW),
            pair_within_units(reference, candidate),
        )
        # One unit improved by 2, one by 0. Unit-weighted: 1.0. Row-weighted:
        # the 20-row unit dominates, so nearly 0.
        assert unit.gain == pytest.approx(1.0)
        assert row.gain < 0.2


class TestItAgreesWithTheSimplerLayerWhereItShould:
    def test_one_row_per_complex_matches_compare_metric(self):
        """With no repeated seeds there is nothing to cluster, so the two
        layers are measuring the same thing and must not disagree."""
        rng = np.random.default_rng(13)
        reference = {f"c{i:03d}": float(rng.uniform(1, 6)) for i in range(50)}
        candidate = {key: value - 0.4 for key, value in reference.items()}

        simple = compare_metric("rmsd", reference, candidate, lower_is_better=True)
        strict = decide(
            protocol(margin=0.1),
            pair_within_units(
                {k: [v] for k, v in reference.items()},
                {k: [v] for k, v in candidate.items()},
            ),
        )
        # compare_metric reports candidate - reference; decide orients it so
        # positive is better, which for an RMSD is the negation.
        assert strict.gain == pytest.approx(-simple.effect.value, rel=1e-9)
