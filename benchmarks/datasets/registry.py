"""The dataset registry: provenance, licence status and checksum verification.

Vynax redistributes no dataset. This module reads the registry, verifies what
is on disk against it, and refuses to let a benchmark use a dataset that
cannot be identified.

The rule that shapes everything here: **an unverified dataset fails.** A null
checksum means nobody has verified that archive, not that any archive will do.
Treating "unknown" as "fine" is how a benchmark ends up reporting results from
a file nobody can identify.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

import yaml

BENCHMARKS = Path(__file__).resolve().parents[1]
REGISTRY_PATH = Path(__file__).resolve().parent / "registry.yaml"

# Where fetched datasets live. Never committed: the repository holds the
# registry, not the data.
DATA_ROOT = BENCHMARKS / "data"


class Split(str, Enum):
    """The integrity mechanism of the whole project.

    Tune on development, select on validation, report on holdout. Touching the
    holdout set during development invalidates the result permanently, and no
    amount of good faith repairs it afterwards.
    """

    REGRESSION = "regression"
    DEVELOPMENT = "development"
    VALIDATION = "validation"
    HOLDOUT = "holdout"


class CommercialUse(str, Enum):
    PERMITTED = "permitted"
    REQUIRES_AGREEMENT = "requires_agreement"
    UNREVIEWED = "unreviewed"
    PROHIBITED = "prohibited"
    #: Somebody looked and found no licence at all. Worse than UNREVIEWED,
    #: not better: the question has been asked and has no answer, so nobody
    #: can later discover a permission that was simply overlooked.
    UNCLEAR = "unclear"


class VerifyStatus(str, Enum):
    OK = "ok"
    ABSENT = "absent"  # not fetched
    NO_RECORDED_CHECKSUM = "no_recorded_checksum"
    CHECKSUM_MISMATCH = "checksum_mismatch"


@dataclass
class Dataset:
    name: str
    title: str
    purpose: str
    citation: str
    source: dict[str, Any]
    version: str | None
    sha256: str | None
    licence: str | None
    commercial_use: CommercialUse
    licence_reviewed: str | None
    licence_evidence: str | None
    split: Split
    notes: str | None
    doi: str | None = None

    @property
    def archive_path(self) -> Path:
        archive = self.source.get("archive") or f"{self.name}.tar.gz"
        return DATA_ROOT / self.name / archive

    @property
    def needs_manual_retrieval(self) -> bool:
        return self.source.get("kind") in {"agreement_required", "registration_required"}

    def verify(self) -> tuple[VerifyStatus, str]:
        if not self.archive_path.is_file():
            return VerifyStatus.ABSENT, f"not fetched: {self.archive_path}"

        actual = sha256_of(self.archive_path)

        if self.sha256 is None:
            # Present but unidentified. This is a FAILURE, deliberately: an
            # archive nobody has verified cannot support a reproducible claim,
            # and silently accepting it would make the registry decorative.
            return (
                VerifyStatus.NO_RECORDED_CHECKSUM,
                f"present but no checksum is recorded. Its hash is {actual}. "
                f"If this is the right archive, record it with "
                f"'vynax-bench dataset record-checksum {self.name}' and say in "
                f"the pull request where it came from.",
            )

        if actual != self.sha256:
            return (
                VerifyStatus.CHECKSUM_MISMATCH,
                f"expected {self.sha256}\n     got {actual}",
            )

        return VerifyStatus.OK, actual


def sha256_of(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def load(path: Path = REGISTRY_PATH) -> dict[str, Dataset]:
    raw = yaml.safe_load(path.read_text())
    found: dict[str, Dataset] = {}
    for name, entry in raw["datasets"].items():
        found[name] = Dataset(
            name=name,
            title=entry["title"],
            purpose=entry.get("purpose", ""),
            citation=entry.get("citation", ""),
            doi=entry.get("doi"),
            source=entry.get("source", {}),
            version=entry.get("version"),
            sha256=entry.get("sha256"),
            licence=entry.get("licence"),
            commercial_use=CommercialUse(entry["commercial_use"]),
            licence_reviewed=entry.get("licence_reviewed"),
            licence_evidence=entry.get("licence_evidence"),
            split=Split(entry["split"]),
            notes=entry.get("notes"),
        )
    return found


def known_overlaps(path: Path = REGISTRY_PATH) -> list[dict[str, Any]]:
    return yaml.safe_load(path.read_text()).get("known_overlaps", [])


def require_usable(dataset: Dataset, allow_holdout: bool = False) -> None:
    """Raise unless this dataset may be used for a benchmark right now.

    Called before any run that reads a dataset. The checks are deliberately
    obstructive: each one guards a mistake that cannot be undone after the
    fact.
    """
    status, detail = dataset.verify()
    if status is not VerifyStatus.OK:
        raise SystemExit(f"dataset '{dataset.name}' is not usable: {detail}")

    if dataset.split is Split.HOLDOUT and not allow_holdout:
        raise SystemExit(
            f"'{dataset.name}' is in the HOLDOUT split.\n\n"
            f"Tune on development, select on validation, report on holdout.\n"
            f"Touching the holdout set during development invalidates the\n"
            f"result permanently, and no amount of good faith repairs it.\n\n"
            f"If this really is a final evaluation, pass\n"
            f"  --i-am-reporting-final-results\n"
            f"which is recorded in the run manifest."
        )
