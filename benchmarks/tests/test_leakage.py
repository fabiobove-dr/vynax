"""Tests for the cross-dataset split audit (#63).

The cases are the ones the issue names: two aliased structures, two related
targets, a shared scaffold, and a disjoint control. Only prohibited overlaps
must fail. All metadata here is synthetic, so CI needs no dataset.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datasets.leakage import (
    Audit,
    Complex,
    OverlapKind,
    Policy,
    Rule,
    audit,
    enforce,
    find_overlaps,
    published_partitions,
)
from datasets.registry import Split

SHIPPED_POLICY = Path(__file__).resolve().parents[1] / "datasets" / "split-policy.yaml"

#: The same structure in two archives, written differently. This is the case
#: the whole module exists for: nothing looks wrong, and the split is gone.
ALIASED = [
    Complex("casf", "1IEP", "1IEP", Split.HOLDOUT, chain="A", ligand="STI"),
    Complex("pdbbind", " 1iep ", " 1iep ", Split.DEVELOPMENT, chain="a", ligand="sti"),
]

RELATED_TARGETS = [
    Complex("astex", "2abc", "2abc", Split.DEVELOPMENT, target_group="P00519"),
    Complex("posebusters", "3xyz", "3xyz", Split.VALIDATION, target_group="P00519"),
]

SHARED_SCAFFOLD = [
    Complex("astex", "4aaa", "4aaa", Split.DEVELOPMENT, scaffold="murcko:abc"),
    Complex("posebusters", "5bbb", "5bbb", Split.VALIDATION, scaffold="murcko:abc"),
]

DISJOINT = [
    Complex("astex", "6ccc", "6ccc", Split.DEVELOPMENT, target_group="Q1", scaffold="s1"),
    Complex("posebusters", "7ddd", "7ddd", Split.VALIDATION, target_group="Q2", scaffold="s2"),
]

STRICT = Policy(version=99, regime="test-strict", rules=[])
SCAFFOLDS_OK = Policy(
    version=99,
    regime="test-lenient",
    rules=[
        Rule(
            OverlapKind.SHARED_SCAFFOLD,
            (Split.DEVELOPMENT, Split.VALIDATION),
            max_overlapping=5,
            reason="weak signal",
        )
    ],
)


class TestAliasedStructures:
    """Different archives contain the same structure under different IDs."""

    def test_case_and_whitespace_do_not_hide_a_duplicate(self):
        overlaps = find_overlaps(ALIASED)
        kinds = {overlap.kind for overlap in overlaps}
        assert OverlapKind.EXACT_DUPLICATE in kinds

    def test_it_crosses_development_and_holdout(self):
        overlap = next(o for o in find_overlaps(ALIASED) if o.kind is OverlapKind.EXACT_DUPLICATE)
        assert set(overlap.splits) == {Split.DEVELOPMENT, Split.HOLDOUT}

    def test_a_duplicate_is_not_also_reported_as_a_same_structure(self):
        """It would be counted twice, and the more precise finding is the
        useful one."""
        kinds = [o.kind for o in find_overlaps(ALIASED)]
        assert kinds.count(OverlapKind.SAME_STRUCTURE) == 0

    def test_the_same_structure_with_a_different_ligand_is_its_own_kind(self):
        entries = [
            Complex("a", "1abc", "1abc", Split.DEVELOPMENT, chain="A", ligand="LG1"),
            Complex("b", "1ABC", "1ABC", Split.HOLDOUT, chain="B", ligand="LG2"),
        ]
        kinds = {o.kind for o in find_overlaps(entries)}
        assert kinds == {OverlapKind.SAME_STRUCTURE}


class TestOnlyProhibitedOverlapsFail:
    def test_the_disjoint_control_is_clean(self):
        assert audit(DISJOINT, STRICT).clean

    def test_aliased_structures_fail_every_policy(self):
        assert not audit(ALIASED, SCAFFOLDS_OK).clean

    def test_related_targets_fail_the_novel_target_regime(self):
        assert not audit(RELATED_TARGETS, STRICT).clean

    def test_a_shared_scaffold_passes_when_the_policy_allows_it(self):
        assert audit(SHARED_SCAFFOLD, SCAFFOLDS_OK).clean

    def test_the_same_shared_scaffold_fails_when_it_does_not(self):
        assert not audit(SHARED_SCAFFOLD, STRICT).clean

    def test_an_allowance_is_a_count_not_a_licence(self):
        """Six pairs against a limit of five is a failure."""
        entries = [
            Complex(f"d{i}", f"x{i}", f"x{i}", Split.DEVELOPMENT, scaffold="s") for i in range(6)
        ] + [Complex("v", "y", "y", Split.VALIDATION, scaffold="s")]
        assert not audit(entries, SCAFFOLDS_OK).clean


class TestFailsClosed:
    def test_a_kind_with_no_rule_is_forbidden(self):
        """Forgetting to write a rule must fail closed."""
        result = audit(RELATED_TARGETS, STRICT)
        finding = result.forbidden[0]
        assert finding.allowed == 0
        assert "no rule declared" in finding.reason

    def test_a_rule_does_not_leak_into_a_different_split_pair(self):
        """The shipped policy tolerates scaffold sharing between development
        and validation. Holdout is not covered by it."""
        entries = [
            Complex("a", "x", "x", Split.DEVELOPMENT, scaffold="s"),
            Complex("b", "y", "y", Split.HOLDOUT, scaffold="s"),
        ]
        assert not audit(entries, SCAFFOLDS_OK).clean

    def test_same_split_overlap_is_not_leakage(self):
        """Two development complexes sharing a target is a dataset, not a
        problem."""
        entries = [
            Complex("a", "x", "x", Split.DEVELOPMENT, target_group="P1"),
            Complex("b", "y", "y", Split.DEVELOPMENT, target_group="P1"),
        ]
        assert audit(entries, STRICT).clean


class TestEnforcement:
    """A leakage report nobody read is a leakage report that did not work."""

    def test_a_clean_audit_passes_silently(self):
        enforce(audit(DISJOINT, STRICT))

    def test_forbidden_overlap_raises(self):
        with pytest.raises(SystemExit, match="split audit failed"):
            enforce(audit(ALIASED, STRICT))

    def test_the_message_says_what_to_do_instead_of_widening_a_threshold(self):
        with pytest.raises(SystemExit) as raised:
            enforce(audit(ALIASED, STRICT))
        assert "not by widening" in str(raised.value)

    def test_the_message_names_the_policy_version_it_ran_under(self):
        with pytest.raises(SystemExit, match="v99"):
            enforce(audit(ALIASED, STRICT))


class TestThePublishableReportCarriesNoIdentifiers:
    """A list of the structures shared between two datasets is content
    derived from them, and several are not licensed for redistribution."""

    def test_no_structure_identifier_appears(self):
        published = audit(ALIASED + RELATED_TARGETS, STRICT).publishable()
        rendered = repr(published)
        for identifier in ("1IEP", "1iep", "2abc", "3xyz", "P00519"):
            assert identifier not in rendered

    def test_counts_are_still_reported(self):
        published = audit(ALIASED, STRICT).publishable()
        assert published["findings"][0]["count"] == 1
        assert published["complexes_examined"] == 2

    def test_it_records_the_policy_it_ran_under(self):
        published = audit(DISJOINT, STRICT).publishable()
        assert published["policy_version"] == 99
        assert published["regime"] == "test-strict"

    def test_the_full_audit_keeps_the_pairs_locally(self):
        """Aggregate for publishing; the pairs still have to be fixable."""
        result = audit(ALIASED, STRICT)
        assert result.findings[0].overlaps[0].left.dataset_id


class TestPublishedPartitionsArePreserved:
    def test_they_are_kept_as_their_own_track(self):
        """A paper's train/test split is evidence about that paper's claims.
        Overwriting it makes its results incomparable, and silently."""
        entries = [
            Complex("casf", "1abc", "1abc", Split.HOLDOUT, published_partition="core"),
            Complex("casf", "2abc", "2abc", Split.HOLDOUT, published_partition="refined"),
        ]
        tracks = published_partitions(entries)
        assert set(tracks) == {"casf:core", "casf:refined"}

    def test_entries_without_one_are_not_invented(self):
        assert published_partitions(DISJOINT) == {}


class TestTheShippedPolicy:
    def test_it_loads(self):
        policy = Policy.load(SHIPPED_POLICY)
        assert policy.version >= 1
        assert policy.regime

    def test_it_permits_nothing_involving_holdout(self):
        """Whatever is tolerated while tuning, the set results are reported
        on stays clean."""
        policy = Policy.load(SHIPPED_POLICY)
        for rule in policy.rules:
            assert Split.HOLDOUT not in rule.between

    def test_every_allowance_carries_a_reason(self):
        """An allowance with no reason is one nobody can review."""
        for rule in Policy.load(SHIPPED_POLICY).rules:
            assert rule.reason.strip()

    def test_the_registrys_known_overlaps_would_be_caught(self):
        """registry.yaml records CASF-2016/PDBbind as blocking. The audit
        must agree when given the metadata."""
        entries = [
            Complex("casf-2016", "1abc", "1abc", Split.HOLDOUT, chain="A", ligand="L"),
            Complex("pdbbind", "1ABC", "1ABC", Split.DEVELOPMENT, chain="A", ligand="L"),
        ]
        assert not audit(entries, Policy.load(SHIPPED_POLICY)).clean


class TestAuditOutput:
    def test_a_clean_audit_says_so(self):
        assert "no cross-split overlap" in str(audit(DISJOINT, STRICT))

    def test_forbidden_findings_sort_first(self):
        result: Audit = audit(ALIASED + SHARED_SCAFFOLD, SCAFFOLDS_OK)
        assert result.findings[0].forbidden
