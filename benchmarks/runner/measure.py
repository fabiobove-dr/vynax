"""Run one process and measure what it actually cost.

`subprocess.run` is the wrong tool for a benchmark. It reports the exit code
and nothing else, so a runner built on it can only ever time the engine with a
stopwatch -- and wall-clock alone cannot tell a docking run that got slower
from one that was descheduled, nor a 2x speed-up from a 2x speed-up that
doubled peak memory.

So the process is launched and reaped by hand, which is the only way to get
`rusage` for *that* child:

  `resource.getrusage(RUSAGE_CHILDREN)` is cumulative across every child ever
  reaped, so differencing it gives correct CPU time and a **wrong** peak RSS:
  `ru_maxrss` there is a maximum, not a sum, so after job 40 it reports the
  largest of jobs 1-40. A job that used less than some earlier job would be
  recorded as having used that earlier job's memory.

  Polling `/proc/<pid>/status` for `VmHWM` races the exit and misses peaks
  between samples.

`os.wait4` has neither problem: it returns the rusage of the one process it
reaps. The cost is that the timeout has to be hand-rolled, which is the loop
below.

Output goes to files rather than pipes. That removes the deadlock that
`Popen` + pipes + a polling loop would otherwise invite when an engine writes
more than a pipe buffer, and it leaves the engine's own log on disk beside the
poses, where somebody investigating a strange number can read it.

**Perturbation.** The poll runs every 10 ms, so a measured wall-clock time may
overshoot by up to that, and the timeout may fire up to 10 ms late. Nothing
else is added to the engine's path: no tracing, no preloaded library, no
instrumentation inside the process. `perf` is the exception and is off by
default for exactly that reason.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

#: How often the parent checks whether the child has exited. The measured
#: wall-clock time and the timeout both inherit this as their resolution.
POLL_SECONDS = 0.01

#: `ru_maxrss` is KiB on Linux and bytes on macOS. Recorded in KiB either way,
#: because a benchmark whose memory column changes unit with the host is worse
#: than one with no memory column.
_RSS_DIVISOR = 1024 if sys.platform == "darwin" else 1


@dataclass
class Execution:
    """What one process did, and what it cost to do it."""

    returncode: int | None
    stdout: str
    stderr: str
    wall_seconds: float
    resources: dict[str, float] = field(default_factory=dict)
    timed_out: bool = False
    error: str | None = None


def _resources(usage) -> dict[str, float]:
    """The fields of rusage worth keeping, named so they need no manual.

    The context switch counts are here because they are what distinguishes a
    slow engine from a busy machine. A run whose involuntary switches climbed
    was competing for the CPU, and its wall-clock time is a measurement of the
    machine rather than of the code.
    """
    return {
        "cpu_user_seconds": round(usage.ru_utime, 4),
        "cpu_system_seconds": round(usage.ru_stime, 4),
        "max_rss_kb": float(usage.ru_maxrss) / _RSS_DIVISOR,
        "minor_faults": float(usage.ru_minflt),
        "major_faults": float(usage.ru_majflt),
        "voluntary_switches": float(usage.ru_nvcsw),
        "involuntary_switches": float(usage.ru_nivcsw),
    }


def _returncode(status: int) -> int:
    """A signal is reported negative, matching subprocess's convention."""
    if os.WIFSIGNALED(status):
        return -os.WTERMSIG(status)
    return os.WEXITSTATUS(status)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def execute(command: list[str], workdir: Path, timeout: int) -> Execution:
    """Run `command`, wait for it, and report what it cost.

    Never raises for anything the command does: a crash, a timeout and a
    binary that will not start are all outcomes to record, and a benchmark
    that stops on the first of them measures only the easy complexes.
    """
    stdout_path, stderr_path = workdir / "engine.stdout", workdir / "engine.stderr"
    started = time.perf_counter()

    try:
        with stdout_path.open("wb") as out, stderr_path.open("wb") as err:
            process = subprocess.Popen(command, stdout=out, stderr=err)
    except OSError as error:
        return Execution(None, "", "", round(time.perf_counter() - started, 4), error=str(error))

    timed_out = False
    deadline = started + timeout
    while True:
        pid, status, usage = os.wait4(process.pid, os.WNOHANG)
        if pid:
            break
        if time.perf_counter() > deadline:
            process.kill()
            # Reaped blocking: the rusage of a killed engine is still the
            # truth about what it consumed before the budget ran out, and a
            # timeout with no memory figure is the row you most want one for.
            _, status, usage = os.wait4(process.pid, 0)
            timed_out = True
            break
        time.sleep(POLL_SECONDS)

    wall = round(time.perf_counter() - started, 4)
    # Popen never saw the exit, and warns at collection if it believes the
    # child is still running. Telling it what happened is cheaper than
    # suppressing the warning.
    process.returncode = _returncode(status)

    return Execution(
        returncode=process.returncode,
        stdout=_read(stdout_path),
        stderr=_read(stderr_path),
        wall_seconds=wall,
        resources=_resources(usage),
        timed_out=timed_out,
    )


# ── hardware counters ─────────────────────────────────────────────────────────

#: Counters worth the trouble. Cache misses and instructions are what turn a
#: wall-clock regression into an explanation; the rest of perf's catalogue can
#: wait until something needs it.
PERF_EVENTS = ("instructions", "cycles", "cache-references", "cache-misses")


def perf_available() -> str | None:
    """Why `perf stat` cannot be used here, or None if it can.

    Checked by running it, not by looking for the binary. `perf` is present
    and unusable in most containers -- `perf_event_paranoid` denies the
    counters -- and a benchmark that discovered that per job would record a
    thousand identical failures instead of one sentence.
    """
    if shutil.which("perf") is None:
        return "perf is not installed"
    try:
        probe = subprocess.run(
            ["perf", "stat", "-x,", "-e", "instructions", "true"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return f"perf could not be run ({error})"

    if "not supported" in probe.stderr or "not permitted" in probe.stderr:
        return "perf counters are not permitted here (perf_event_paranoid)"
    if "instructions" not in probe.stderr:
        return "perf produced no counters"
    return None


def perf_wrap(command: list[str], output: Path) -> list[str]:
    """`command`, measured by perf, with the counters written to `output`."""
    return [
        "perf",
        "stat",
        "-x,",
        "-o",
        str(output),
        "-e",
        ",".join(PERF_EVENTS),
        "--",
        *command,
    ]


def perf_counters(output: Path) -> dict[str, float]:
    """Read back what perf recorded, skipping anything it could not count.

    A counter perf reports as `<not counted>` or `<not supported>` is left out
    rather than recorded as zero. Zero instructions is a claim; a missing key
    is the truth.
    """
    counters: dict[str, float] = {}
    for line in _read(output).splitlines():
        if line.startswith("#") or not line.strip():
            continue
        fields = line.split(",")
        if len(fields) < 3:
            continue
        value, event = fields[0].strip(), fields[2].strip()
        if event in PERF_EVENTS:
            try:
                counters[event.replace("-", "_")] = float(value)
            except ValueError:
                continue
    return counters
