"""Tests for virtual screening enrichment (#64).

The hand-computed cases the issue names: perfect, reversed and tied rankings,
a tie spanning the cutoff, a failed active, an all-negative target, and
permutation invariance.
"""

from __future__ import annotations

import math
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scientific.screening import (
    Direction,
    Label,
    Scored,
    average_precision,
    best_pose_per_compound,
    check_unique,
    coverage_of,
    enrichment_factor,
    evaluate_target,
    hit_rate,
    macro_average,
    precision_recall_at,
    roc_auc,
)

LOWER = Direction.LOWER_IS_BETTER
HIGHER = Direction.HIGHER_IS_BETTER
A, D, U = Label.ACTIVE, Label.DECOY, Label.UNKNOWN


def library(actives: list[float | None], decoys: list[float | None]) -> list[Scored]:
    return [Scored(f"a{i}", A, score) for i, score in enumerate(actives)] + [
        Scored(f"d{i}", D, score) for i, score in enumerate(decoys)
    ]


#: 5 actives ranked above 95 decoys. EF1% takes the top 1 compound; the
#: baseline active rate is 5/100, so a hit there is 1/(5/100) = 20.
PERFECT = library([-12.0, -11.9, -11.8, -11.7, -11.6], [-5.0 + i * 0.01 for i in range(95)])
REVERSED = library([-1.0, -0.9, -0.8, -0.7, -0.6], [-12.0 + i * 0.01 for i in range(95)])


class TestHandComputedRankings:
    def test_perfect_enrichment_is_the_maximum(self):
        result = enrichment_factor(PERFECT, 0.01, LOWER)
        assert result.optimistic == pytest.approx(20.0)
        assert result.determined

    def test_perfect_auc_is_one(self):
        assert roc_auc(PERFECT, LOWER) == 1.0

    def test_reversed_auc_is_zero(self):
        assert roc_auc(REVERSED, LOWER) == 0.0

    def test_reversed_enrichment_is_zero(self):
        assert enrichment_factor(REVERSED, 0.01, LOWER).optimistic == 0.0

    def test_perfect_average_precision_is_one(self):
        assert average_precision(PERFECT, LOWER) == pytest.approx(1.0)

    def test_direction_is_obeyed_not_inferred(self):
        """The same numbers with the opposite convention invert the result."""
        assert roc_auc(PERFECT, HIGHER) == 0.0

    def test_ef5_sees_all_five_actives(self):
        result = enrichment_factor(PERFECT, 0.05, LOWER)
        assert result.cutoff_rank == 5
        assert result.optimistic == pytest.approx(20.0)


class TestTies:
    """The failure this module exists for: silent, reproducible, flattering."""

    def test_an_entirely_tied_library_is_not_determined(self):
        rows = library([-9.0] * 5, [-9.0] * 95)
        result = enrichment_factor(rows, 0.01, LOWER)
        assert not result.determined
        assert result.pessimistic == 0.0
        assert result.optimistic == pytest.approx(20.0)

    def test_an_entirely_tied_library_scores_random_on_auc(self):
        """Half credit for ties is what makes this the honest 0.5 rather than
        whatever the file order happened to be."""
        rows = library([-9.0] * 5, [-9.0] * 95)
        assert roc_auc(rows, LOWER) == 0.5

    def test_a_tie_spanning_the_cutoff_reports_both_bounds(self):
        """Two actives and two decoys tied at the boundary: the top 1 may or
        may not be an active, and the scores do not say which."""
        rows = library([-9.0, -9.0], [-9.0, -9.0] + [-1.0] * 96)
        result = enrichment_factor(rows, 0.01, LOWER)
        assert result.tied_at_cutoff == 4
        assert result.pessimistic < result.optimistic

    def test_a_tie_entirely_inside_the_cutoff_is_determined(self):
        """Ties only create ambiguity where they cross the boundary."""
        rows = library([-9.0] * 5, [-1.0] * 95)
        result = enrichment_factor(rows, 0.05, LOWER)
        assert result.determined

    def test_the_midpoint_is_not_reported(self):
        """A reader must see the range, not an average that looks measured."""
        rows = library([-9.0] * 5, [-9.0] * 95)
        rendered = str(enrichment_factor(rows, 0.01, LOWER))
        assert " to " in rendered
        assert "tied across the cutoff" in rendered


