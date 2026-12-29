"""Performance measurement and aggregation (#24).

Two halves, tested differently. The measurement half runs real processes --
there is no way to check that peak RSS is the peak RSS without allocating
something and watching the number move. The aggregation half is synthetic,
because the questions it answers ("is this a mean pretending to be a typical
value?") have known answers only when the data is made up.
"""

from __future__ import annotations

import stat
import sys
from pathlib import Path

import pytest

BENCHMARKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCHMARKS))

from runner.measure import execute, perf_counters  # noqa: E402

pytest.importorskip("numpy", reason="the performance aggregates need numpy")

from performance.metrics import (  # noqa: E402
    cpu_efficiency,
    latency,
    parallel_efficiency,
    phase_latencies,
    resource_latencies,
    throughput,
)


def record(
    complex_id: str = "a",
    seed: int = 1,
    cpu: int = 1,
    engine: float | None = 1.0,
    outcome: str = "ok",
    user: float | None = 0.9,
    rss: float | None = 100_000.0,
) -> dict:
    timings = {"prepare": 0.01, "parse": 0.02}
    if engine is not None:
        timings["engine"] = engine
    resources = {}
    if user is not None:
        resources = {"cpu_user_seconds": user, "cpu_system_seconds": 0.0}
    if rss is not None:
        resources["max_rss_kb"] = rss
    return {
        "job": {"complex_id": complex_id, "seed": seed, "cpu": cpu, "exhaustiveness": 8},
        "outcome": outcome,
        "timings_seconds": timings,
        "resources": resources,
    }


