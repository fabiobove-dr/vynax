"""What the engine cost, aggregated. Percentiles, not means.

The mean docking time is close to meaningless. Docking time distributions have
a long right tail -- most complexes finish quickly and a few take many times
longer -- so the mean sits between the two populations and describes neither.
A change that halves the tail and leaves the body alone barely moves it; a
change that adds a fixed cost to every job moves it a lot. Both are reported
here as p50 and p99, where they look as different as they are.

Four things this module refuses to do
─────────────────────────────────────

**Report a total as a speed-up.** Timings stay separated by phase, because a
2x speed-up in docking paid for by doubling map generation is not a speed-up,
and a single number is exactly what hides that.

**Average away a failure.** A job that crashed or timed out produced no
timing, and dropping it silently flatters whichever engine fails on the slow
complexes. Every aggregate here carries the attempt count alongside the
measured count.

**Compare parallel efficiency across different complexes.** Speed-up is
computed per complex and per seed against that same complex's own one-core
time. Comparing the mean at eight cores against the mean at one measures which
complexes happened to run in each group.

**Invent a price.** `cost_per_1000` reports CPU-hours and wall-clock hours per
thousand ligands. Turning that into money needs a rate somebody is actually
paying, so the rate is an argument with no default rather than a plausible
cloud price baked into the project's own numbers.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import numpy as np

#: Percentiles reported for every latency distribution. p50 is the typical
#: complex, p99 is the one that decides how long the whole run takes.
PERCENTILES = (50, 95, 99)


@dataclass(frozen=True)
class Latency:
    """A distribution, described by its order statistics.

    `attempted` is not `n`. The difference is the jobs that produced no timing
    at all, and it is reported rather than left to be inferred from a smaller
    sample than expected.
    """

    attempted: int
    n: int
    p50: float
    p95: float
    p99: float
    mean: float
    total: float
    #: Printed after every figure. Not cosmetic: a peak RSS of "25240.000s"
    #: is a number nobody can check, and a column whose unit is guessed from
    #: its name by each reader is one that will eventually be read wrong.
    unit: str = "s"

    @property
    def missing(self) -> int:
        return self.attempted - self.n

    def __str__(self) -> str:
        if not self.n:
            return f"no measurements from {self.attempted} attempt(s)"
        tail = f"  ({self.missing} of {self.attempted} produced no value)" if self.missing else ""
        return (
            f"p50 {self.p50:.3f}{self.unit}  p95 {self.p95:.3f}{self.unit}  "
            f"p99 {self.p99:.3f}{self.unit}  (mean {self.mean:.3f}{self.unit}, n={self.n}){tail}"
        )


def latency(
    values: Iterable[float | None],
    attempted: int | None = None,
    unit: str = "s",
) -> Latency:
    """Order statistics over whatever was measured, counting what was not."""
    given = list(values)
    measured = [float(v) for v in given if v is not None and not math.isnan(float(v))]
    # The default denominator is everything handed in, Nones included. Taking
    # it from the measurements instead would make every rate here agree with
    # itself and disagree with the run.
    total_attempts = attempted if attempted is not None else len(given)

    if not measured:
        nan = float("nan")
        return Latency(total_attempts, 0, nan, nan, nan, nan, 0.0, unit)

    array = np.asarray(measured, dtype=float)
    p50, p95, p99 = (float(np.percentile(array, q)) for q in PERCENTILES)
    return Latency(
        attempted=max(total_attempts, len(measured)),
        n=len(measured),
        p50=p50,
        p95=p95,
        p99=p99,
        mean=float(array.mean()),
        total=float(array.sum()),
        unit=unit,
    )


# ── reading a run ─────────────────────────────────────────────────────────────


def _number(record: Mapping, section: str, key: str) -> float | None:
    value = (record.get(section) or {}).get(key)
    return None if value is None else float(value)


def phase_latencies(records: Iterable[Mapping]) -> dict[str, Latency]:
    """One distribution per phase the runner can actually observe.

    Separated rather than summed. `prepare`, `engine` and `parse` are the
    runner's own wall clock around each step; the engine does not timestamp
    its internal phases, so map generation and search are not split here and
    are not pretended to be.
    """
    rows = list(records)
    by_phase: dict[str, list[float | None]] = {}
    for record in rows:
        for phase in ("prepare", "engine", "parse"):
            by_phase.setdefault(phase, []).append(_number(record, "timings_seconds", phase))
    return {phase: latency(values, attempted=len(rows)) for phase, values in by_phase.items()}


def _unit_of(key: str) -> str:
    """Seconds, kibibytes, or a bare count. Taken from the field name, which
    is why the field names carry their units."""
    if key.endswith("_seconds"):
        return "s"
    if key.endswith("_kb"):
        return " KiB"
    return ""


def resource_latencies(records: Iterable[Mapping]) -> dict[str, Latency]:
    """CPU time, peak RSS and the counters, over the same attempts.

    Peak RSS is reported as a distribution and not as a single maximum. The
    maximum is one complex, usually the largest ligand in the set; the p99 is
    what a machine running the whole set has to be able to hold.
    """
    rows = list(records)
    keys: list[str] = []
    for record in rows:
        for key in record.get("resources") or {}:
            if key not in keys:
                keys.append(key)

    return {
        key: latency(
            [_number(record, "resources", key) for record in rows],
            attempted=len(rows),
            unit=_unit_of(key),
        )
        for key in sorted(keys)
    }


def cpu_efficiency(records: Iterable[Mapping]) -> Latency:
    """CPU seconds consumed per wall-clock second, per job.

    At `--cpu 1` this should sit just under 1.0. Much below it means the
    engine spent its wall-clock time waiting rather than working, and the
    timing is a measurement of the machine.
    """
    ratios: list[float | None] = []
    rows = list(records)
    for record in rows:
        wall = _number(record, "timings_seconds", "engine")
        user = _number(record, "resources", "cpu_user_seconds")
        system = _number(record, "resources", "cpu_system_seconds")
        if wall and user is not None and system is not None:
            ratios.append((user + system) / wall)
        else:
            ratios.append(None)
    return latency(ratios, attempted=len(rows), unit="")


# ── parallel scaling ──────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Scaling:
    """Speed-up and efficiency at one core count, paired by complex and seed."""

    cpu: int
    baseline_cpu: int
    pairs: int
    speedup: Latency
    efficiency: Latency

    def __str__(self) -> str:
        if not self.pairs:
            return f"{self.cpu:3d} cores  nothing paired against {self.baseline_cpu} core(s)"
        ideal = self.cpu / self.baseline_cpu
        return (
            f"{self.cpu:3d} cores  speed-up {self.speedup.p50:5.2f}x of {ideal:5.2f}x ideal  "
            f"efficiency {100 * self.efficiency.p50:5.1f}%  (n={self.pairs})"
        )


def parallel_efficiency(records: Iterable[Mapping]) -> list[Scaling]:
    """Speed-up at each core count, against the same work at the fewest cores.

    Paired on (complex, seed, exhaustiveness), because docking time varies far
    more between complexes than between core counts: comparing the mean at
    eight cores with the mean at one measures which complexes landed in each
    group, not what threading bought.

    Vina is deterministic across thread counts, so the paired runs must
    produce identical poses. That is what makes this purely a timing
    comparison -- and if it ever stops being true, that is a bug in the
    engine, not a trade-off, and `make check-determinism` is where it surfaces.
    """
    times: dict[int, dict[tuple, float]] = {}
    for record in records:
        job = record.get("job") or {}
        if record.get("outcome") != "ok":
            continue
        wall = _number(record, "timings_seconds", "engine")
        cpu = job.get("cpu")
        if wall is None or cpu is None:
            continue
        key = (job.get("complex_id"), job.get("seed"), job.get("exhaustiveness"))
        times.setdefault(int(cpu), {})[key] = wall

    if len(times) < 2:
        return []

    baseline_cpu = min(times)
    baseline = times[baseline_cpu]

    scalings = []
    for cpu in sorted(times):
        if cpu == baseline_cpu:
            continue
        shared = sorted(set(baseline) & set(times[cpu]))
        speedups = [baseline[key] / times[cpu][key] for key in shared if times[cpu][key] > 0]
        scalings.append(
            Scaling(
                cpu=cpu,
                baseline_cpu=baseline_cpu,
                pairs=len(speedups),
                speedup=latency(speedups, attempted=len(shared), unit="x"),
                efficiency=latency(
                    [value / (cpu / baseline_cpu) for value in speedups],
                    attempted=len(shared),
                    unit="",
                ),
            )
        )
    return scalings


# ── throughput ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Throughput:
    """What a thousand ligands cost, in the units that survive a hardware change."""

    attempted: int
    successful: int
    wall_hours: float
    cpu_hours: float

    @property
    def wall_hours_per_1000(self) -> float:
        return 1000 * self.wall_hours / self.attempted if self.attempted else float("nan")

    @property
    def cpu_hours_per_1000(self) -> float:
        return 1000 * self.cpu_hours / self.attempted if self.attempted else float("nan")

    def money_per_1000(self, rate_per_cpu_hour: float) -> float:
        """Cost at a rate somebody is actually paying.

        There is no default. A plausible cloud price baked in here would end
        up quoted as though it were measured, and the one number in a
        benchmark that must never be invented is the one with a currency
        symbol in front of it.
        """
        return self.cpu_hours_per_1000 * rate_per_cpu_hour

    def __str__(self) -> str:
        return (
            f"attempted  {self.attempted}\n"
            f"successful {self.successful}\n"
            f"wall       {self.wall_hours_per_1000:.3f} h per 1000 ligands\n"
            f"cpu        {self.cpu_hours_per_1000:.3f} CPU-h per 1000 ligands"
        )


def throughput(records: Iterable[Mapping]) -> Throughput:
    """Cost per thousand ligands, over attempts rather than successes.

    The denominator is every ligand the run was given, including the ones it
    failed on. An engine that crashes quickly on the hard third of a set and
    is costed only on the rest looks cheap for the wrong reason.
    """
    rows = list(records)
    wall = cpu = 0.0
    successful = 0
    for record in rows:
        wall += _number(record, "timings_seconds", "engine") or 0.0
        user = _number(record, "resources", "cpu_user_seconds") or 0.0
        system = _number(record, "resources", "cpu_system_seconds") or 0.0
        cpu += user + system
        successful += record.get("outcome") == "ok"

    return Throughput(
        attempted=len(rows),
        successful=successful,
        wall_hours=wall / 3600,
        cpu_hours=cpu / 3600,
    )