class TestPermutationInvariance:
    """Sorting ties puts the file's layout at the top of the ranking. If the
    actives were loaded first -- which is how these files are assembled -- the
    metric measures the file, not the engine."""

    @pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
    def test_metrics_do_not_move_when_the_rows_are_shuffled(self, seed):
        rows = library([-9.0, -9.0, -8.0, -7.0, -9.0], [-9.0] * 50 + [-6.0] * 45)
        shuffled = rows[:]
        random.Random(seed).shuffle(shuffled)

        assert roc_auc(shuffled, LOWER) == roc_auc(rows, LOWER)
        assert average_precision(shuffled, LOWER) == average_precision(rows, LOWER)
        for attribute in ("optimistic", "pessimistic"):
            assert getattr(enrichment_factor(shuffled, 0.01, LOWER), attribute) == getattr(
                enrichment_factor(rows, 0.01, LOWER), attribute
            )
        assert precision_recall_at(shuffled, 10, LOWER) == precision_recall_at(rows, 10, LOWER)

    def test_actives_first_does_not_beat_actives_last(self):
        """The concrete form of the bug: the same tied library, assembled two
        ways."""
        actives = [Scored(f"a{i}", A, -9.0) for i in range(5)]
        decoys = [Scored(f"d{i}", D, -9.0) for i in range(95)]
        assert roc_auc(actives + decoys, LOWER) == roc_auc(decoys + actives, LOWER)


class TestFailedRuns:
    """An engine scored only on the compounds it managed is reporting the
    enrichment of an easier library than the one it was given."""

    def test_a_failed_active_stays_in_the_denominator(self):
        rows = library([-12.0, None, None, None, None], [-5.0] * 95)
        assert coverage_of(rows).actives == 5
        assert coverage_of(rows).failed == 4

    def test_a_failed_active_is_ranked_last_not_dropped(self):
        """Dropping it would make a crash-prone engine look selective."""
        with_failure = library([None], [-5.0] * 9)
        assert roc_auc(with_failure, LOWER) == 0.0

    def test_a_failed_decoy_does_not_help_the_engine(self):
        rows = library([-5.0], [None] * 9)
        assert roc_auc(rows, LOWER) == 1.0

    def test_failures_rank_last_in_both_directions(self):
        """`None` must not sort as a very good higher-is-better score."""
        rows = library([None], [1.0] * 9)
        assert roc_auc(rows, HIGHER) == 0.0


class TestDegenerateTargets:
    def test_an_all_negative_target_is_undefined_not_zero(self):
        """Enrichment over a library with no actives is a question with no
        answer; scoring it zero would drag a macro-average down."""
        rows = library([], [-5.0] * 100)
        assert math.isnan(enrichment_factor(rows, 0.01, LOWER).optimistic)
        assert math.isnan(roc_auc(rows, LOWER))

    def test_an_all_positive_target_is_undefined(self):
        rows = library([-5.0] * 100, [])
        assert math.isnan(roc_auc(rows, LOWER))
        assert math.isnan(average_precision(rows, LOWER))

    def test_an_empty_library_does_not_raise(self):
        assert math.isnan(enrichment_factor([], 0.01, LOWER).optimistic)


class TestUnlabelledCompounds:
    """A library usually contains compounds nobody has tested."""

    def test_they_are_not_counted_as_decoys(self):
        """Counting them inactive invents data."""
        rows = library([-12.0], [-5.0] * 9) + [Scored(f"u{i}", U, -13.0) for i in range(10)]
        # The unknowns score better than everything; if they were decoys the
        # AUC would collapse.
        assert roc_auc(rows, LOWER) == 1.0

    def test_they_are_reported_as_coverage(self):
        rows = [*library([-12.0], [-5.0]), Scored("u0", U, -13.0)]
        coverage = coverage_of(rows)
        assert coverage.unlabelled == 1
        assert coverage.evaluated == 2

    def test_coverage_is_rendered_beside_the_number(self):
        rows = [*library([-12.0, None], [-5.0]), Scored("u0", U, -13.0)]
        assert "unlabelled and excluded" in str(coverage_of(rows))


class TestDuplicatesAndPoses:
    def test_duplicate_compound_ids_are_refused(self):
        rows = [Scored("same", A, -9.0), Scored("same", D, -8.0)]
        with pytest.raises(ValueError, match="more than once"):
            check_unique(rows)

    def test_the_refusal_names_the_collapsing_step(self):
        rows = [Scored("same", A, -9.0), Scored("same", A, -8.0)]
        with pytest.raises(ValueError, match="best_pose_per_compound"):
            check_unique(rows)

    def test_poses_collapse_to_the_best_score(self):
        rows = [Scored("c", A, -7.0), Scored("c", A, -9.0), Scored("c", A, -8.0)]
        assert best_pose_per_compound(rows, LOWER)[0].score == -9.0

    def test_best_means_best_by_direction(self):
        rows = [Scored("c", A, -7.0), Scored("c", A, -9.0)]
        assert best_pose_per_compound(rows, HIGHER)[0].score == -7.0

    def test_a_compound_whose_poses_all_failed_survives(self):
        """Dropping it would silently shrink the denominator."""
        rows = [Scored("c", A, None), Scored("c", A, None)]
        collapsed = best_pose_per_compound(rows, LOWER)
        assert len(collapsed) == 1
        assert collapsed[0].score is None

    def test_a_scored_pose_beats_a_failed_one(self):
        rows = [Scored("c", A, None), Scored("c", A, -9.0)]
        assert best_pose_per_compound(rows, LOWER)[0].score == -9.0


