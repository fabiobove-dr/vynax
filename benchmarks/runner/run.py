"""Execute an experiment: the loop, the limits, and the recording.

Three rules this loop exists to enforce, each of which a human running docking
by hand gets wrong under deadline:

  1. Every failure is recorded, with its cause and its distinct outcome.
  2. Nothing is ever silently retried. A retry hides a determinism bug, and
     determinism is the precondition for every other claim this project makes.
  3. Timings are separated into the phases the runner can actually observe,
     from the first run. Retrofitting them later means re-running everything.
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from runner.adapter import Adapter, Job, Outcome, Result
from runner.results import ResultStore


def run_job(adapter: Adapter, job: Job, workdir: Path, timeout: int) -> tuple[Result, dict]:
    timings: dict[str, float] = {}

    if not job.receptor.is_file() or not job.ligand.is_file():
        absent = [str(p) for p in (job.receptor, job.ligand) if not p.is_file()]
        return (
            Result(outcome=Outcome.MISSING_INPUT, detail=f"missing: {', '.join(absent)}"),
            timings,
        )

    started = time.perf_counter()
    adapter.prepare(job, workdir)
    timings["prepare"] = round(time.perf_counter() - started, 4)

    command = adapter.command(job, workdir)

    started = time.perf_counter()
    try:
        completed = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired:
        timings["engine"] = round(time.perf_counter() - started, 4)
        # A timeout is its own outcome. Collapsing it into "failed" loses the
        # one thing it says that a crash does not: the engine was still
        # working, and a longer budget might have produced a pose.
        return (
            Result(
                outcome=Outcome.TIMEOUT,
                detail=f"exceeded {timeout}s",
            ),
            timings,
        )
    except OSError as error:
        timings["engine"] = round(time.perf_counter() - started, 4)
        return (Result(outcome=Outcome.CRASH, detail=str(error)), timings)

    timings["engine"] = round(time.perf_counter() - started, 4)

    started = time.perf_counter()
    result = adapter.parse(job, workdir, completed.returncode, completed.stdout, completed.stderr)
    timings["parse"] = round(time.perf_counter() - started, 4)

    return result, timings


def run_experiment(
    adapter: Adapter,
    jobs: list[Job],
    store: ResultStore,
    workdir: Path,
    timeout: int,
    resume: bool = True,
) -> dict[str, int]:
    workdir.mkdir(parents=True, exist_ok=True)

    done = store.completed_keys() if resume else set()
    pending = [job for job in jobs if job.key not in done]

    if done:
        print(f"resuming: {len(done)} already done, {len(pending)} to run")
    else:
        print(f"{len(pending)} job(s) to run")

    for index, job in enumerate(pending, start=1):
        label = f"[{index}/{len(pending)}] {job.complex_id} seed={job.seed}"
        print(f"{label} ... ", end="", flush=True)

        result, timings = run_job(adapter, job, workdir, timeout)
        store.append(job, result, timings)

        detail = ""
        if result.outcome is Outcome.OK and result.poses:
            detail = f"best {result.poses[0].affinity:.2f} kcal/mol"
        elif result.detail:
            detail = result.detail.splitlines()[0][:60]
        print(f"{result.outcome.value}  {timings.get('engine', 0):.1f}s  {detail}")

    return store.summary()
