"""Experiment configurations: versioned YAML, validated before anything runs.

Versioned because a result is attributable only if the configuration that
produced it is. "We ran Astex" means nothing six months later; "we ran
astex-redock v1 with these seeds" can be checked.

Validation happens up front, on purpose. A CASF-2016 run is hours long, and
discovering a typo in the box definition at the end of it wastes the hours and
the electricity.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from runner.adapter import Job


def _cpu_counts(raw: Any, path: Path) -> list[int]:
    """`cpu:` is one core count or a list of them.

    A list is how parallel efficiency gets measured at all: the same complex
    at the same seed, docked at one core and at eight, is the only honest
    speed-up figure. Vina is deterministic across thread counts, so the two
    runs must produce identical poses -- which makes the comparison a timing
    measurement and nothing else.

    One integer stays legal, and means the same as before.
    """
    counts = raw if isinstance(raw, list) else [raw]
    if not counts:
        raise SystemExit(f"{path}: 'cpu' is empty")
    try:
        parsed = [int(value) for value in counts]
    except (TypeError, ValueError) as error:
        raise SystemExit(f"{path}: 'cpu' must be an integer or a list of integers") from error
    if any(value < 1 for value in parsed):
        raise SystemExit(f"{path}: 'cpu' must be at least 1")
    return parsed


@dataclass
class ComplexSpec:
    complex_id: str
    receptor: Path
    ligand: Path
    center: tuple[float, float, float]
    size: tuple[float, float, float]


@dataclass
class Experiment:
    name: str
    version: int
    description: str
    dataset: str
    dataset_version: str
    seeds: list[int]
    exhaustiveness: int
    cpus: list[int]
    timeout_seconds: int
    complexes: list[ComplexSpec] = field(default_factory=list)
    source_path: Path | None = None
    #: Shuffle the job order deterministically from this seed.
    #:
    #: The fixed order runs every repetition of a condition together: a
    #: complex's seeds are adjacent, and each seed's thread counts are
    #: adjacent within them. Any drift over the run -- the machine warming
    #: up, another process arriving, thermal throttling -- is therefore
    #: charged to whichever complexes and settings happened to run late,
    #: rather than spread across all of them. In a long timing campaign that
    #: turns a property of the machine into an apparent property of an
    #: engine or a setting.
    #:
    #: Interleaving spreads each condition across the whole run so drift
    #: becomes noise in every condition instead of a bias in one. It stays
    #: reproducible because the shuffle is seeded and the seed is recorded in
    #: the manifest: a run that reorders between invocations cannot be
    #: compared with itself.
    #:
    #: Off by default: it changes the order of existing experiments, and a
    #: configuration should say when its numbers are timings.
    order_seed: int | None = None

    @classmethod
    def load(cls, path: Path, repo_root: Path) -> Experiment:
        raw = yaml.safe_load(path.read_text())
        missing = [
            key
            for key in ("name", "version", "dataset", "dataset_version", "seeds", "complexes")
            if key not in raw
        ]
        if missing:
            raise SystemExit(f"{path}: missing required key(s): {', '.join(missing)}")

        if not raw["seeds"]:
            raise SystemExit(
                f"{path}: 'seeds' is empty. Every run sets its seed explicitly; "
                f"a run without one is not reproducible and is not a measurement."
            )

        complexes = []
        for index, entry in enumerate(raw["complexes"]):
            for key in ("id", "receptor", "ligand", "center", "size"):
                if key not in entry:
                    raise SystemExit(f"{path}: complexes[{index}] is missing '{key}'")
            if len(entry["center"]) != 3 or len(entry["size"]) != 3:
                raise SystemExit(
                    f"{path}: complexes[{index}] '{entry['id']}' needs three "
                    f"numbers for both center and size"
                )
            complexes.append(
                ComplexSpec(
                    complex_id=entry["id"],
                    receptor=(repo_root / entry["receptor"]).resolve(),
                    ligand=(repo_root / entry["ligand"]).resolve(),
                    center=tuple(float(v) for v in entry["center"]),
                    size=tuple(float(v) for v in entry["size"]),
                )
            )

        return cls(
            name=raw["name"],
            version=int(raw["version"]),
            description=raw.get("description", ""),
            dataset=raw["dataset"],
            dataset_version=str(raw["dataset_version"]),
            seeds=[int(s) for s in raw["seeds"]],
            order_seed=(None if raw.get("order_seed") is None else int(raw["order_seed"])),
            exhaustiveness=int(raw.get("exhaustiveness", 8)),
            cpus=_cpu_counts(raw.get("cpu", 1), path),
            timeout_seconds=int(raw.get("timeout_seconds", 3600)),
            complexes=complexes,
            source_path=path,
        )

    def jobs(self) -> list[Job]:
        """Every (complex, seed, cpu count) triple, in a reproducible order.

        Fixed because the order must not depend on dictionary iteration or on
        the filesystem: a run that reorders between invocations cannot be
        compared with itself.

        With `order_seed` set the order is shuffled instead -- still
        reproducibly, from that seed -- so that drift over a long run does not
        land on one condition. See `order_seed`.
        """
        found = []
        for spec in self.complexes:
            for seed in self.seeds:
                for cpu in self.cpus:
                    found.append(
                        Job(
                            complex_id=spec.complex_id,
                            receptor=spec.receptor,
                            ligand=spec.ligand,
                            center=spec.center,
                            size=spec.size,
                            seed=seed,
                            exhaustiveness=self.exhaustiveness,
                            cpu=cpu,
                        )
                    )

        if self.order_seed is not None:
            # Seeded, so the order is recorded rather than arbitrary. Random
            # is used directly rather than shuffling in place with the global
            # generator, which other code could have reseeded.
            random.Random(self.order_seed).shuffle(found)
        return found

    def missing_inputs(self) -> list[str]:
        absent = []
        for spec in self.complexes:
            for path in (spec.receptor, spec.ligand):
                if not path.is_file():
                    absent.append(f"{spec.complex_id}: {path}")
        return absent

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "dataset": self.dataset,
            "dataset_version": self.dataset_version,
            "seeds": self.seeds,
            "order_seed": self.order_seed,
            "exhaustiveness": self.exhaustiveness,
            "cpu": self.cpus,
            "timeout_seconds": self.timeout_seconds,
            "complex_count": len(self.complexes),
            "source": str(self.source_path) if self.source_path else None,
        }
