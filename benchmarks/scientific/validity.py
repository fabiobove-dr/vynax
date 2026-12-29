"""Is the pose physically possible, not merely close to the right place?

A pose can have an excellent RMSD and be impossible: bonds at lengths no bond
takes, an aromatic ring bent out of plane, atoms inside the protein. Reporting
RMSD alone is how a docking engine gets credit for poses no chemist would
accept, and it is the reason the headline number in this project is
**accurate *and* valid**, never accuracy by itself.

The checks are PoseBusters', not ours. Reimplementing twenty geometric and
chemical tests would be twenty chances to be subtly wrong in our own favour,
and the whole point of an independent benchmark is that its verdicts can be
checked against somebody else's.

Two decisions in here that are not obvious
──────────────────────────────────────────

**The `redock` configuration is refused.** It is the one most people reach
for, and it adds a column named `rmsd_≤_2å`: PoseBusters computing its own
RMSD, by its own definition. Vynax already has an RMSD, in `rmsd.py`, built
specifically to avoid the alignment mistake that makes a 5 Å error score 0.0.
Two RMSD definitions reaching the same report is exactly the ambiguity that
lets a benchmark quietly answer a different question than the one asked, so
only `dock` and `mol` are allowed: validity here, accuracy there, and the
combined verdict computed from the two where a reader can see it happen.

**A pose that would not load is not an invalid pose.** `mol_pred_loaded`,
`sanitization` and `inchi_convertible` are checks on whether there was
anything to assess, not on whether the chemistry was good. Collapsing a
broken file into "physically invalid" would make a parser bug look like an
engine producing bad poses -- a different problem with a different fix -- so
the two are separable here.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from posebusters import PoseBusters
from rdkit import Chem

from scientific.metrics import THRESHOLDS, Estimate, PoseAccuracy, top_n_success, wilson_interval

# PoseBusters narrates "No PDB information found. Assuming organic molecule."
# once per molecule. A benchmark run that buries its own output under one line
# per pose is harder to read, and what matters is reported as values below.
logging.getLogger("posebusters").setLevel(logging.ERROR)

#: Configurations whose output is validity and nothing else. `redock` is
#: excluded deliberately -- see this module's docstring.
ALLOWED_CONFIGS = ("dock", "mol")

#: Checks that say whether there was anything to assess, rather than whether
#: what was assessed is physically plausible.
LOADING_CHECKS = frozenset(
    {"mol_pred_loaded", "mol_true_loaded", "mol_cond_loaded", "sanitization", "inchi_convertible"}
)


@dataclass(frozen=True)
class PoseValidity:
    """One pose's verdict, check by check.

    `checks` is kept whole rather than reduced to a boolean, because which
    check failed is the useful part: failures concentrated in internal energy
    and failures concentrated in protein-ligand clash point at different fixes
    entirely, and a single `valid` flag cannot tell them apart.
    """

    checks: Mapping[str, bool]

    @property
    def valid(self) -> bool:
        return bool(self.checks) and all(self.checks.values())

    @property
    def loaded(self) -> bool:
        """Whether there was a molecule to assess at all."""
        return all(passed for name, passed in self.checks.items() if name in LOADING_CHECKS)

    @property
    def failures(self) -> tuple[str, ...]:
        return tuple(sorted(name for name, passed in self.checks.items() if not passed))

    def __str__(self) -> str:
        if self.valid:
            return "valid"
        if not self.loaded:
            return f"not assessable ({', '.join(self.failures)})"
        return f"invalid: {', '.join(self.failures)}"


class ValidityChecker:
    """A reusable PoseBusters instance.

    Reusable because constructing one re-reads the configuration, and a
    benchmark assesses thousands of poses. The alternative, one instance per
    pose, spends most of a run on setup.
    """

    def __init__(self, config: str = "dock") -> None:
        if config not in ALLOWED_CONFIGS:
            raise ValueError(
                f"config must be one of {ALLOWED_CONFIGS}, not {config!r}. "
                f"'redock' adds PoseBusters' own RMSD column to the output, and a "
                f"second RMSD definition reaching the same report is how a "
                f"benchmark comes to answer a question nobody asked. Accuracy "
                f"comes from scientific/rmsd.py; this module reports validity."
            )
        self.config = config
        self._buster = PoseBusters(config=config)

    def check(
        self,
        poses: Sequence[Chem.Mol],
        receptor: Chem.Mol | None = None,
    ) -> list[PoseValidity]:
        """Assess poses in the order given, one verdict each.

        Order is preserved because the caller's ranking is meaningful: which
        pose the engine put first is part of what a benchmark measures, and a
        reordered result would silently answer a different question.

        A pose PoseBusters cannot read comes back as a `PoseValidity` whose
        loading checks failed, never as a missing row -- a row that vanishes
        is a failure removed from the denominator.
        """
        if not poses:
            return []
        if self.config == "dock" and receptor is None:
            raise ValueError(
                "the 'dock' configuration checks the pose against the protein, "
                "so it needs the receptor. Use config='mol' to assess the "
                "ligand's own geometry without one."
            )

        frame = self._buster.bust(list(poses), None, receptor)
        verdicts = [
            PoseValidity(checks={str(name): bool(value) for name, value in row.items()})
            for _, row in frame.iterrows()
        ]

        if len(verdicts) != len(poses):
            # PoseBusters returning a different number of rows than it was
            # given would silently misalign every verdict with its pose, and
            # a misaligned verdict is worse than none.
            raise RuntimeError(
                f"PoseBusters returned {len(verdicts)} verdicts for {len(poses)} poses"
            )
        return verdicts


# ── aggregation ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ValiditySummary:
    """Validity over a set of poses, with the per-check breakdown."""

    attempted: int
    assessed: int
    valid: Estimate
    failure_rates: dict[str, Estimate]

    @property
    def unassessable(self) -> int:
        return self.attempted - self.assessed

    def __str__(self) -> str:
        lines = [f"valid {self.valid}"]
        if self.unassessable:
            lines.append(f"{self.unassessable} of {self.attempted} could not be assessed")
        worst = [(name, rate) for name, rate in self.failure_rates.items() if rate.value > 0]
        if worst:
            lines.append("failed checks, worst first:")
            lines.extend(f"  {name:40s} {rate}" for name, rate in worst)
        return "\n".join(lines)


def summarise(
    validities: Iterable[PoseValidity | None],
    attempted: int | None = None,
) -> ValiditySummary:
    """Validity rate and per-check failure rates, over attempts.

    `None` means no verdict was produced for that pose -- the engine made no
    pose, or the file could not be read. Those stay in the denominator of the
    validity rate, for the same reason failures stay in the denominator of
    every success rate in this project: an engine assessed only on the poses
    it managed to produce is being scored on its own private subset.
    """
    given = list(validities)
    total = attempted if attempted is not None else len(given)
    assessed = [verdict for verdict in given if verdict is not None]

    names: list[str] = []
    for verdict in assessed:
        for name in verdict.checks:
            if name not in names:
                names.append(name)

    failure_rates = {
        name: wilson_interval(
            sum(1 for verdict in assessed if not verdict.checks.get(name, True)),
            len(assessed),
        )
        for name in names
    }

    return ValiditySummary(
        attempted=total,
        assessed=len(assessed),
        valid=wilson_interval(sum(1 for verdict in assessed if verdict.valid), total),
        # Worst first: the point of the breakdown is to show where the
        # failures are concentrated, and sorting by name buries that.
        failure_rates=dict(
            sorted(failure_rates.items(), key=lambda item: (-item[1].value, item[0]))
        ),
    )


# ── the headline number ───────────────────────────────────────────────────────


@dataclass(frozen=True)
class AssessedPose:
    """One pose, measured both ways. Both, or it does not count."""

    rmsd: float | None
    validity: PoseValidity | None

    @property
    def valid(self) -> bool:
        return self.validity is not None and self.validity.valid


def accurate_and_valid(
    ranked: Sequence[Sequence[AssessedPose]],
    n: int = 1,
    attempted: int | None = None,
    thresholds: tuple[float, ...] = THRESHOLDS,
) -> PoseAccuracy:
    """Success where a pose is both close enough and physically possible.

    **Accuracy and validity must hold on the same pose.** A complex whose
    rank 1 is accurate but physically impossible, and whose rank 2 is valid
    but 6 Å away, is not a hit -- there is no single pose a chemist could be
    handed. Computing the two rates separately and reporting both at 80%
    would suggest otherwise.

    So the invalid poses are removed and the engine's own ranking is kept,
    then the ordinary top-N machinery does the rest: masking rather than
    filtering means an invalid rank 1 still occupies rank 1, and a complex
    rescued only by its rank 3 pose fails top-1 exactly as it should.
    """
    masked = [[pose.rmsd if pose.valid else None for pose in poses] for poses in ranked]
    return top_n_success(masked, n, attempted=attempted, thresholds=thresholds)