class TestLabelsNeverChooseAnything:
    def test_pose_selection_ignores_the_label(self):
        """Choosing the pose that happens to be an active's is training on
        the test set with extra steps. The API offers no way to do it, and
        this pins that collapsing is purely by score."""
        by_score = [Scored("c", A, -7.0), Scored("c", D, -9.0)]
        flipped = [Scored("c", D, -7.0), Scored("c", A, -9.0)]
        assert best_pose_per_compound(by_score, LOWER)[0].score == -9.0
        assert best_pose_per_compound(flipped, LOWER)[0].score == -9.0


class TestPrecisionRecall:
    def test_at_a_budget_covering_every_active(self):
        rows = library([-12.0, -11.0], [-5.0] * 8)
        precision, recall = precision_recall_at(rows, 2, LOWER)
        assert precision == pytest.approx(1.0)
        assert recall == pytest.approx(1.0)

    def test_a_budget_beyond_the_library_is_clamped(self):
        rows = library([-12.0], [-5.0] * 4)
        precision, recall = precision_recall_at(rows, 1000, LOWER)
        assert recall == pytest.approx(1.0)
        assert precision == pytest.approx(0.2)

    def test_a_tie_contributes_its_expectation_not_its_best_case(self):
        """One active and one decoy tied, budget of one: half an active is
        expected, and claiming one would be the same optimism the enrichment
        bounds exist to make visible."""
        rows = library([-9.0], [-9.0])
        precision, _ = precision_recall_at(rows, 1, LOWER)
        assert precision == pytest.approx(0.5)


class TestMacroAverage:
    def test_it_averages_over_targets_not_compounds(self):
        """A library with one enormous target and ten small ones is one
        experiment repeated, not eleven."""
        big = evaluate_target("big", library([-12.0] * 50, [-5.0] * 950), LOWER)
        small = evaluate_target("small", library([-1.0], [-12.0] * 9), LOWER)
        averaged = macro_average([big, small], lambda result: result.auc)
        assert averaged.value == pytest.approx((1.0 + 0.0) / 2)
        assert averaged.n == 2

    def test_undefined_targets_are_excluded_not_scored_zero(self):
        good = evaluate_target("good", library([-12.0], [-5.0] * 9), LOWER)
        empty = evaluate_target("empty", library([], [-5.0] * 10), LOWER)
        averaged = macro_average([good, empty], lambda result: result.auc)
        assert averaged.value == pytest.approx(1.0)
        assert averaged.n == 1

    def test_all_undefined_gives_no_number(self):
        empty = evaluate_target("empty", library([], [-5.0] * 10), LOWER)
        assert math.isnan(macro_average([empty], lambda result: result.auc).value)

    def test_one_target_has_no_interval(self):
        """A confidence interval over one target is not a measurement."""
        only = evaluate_target("only", library([-12.0], [-5.0] * 9), LOWER)
        averaged = macro_average([only], lambda result: result.auc)
        assert math.isnan(averaged.low)

    def test_hit_rate_uses_the_pessimistic_bound(self):
        """A target that only beats random in the best arrangement of its
        ties has not been shown to beat random."""
        tied = evaluate_target("tied", library([-9.0] * 5, [-9.0] * 95), LOWER)
        assert tied.enrichment[0.01].optimistic > 1.0
        assert hit_rate([tied], 0.01).value == 0.0


class TestEvaluateTarget:
    def test_it_reports_coverage_beside_the_metrics(self):
        result = evaluate_target("t", library([-12.0, None], [-5.0] * 8), LOWER)
        assert result.coverage.failed == 1
        assert result.coverage.actives == 2

    def test_it_refuses_duplicates(self):
        rows = [Scored("same", A, -9.0), Scored("same", D, -8.0)]
        with pytest.raises(ValueError):
            evaluate_target("t", rows, LOWER)

    def test_both_fractions_are_computed(self):
        result = evaluate_target("t", PERFECT, LOWER)
        assert set(result.enrichment) == {0.01, 0.05}