class TestMeasurement:
    """rusage for the one process that was reaped, not for every child so far."""

    def script(self, tmp_path: Path, body: str) -> list[str]:
        path = tmp_path / "work.py"
        path.write_text(body)
        return [sys.executable, "-I", str(path)]

    def test_cpu_time_is_measured_not_guessed(self, tmp_path):
        command = self.script(tmp_path, "x = 0\nfor i in range(4_000_000): x += i\n")
        execution = execute(command, tmp_path, timeout=120)

        assert execution.returncode == 0
        assert execution.resources["cpu_user_seconds"] > 0.0
        # Busy work, not sleeping: the CPU time must be most of the wall time.
        assert execution.resources["cpu_user_seconds"] <= execution.wall_seconds + 0.5

    def test_sleeping_costs_wall_clock_but_not_cpu(self, tmp_path):
        """The distinction wall-clock alone cannot make."""
        command = self.script(tmp_path, "import time\ntime.sleep(0.5)\n")
        execution = execute(command, tmp_path, timeout=120)

        assert execution.wall_seconds >= 0.5
        total_cpu = (
            execution.resources["cpu_user_seconds"] + execution.resources["cpu_system_seconds"]
        )
        assert total_cpu < 0.4

    # Every page is touched, not merely allocated: `bytearray(n)` can be backed
    # by untouched zero pages, which are not resident and never reach any peak
    # RSS figure.
    ALLOCATE_220_MB = (
        "big = bytearray(220 * 1024 * 1024)\n"
        "for offset in range(0, len(big), 4096):\n"
        "    big[offset] = 1\n"
    )

    def test_peak_rss_is_the_childs_own(self, tmp_path):
        """A hungry job must not lend its memory to the next, smaller one."""
        hungry = execute(self.script(tmp_path, self.ALLOCATE_220_MB), tmp_path, timeout=120)
        small = execute(self.script(tmp_path, "pass\n"), tmp_path, timeout=120)

        assert hungry.resources["max_rss_kb"] > 180_000
        assert small.resources["max_rss_kb"] < hungry.resources["max_rss_kb"] / 2

    def test_peak_rss_does_not_inherit_the_parents(self, tmp_path):
        """The bug this measurement was rebuilt to avoid.

        `wait4`'s `ru_maxrss` for a child is floored by the parent's own peak
        RSS -- not reset by `exec`, and identical under `posix_spawn`, `fork`
        and `preexec_fn`. Measured on Linux 6.14, a parent holding 300 MB got
        318672 kB back for `/bin/true`.

        Left alone that puts a silent floor under every memory figure in the
        project, varying with whatever the runner happened to be holding.
        """
        import resource

        ballast = bytearray(300 * 1024 * 1024)
        for offset in range(0, len(ballast), 4096):
            ballast[offset] = 1
        parent_peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        assert parent_peak > 280_000, "the ballast did not become resident"

        # A bare interpreter that lives long enough to be sampled. It holds
        # a few tens of MB; anything near the parent's figure would mean the
        # parent's memory is being reported as the child's.
        command = self.script(tmp_path, "import time\ntime.sleep(0.3)\n")
        execution = execute(command, tmp_path, timeout=30)

        assert execution.returncode == 0
        assert execution.resources["max_rss_kb"] < parent_peak / 5

    def test_an_unreadable_peak_is_absent_rather_than_substituted(self, tmp_path):
        """A number wrong in one direction is worse than a missing one."""
        from runner.measure import peak_rss_kb

        assert peak_rss_kb(2**30) is None

    def test_a_process_too_short_to_sample_reports_no_peak(self, tmp_path):
        """/bin/true can be gone before the first read. That is an absent
        figure, not a guessed one, and a docking job is never this short."""
        execution = execute(["/bin/true"], tmp_path, timeout=30)
        assert execution.returncode == 0
        assert "max_rss_kb" not in execution.resources or execution.resources["max_rss_kb"] > 0

    def test_a_timeout_still_reports_what_was_consumed(self, tmp_path):
        """The row you most want a memory figure for is the one that timed out."""
        command = self.script(tmp_path, "import time\ntime.sleep(60)\n")
        execution = execute(command, tmp_path, timeout=1)

        assert execution.timed_out
        assert execution.wall_seconds < 10
        assert execution.resources["max_rss_kb"] > 0

    def test_a_signal_is_reported_negative(self, tmp_path):
        command = self.script(tmp_path, "import os, signal\nos.kill(os.getpid(), signal.SIGSEGV)\n")
        assert execute(command, tmp_path, timeout=60).returncode < 0

    def test_a_binary_that_will_not_start_is_an_outcome_not_an_exception(self, tmp_path):
        execution = execute([str(tmp_path / "nothing-here")], tmp_path, timeout=10)
        assert execution.error is not None
        assert execution.returncode is None

    def test_output_goes_to_files_beside_the_poses(self, tmp_path):
        """Also what stops a pipe filling while the parent polls for exit."""
        command = self.script(tmp_path, "print('x' * 200_000)\n")
        execution = execute(command, tmp_path, timeout=60)

        assert len(execution.stdout) >= 200_000
        assert (tmp_path / "engine.stdout").is_file()

    def test_a_shell_stub_is_measured_the_same_way(self, tmp_path):
        stub = tmp_path / "stub.sh"
        stub.write_text("#!/bin/sh\necho hello\nexit 3\n")
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)

        execution = execute([str(stub)], tmp_path, timeout=30)
        assert execution.returncode == 3
        assert execution.stdout.strip() == "hello"


class TestPerfParsing:
    def test_counters_are_read_from_perfs_csv(self, tmp_path):
        output = tmp_path / "perf.csv"
        output.write_text(
            "# started on Mon\n\n"
            "1234567,,instructions,1000000,100.00,,\n"
            "98765,,cache-misses,1000000,100.00,,\n"
        )
        assert perf_counters(output) == {"instructions": 1234567.0, "cache_misses": 98765.0}

    def test_an_uncounted_event_is_absent_not_zero(self, tmp_path):
        """Zero instructions is a claim. A missing key is the truth."""
        output = tmp_path / "perf.csv"
        output.write_text("<not counted>,,cache-misses,0,0.00,,\n")
        assert perf_counters(output) == {}

    def test_a_missing_file_is_no_counters(self, tmp_path):
        assert perf_counters(tmp_path / "absent.csv") == {}


class TestLatency:
    def test_percentiles_separate_what_a_mean_hides(self, tmp_path):
        """Two distributions, the same mean, very different runs."""
        body_heavy = latency([1.0] * 95 + [101.0] * 5)
        even = latency([6.0] * 100)
        assert body_heavy.mean == pytest.approx(even.mean)
        assert body_heavy.p50 < even.p50
        assert body_heavy.p99 > even.p99 * 10

    def test_jobs_that_produced_no_timing_are_counted(self, tmp_path):
        distribution = latency([1.0, 2.0, None, None])
        assert distribution.n == 2
        assert distribution.attempted == 4
        assert distribution.missing == 2
        assert "2 of 4 produced no value" in str(distribution)

    def test_nothing_measured_is_said_rather_than_averaged(self, tmp_path):
        assert latency([None, None]).n == 0
        assert "no measurements" in str(latency([None, None]))


