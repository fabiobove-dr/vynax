"""Tests for the dataset registry.

Nothing here reaches the network. Datasets are fetched by a deliberate act,
never as a side effect of a test, and a suite that downloaded things would
make that claim false the first time it ran in CI.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

BENCHMARKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCHMARKS))

from datasets import registry  # noqa: E402
from datasets.fetch import fetch  # noqa: E402
from datasets.registry import (  # noqa: E402
    CommercialUse,
    Split,
    VerifyStatus,
    require_usable,
)

REAL_REGISTRY = BENCHMARKS / "datasets" / "registry.yaml"


def make_registry(tmp_path: Path, **overrides) -> Path:
    entry = {
        "title": "Test set",
        "purpose": "testing",
        "citation": "nobody",
        "source": {"kind": "direct", "url": "https://example.invalid", "archive": "d.tar.gz"},
        "version": "1",
        "sha256": None,
        "licence": "CC-BY-4.0",
        "commercial_use": "permitted",
        "licence_reviewed": "2026-01-01",
        "split": "development",
    }
    entry.update(overrides)
    path = tmp_path / "registry.yaml"
    path.write_text(yaml.safe_dump({"schema_version": 1, "datasets": {"d": entry}}))
    return path


@pytest.fixture
def isolated_data_root(tmp_path, monkeypatch):
    """Point the registry's data directory at a temporary one."""
    root = tmp_path / "data"
    monkeypatch.setattr(registry, "DATA_ROOT", root)
    return root


class TestTheRealRegistry:
    """The registry that ships, checked for the properties that matter."""

    def test_it_parses(self):
        assert registry.load(REAL_REGISTRY)

    def test_no_dataset_content_is_committed(self):
        """The repository holds the registry, not the data."""
        data = BENCHMARKS / "data"
        assert not data.exists() or not any(data.rglob("*.tar.gz"))

    def test_every_dataset_records_how_to_obtain_it(self):
        for name, dataset in registry.load(REAL_REGISTRY).items():
            assert dataset.source.get("url"), f"{name} has no source URL"

    def test_every_dataset_has_a_split(self):
        for dataset in registry.load(REAL_REGISTRY).values():
            assert isinstance(dataset.split, Split)

    def test_a_reviewed_licence_carries_its_evidence(self):
        """A review with no evidence is an assertion, not a review."""
        for name, dataset in registry.load(REAL_REGISTRY).items():
            if dataset.licence_reviewed:
                assert dataset.licence_evidence, f"{name} claims a review with no evidence"

    def test_an_unreviewed_licence_is_marked_unreviewed(self):
        for name, dataset in registry.load(REAL_REGISTRY).items():
            if not dataset.licence_reviewed:
                assert dataset.commercial_use is CommercialUse.UNREVIEWED, name

    def test_casf_is_holdout(self):
        """CASF-2016 is what the field reports on; using it to develop
        against would destroy its value as evidence."""
        assert registry.load(REAL_REGISTRY)["casf-2016"].split is Split.HOLDOUT

    def test_the_pdbbind_overlap_is_recorded(self):
        overlaps = registry.known_overlaps(REAL_REGISTRY)
        pairs = [set(o["between"]) for o in overlaps]
        assert {"casf-2016", "pdbbind"} in pairs


class TestVerification:
    def test_an_absent_archive_is_absent(self, tmp_path, isolated_data_root):
        dataset = registry.load(make_registry(tmp_path))["d"]
        assert dataset.verify()[0] is VerifyStatus.ABSENT

    def test_a_present_archive_with_no_recorded_checksum_FAILS(self, tmp_path, isolated_data_root):
        """The rule the whole registry rests on.

        A null checksum means nobody verified this archive. It must not mean
        "any archive will do": a result from a file nobody can identify is not
        reproducible, and silently accepting it makes the registry decorative.
        """
        dataset = registry.load(make_registry(tmp_path))["d"]
        dataset.archive_path.parent.mkdir(parents=True)
        dataset.archive_path.write_bytes(b"whatever")

        status, detail = dataset.verify()
        assert status is VerifyStatus.NO_RECORDED_CHECKSUM
        assert "record-checksum" in detail

    def test_a_wrong_checksum_fails(self, tmp_path, isolated_data_root):
        dataset = registry.load(make_registry(tmp_path, sha256="0" * 64))["d"]
        dataset.archive_path.parent.mkdir(parents=True)
        dataset.archive_path.write_bytes(b"whatever")
        assert dataset.verify()[0] is VerifyStatus.CHECKSUM_MISMATCH

    def test_a_matching_checksum_passes(self, tmp_path, isolated_data_root):
        import hashlib

        payload = b"the right archive"
        digest = hashlib.sha256(payload).hexdigest()
        dataset = registry.load(make_registry(tmp_path, sha256=digest))["d"]
        dataset.archive_path.parent.mkdir(parents=True)
        dataset.archive_path.write_bytes(payload)
        assert dataset.verify()[0] is VerifyStatus.OK


class TestUsability:
    def test_an_unverified_dataset_cannot_be_used(self, tmp_path, isolated_data_root):
        dataset = registry.load(make_registry(tmp_path))["d"]
        with pytest.raises(SystemExit, match="not usable"):
            require_usable(dataset)

    def test_the_holdout_split_is_awkward_to_use_by_accident(self, tmp_path, isolated_data_root):
        """Touching holdout during development invalidates the result
        permanently, so it takes an explicit, recorded flag."""
        import hashlib

        payload = b"held out"
        dataset = registry.load(
            make_registry(tmp_path, split="holdout", sha256=hashlib.sha256(payload).hexdigest())
        )["d"]
        dataset.archive_path.parent.mkdir(parents=True)
        dataset.archive_path.write_bytes(payload)

        with pytest.raises(SystemExit, match="HOLDOUT"):
            require_usable(dataset)

        require_usable(dataset, allow_holdout=True)  # explicit, and recorded


class TestFetchGuards:
    """Guards that fire before any network access."""

    def test_an_unreviewed_licence_blocks_fetching(self, tmp_path, isolated_data_root):
        dataset = registry.load(make_registry(tmp_path, commercial_use="unreviewed"))["d"]
        with pytest.raises(SystemExit, match="no licence review"):
            fetch(dataset)

    def test_acknowledging_lets_it_through_the_licence_guard(self, tmp_path, isolated_data_root):
        dataset = registry.load(make_registry(tmp_path, commercial_use="unreviewed"))["d"]
        # Gets past the licence guard; fails at the network, which is where a
        # test must stop. The point is which guard it reaches, not the fetch.
        with pytest.raises(SystemExit, match="could not fetch"):
            fetch(dataset, acknowledge_unreviewed=True)

    def test_a_dataset_behind_an_agreement_is_never_fetched(self, tmp_path, isolated_data_root):
        """Scraping around an agreement is a licensing incident dressed up
        as convenience."""
        dataset = registry.load(
            make_registry(
                tmp_path,
                source={
                    "kind": "agreement_required",
                    "url": "https://example.invalid",
                    "instructions": "Accept the agreement.",
                },
            )
        )["d"]
        with pytest.raises(SystemExit, match="cannot be fetched automatically"):
            fetch(dataset)

    def test_prohibited_commercial_use_blocks_fetching(self, tmp_path, isolated_data_root):
        dataset = registry.load(make_registry(tmp_path, commercial_use="prohibited"))["d"]
        with pytest.raises(SystemExit, match="does not permit commercial use"):
            fetch(dataset)
