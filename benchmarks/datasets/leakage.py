"""Cross-dataset overlap: finding it, declaring what is allowed, refusing the rest.

#21 freezes split assignments *within* a dataset. That is not enough. Different
archives contain the same structure under different identifiers, so a complex
can sit in development in one dataset and in holdout in another, and every
guarantee the splits were supposed to give is gone without anything looking
wrong.

The three decisions that make this worth having
───────────────────────────────────────────────

**The policy is declared before the audit runs, or it is not a policy.** A
threshold chosen after seeing the overlap is a description of the data, not a
rule about it -- and it will always be chosen just loose enough to let the
current run through. `Policy` carries its own version and the audit records
which version it ran under, so a loosened rule is visible in the diff rather
than in a number that quietly moved.

**Forbidden overlap stops the run, before it starts.** A leakage report nobody
read is a leakage report that did not work. `enforce` raises, and it raises
before execution rather than after hours of docking, because the only moment
this is cheap to fix is the moment before the run.

**The publishable report carries counts, not identifiers.** This is the part
that is easy to get wrong while feeling diligent: a list of the PDB IDs shared
between CASF-2016 and PDBbind *is* content derived from a dataset that is not
licensed for redistribution. The full report stays local; `publishable()`
returns aggregates.

Published partitions are preserved as their own labelled track rather than
being merged into ours. A paper's train/test split is evidence about that
paper's claims; overwriting it with our own assignment makes its results
incomparable and silently so.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

import yaml

from datasets.registry import Split


class OverlapKind(str, Enum):
    """Kinds of overlap, separated because they justify different rules.

    An exact duplicate is the same measurement twice. A shared target is a
    generalisation question. A shared scaffold is a weaker one still.
    Collapsing them into "overlap" forces one threshold onto three different
    claims.
    """

    EXACT_DUPLICATE = "exact_duplicate"
    SAME_STRUCTURE = "same_structure"
    RELATED_TARGET = "related_target"
    SHARED_SCAFFOLD = "shared_scaffold"


@dataclass(frozen=True)
class Complex:
    """One entry, with the identifiers an overlap is judged on.

    `dataset_id` is whatever the archive called it, kept so a finding can be
    traced back. Matching is done on the canonical fields, because the whole
    problem is that archives disagree about names.
    """

    dataset: str
    dataset_id: str
    structure: str
    split: Split
    chain: str | None = None
    ligand: str | None = None
    #: Protein grouping, e.g. a UniProt accession. Two entries sharing one are
    #: the same target, whatever their structures are called.
    target_group: str | None = None
    #: Ligand grouping, e.g. a Murcko scaffold hash.
    scaffold: str | None = None
    #: The partition a published benchmark assigned, if any. Preserved, never
    #: overwritten: a paper's split is evidence about that paper's claims.
    published_partition: str | None = None

    @property
    def canonical_structure(self) -> str:
        """Case-folded and stripped.

        `1IEP`, `1iep` and ` 1iep ` are one structure. Archives disagree about
        case constantly, and an audit that treats them as distinct reports no
        overlap while the overlap is total.
        """
        return self.structure.strip().casefold()

    @property
    def exact_key(self) -> tuple[str, str | None, str | None]:
        return (
            self.canonical_structure,
            (self.chain or "").strip().casefold() or None,
            (self.ligand or "").strip().casefold() or None,
        )


@dataclass(frozen=True)
class Overlap:
    kind: OverlapKind
    key: str
    left: Complex
    right: Complex

    @property
    def splits(self) -> tuple[Split, Split]:
        return (self.left.split, self.right.split)

    @property
    def datasets(self) -> tuple[str, str]:
        return (self.left.dataset, self.right.dataset)


@dataclass(frozen=True)
class Rule:
    """What is allowed, between which splits, and how much.

    `max_overlapping` is a count, not a fraction: fractions move when the
    dataset grows, and a rule that loosens itself as more data arrives is the
    opposite of a guard.
    """

    kind: OverlapKind
    between: tuple[Split, Split]
    max_overlapping: int = 0
    reason: str = ""

    def covers(self, overlap: Overlap) -> bool:
        return overlap.kind is self.kind and set(overlap.splits) == set(self.between)


@dataclass(frozen=True)
class Policy:
    """Declared in advance, versioned, and recorded with the audit."""

    version: int
    regime: str
    rules: list[Rule] = field(default_factory=list)

    @classmethod
    def load(cls, path) -> Policy:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        return cls(
            version=int(raw["version"]),
            regime=str(raw["regime"]),
            rules=[
                Rule(
                    kind=OverlapKind(rule["kind"]),
                    between=(Split(rule["between"][0]), Split(rule["between"][1])),
                    max_overlapping=int(rule.get("max_overlapping", 0)),
                    reason=rule.get("reason", ""),
                )
                for rule in raw.get("rules", [])
            ],
        )

    def allowance(self, overlap: Overlap) -> Rule | None:
        for rule in self.rules:
            if rule.covers(overlap):
                return rule
        return None


@dataclass(frozen=True)
class Finding:
    kind: OverlapKind
    splits: tuple[Split, Split]
    overlaps: list[Overlap]
    allowed: int
    reason: str

    @property
    def count(self) -> int:
        return len(self.overlaps)

    @property
    def forbidden(self) -> bool:
        return self.count > self.allowed

    def __str__(self) -> str:
        verdict = "FORBIDDEN" if self.forbidden else "allowed"
        left, right = sorted(split.value for split in self.splits)
        return (
            f"{verdict:10s} {self.kind.value:18s} {left} ~ {right}: "
            f"{self.count} (allowed {self.allowed})"
        )


@dataclass(frozen=True)
class Audit:
    policy_version: int
    regime: str
    findings: list[Finding]
    examined: int

    @property
    def forbidden(self) -> list[Finding]:
        return [finding for finding in self.findings if finding.forbidden]

    @property
    def clean(self) -> bool:
        return not self.forbidden

    def publishable(self) -> dict[str, Any]:
        """Aggregates only, with no identifiers.

        A list of the structures shared between two datasets is content
        derived from them, and several of them are not licensed for
        redistribution. Counts are a finding; the list is the data.
        """
        return {
            "policy_version": self.policy_version,
            "regime": self.regime,
            "complexes_examined": self.examined,
            "clean": self.clean,
            "findings": [
                {
                    "kind": finding.kind.value,
                    "splits": sorted(split.value for split in finding.splits),
                    "count": finding.count,
                    "allowed": finding.allowed,
                    "forbidden": finding.forbidden,
                }
                for finding in self.findings
            ],
        }

    def __str__(self) -> str:
        head = (
            f"split audit · regime {self.regime} · policy v{self.policy_version} · "
            f"{self.examined} complexes"
        )
        if not self.findings:
            return f"{head}\n  no cross-split overlap found"
        return "\n".join([head, *(f"  {finding}" for finding in self.findings)])


def _pairs_by(entries: list[Complex], key) -> dict[Any, list[Complex]]:
    grouped: dict[Any, list[Complex]] = defaultdict(list)
    for entry in entries:
        value = key(entry)
        if value is not None:
            grouped[value].append(entry)
    return grouped


def find_overlaps(entries: list[Complex]) -> list[Overlap]:
    """Every cross-split overlap, by kind.

    Only pairs in *different* splits are reported: two development complexes
    sharing a target is not leakage, it is a dataset.
    """
    found: list[Overlap] = []

    for kind, key in (
        (OverlapKind.EXACT_DUPLICATE, lambda entry: entry.exact_key),
        (OverlapKind.SAME_STRUCTURE, lambda entry: entry.canonical_structure),
        (OverlapKind.RELATED_TARGET, lambda entry: entry.target_group),
        (OverlapKind.SHARED_SCAFFOLD, lambda entry: entry.scaffold),
    ):
        for value, group in _pairs_by(entries, key).items():
            for index, left in enumerate(group):
                for right in group[index + 1 :]:
                    if left.split is right.split:
                        continue
                    if kind is OverlapKind.SAME_STRUCTURE and left.exact_key == right.exact_key:
                        # Already reported, more precisely, as a duplicate.
                        continue
                    found.append(Overlap(kind, str(value), left, right))
    return found


def audit(entries: list[Complex], policy: Policy) -> Audit:
    """Group the overlaps by kind and split pair, and judge each against the
    policy that was declared before this ran."""
    grouped: dict[tuple[OverlapKind, frozenset], list[Overlap]] = defaultdict(list)
    for overlap in find_overlaps(entries):
        grouped[(overlap.kind, frozenset(overlap.splits))].append(overlap)

    findings = []
    for (kind, splits), overlaps in grouped.items():
        rule = policy.allowance(overlaps[0])
        findings.append(
            Finding(
                kind=kind,
                splits=tuple(splits),
                overlaps=overlaps,
                allowed=rule.max_overlapping if rule else 0,
                reason=rule.reason if rule else "no rule declared; nothing is allowed by default",
            )
        )

    findings.sort(key=lambda finding: (not finding.forbidden, finding.kind.value))
    return Audit(policy.version, policy.regime, findings, len(entries))


def enforce(result: Audit) -> None:
    """Stop before the run, not after it.

    The only moment leakage is cheap to fix is the moment before hours of
    docking have been spent producing numbers that have to be thrown away.
    """
    if result.clean:
        return
    lines = [
        f"split audit failed under policy v{result.policy_version} "
        f"({result.regime}). Forbidden overlap between splits:",
        "",
    ]
    for finding in result.forbidden:
        lines.append(f"  {finding}")
        if finding.reason:
            lines.append(f"      {finding.reason}")
    lines += [
        "",
        "Tune on development, select on validation, report on holdout. An overlap",
        "across those boundaries invalidates the result permanently, and no amount",
        "of good faith repairs it afterwards.",
        "",
        "Either exclude the overlapping complexes, or declare the overlap in the",
        "policy with a reason -- deliberately, in a reviewable diff, not by widening",
        "a threshold until the run passes.",
    ]
    raise SystemExit("\n".join(lines))


def published_partitions(entries: list[Complex]) -> dict[str, list[str]]:
    """The partitions published benchmarks assigned, kept as their own track.

    A paper's train/test split is evidence about that paper's claims.
    Overwriting it with ours makes those results incomparable, and silently.
    """
    tracks: dict[str, list[str]] = defaultdict(list)
    for entry in entries:
        if entry.published_partition:
            tracks[f"{entry.dataset}:{entry.published_partition}"].append(entry.dataset_id)
    return dict(tracks)