class TestPhasesStaySeparate:
    def test_each_phase_gets_its_own_distribution(self):
        phases = phase_latencies([record(), record()])
        assert set(phases) == {"prepare", "engine", "parse"}
        assert phases["engine"].p50 == pytest.approx(1.0)

    def test_a_job_with_no_engine_timing_still_counts_as_an_attempt(self):
        phases = phase_latencies([record(), record(engine=None, outcome="crash")])
        assert phases["engine"].n == 1
        assert phases["engine"].attempted == 2


class TestResources:
    def test_peak_rss_is_a_distribution_not_a_single_maximum(self):
        rows = [record(rss=float(value)) for value in (100, 100, 100, 900)]
        assert resource_latencies(rows)["max_rss_kb"].p50 == pytest.approx(100)

    def test_cpu_per_wall_second_spots_a_job_that_was_waiting(self):
        working = cpu_efficiency([record(engine=1.0, user=0.95)])
        waiting = cpu_efficiency([record(engine=10.0, user=0.5)])
        assert working.p50 > 0.9
        assert waiting.p50 < 0.1


class TestParallelEfficiency:
    def test_speedup_is_paired_on_the_same_complex_and_seed(self):
        rows = [record("a", 1, cpu=1, engine=8.0), record("a", 1, cpu=4, engine=2.0)]
        scaling = parallel_efficiency(rows)[0]
        assert scaling.cpu == 4
        assert scaling.speedup.p50 == pytest.approx(4.0)
        assert scaling.efficiency.p50 == pytest.approx(1.0)

    def test_an_unpaired_core_count_contributes_nothing(self):
        """Comparing means across different complexes measures the complexes."""
        rows = [record("a", 1, cpu=1, engine=8.0), record("b", 1, cpu=4, engine=2.0)]
        assert parallel_efficiency(rows)[0].pairs == 0

    def test_imperfect_scaling_reads_as_imperfect(self):
        rows = [record("a", 1, cpu=1, engine=8.0), record("a", 1, cpu=8, engine=2.0)]
        scaling = parallel_efficiency(rows)[0]
        assert scaling.speedup.p50 == pytest.approx(4.0)
        assert scaling.efficiency.p50 == pytest.approx(0.5)

    def test_one_core_count_measures_no_scaling(self):
        assert parallel_efficiency([record(), record()]) == []

    def test_a_failed_job_is_not_timed_as_a_success(self):
        """A crash that happened to be quick is not a speed-up."""
        rows = [
            record("a", 1, cpu=1, engine=8.0),
            record("b", 1, cpu=1, engine=8.0),
            record("a", 1, cpu=4, engine=0.1, outcome="crash"),
            record("b", 1, cpu=4, engine=2.0),
        ]
        scaling = parallel_efficiency(rows)[0]
        assert scaling.pairs == 1
        assert scaling.speedup.p50 == pytest.approx(4.0)


class TestThroughput:
    def test_the_denominator_is_attempts_not_successes(self):
        """An engine costed only on the complexes it survived looks cheap."""
        rows = [record(engine=3600.0, user=3600.0) for _ in range(2)]
        rows.append(record(engine=1.0, user=1.0, outcome="crash"))

        measured = throughput(rows)
        assert measured.attempted == 3
        assert measured.successful == 2
        assert measured.cpu_hours == pytest.approx(2.0 + 1 / 3600)
        assert measured.cpu_hours_per_1000 == pytest.approx(1000 * (2.0 + 1 / 3600) / 3)

    def test_money_needs_a_rate_and_has_no_default(self):
        measured = throughput([record(engine=3600.0, user=3600.0)])
        assert measured.money_per_1000(0.05) == pytest.approx(measured.cpu_hours_per_1000 * 0.05)
        assert not hasattr(measured, "default_rate")
