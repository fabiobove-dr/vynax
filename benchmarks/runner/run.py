"""Execute an experiment: the loop, the limits, and the recording.

Five rules this loop exists to enforce, each of which a human running docking
by hand gets wrong under deadline:

  1. Every failure is recorded, with its cause and its distinct outcome.
  2. Nothing is ever silently retried. A retry hides a determinism bug, and
     determinism is the precondition for every other claim this project makes.
  3. Timings are separated into the phases the runner can actually observe,
     from the first run. Retrofitting them later means re-running everything.
  4. Every attempt runs in its own empty directory. An engine that exits
     without writing a pose must find nothing there to be credited with.
  5. What the engine cost is measured, not estimated. CPU time and peak RSS
     come from the kernel's rusage for that child, because wall-clock alone
     cannot tell a slower engine from a busier machine.
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from runner.adapter import Adapter, Job, Outcome, Result
from runner.measure import execute, perf_counters, perf_wrap
from runner.results import Reconciliation, ResultStore

#: How each resource combines across the steps of one attempt. Summing a peak
#: would report a peak that never happened; taking the maximum of CPU time
#: would hide the cost of every step but the dearest.
_RESOURCE_MAX = ("max_rss_kb",)


def _merge_resources(into: dict[str, float], new: dict[str, float]) -> dict[str, float]:
    merged = dict(into)
    for key, value in new.items():
        if key in _RESOURCE_MAX:
            merged[key] = max(merged.get(key, 0.0), value)
        else:
            merged[key] = merged.get(key, 0.0) + value
    return merged


def attempt_directory(workdir: Path, job: Job) -> Path:
    """This job's own directory, guaranteed empty.

    Removed and recreated rather than merely created: on a resumed run the
    directory may hold the artefacts of the attempt that was interrupted, and
    those belong to a run that did not finish. Reusing them would credit this
    attempt with a pose it never produced -- which is the same lie as reading
    a neighbouring job's output file, arriving by a different route.
    """
    attempt = workdir / job.slug
    if attempt.exists():
        shutil.rmtree(attempt)
    attempt.mkdir(parents=True)
    return attempt


def run_job(
    adapter: Adapter,
    job: Job,
    workdir: Path,
    timeout: int,
    use_perf: bool = False,
) -> tuple[Result, dict, dict]:
    timings: dict[str, float] = {}
    resources: dict[str, float] = {}

    if not job.receptor.is_file() or not job.ligand.is_file():
        absent = [str(p) for p in (job.receptor, job.ligand) if not p.is_file()]
        return (
            Result(outcome=Outcome.MISSING_INPUT, detail=f"missing: {', '.join(absent)}"),
            timings,
            resources,
        )

    started = time.perf_counter()
    adapter.prepare(job, workdir)
    timings["prepare"] = round(time.perf_counter() - started, 4)

    steps = adapter.steps(job, workdir)
    perf_output = workdir / "perf.csv"
    remaining = float(timeout)
    engine_seconds = 0.0
    execution = None

    for index, (step_name, command) in enumerate(steps):
        if use_perf and index == len(steps) - 1:
            # Only the last step is wrapped. Running perf over map generation
            # as well would mix two profiles into one file.
            command = perf_wrap(command, perf_output)

        execution = execute(command, workdir, max(1, int(remaining)))
        engine_seconds += execution.wall_seconds
        remaining -= execution.wall_seconds
        if len(steps) > 1:
            timings[step_name] = execution.wall_seconds
        resources = _merge_resources(resources, execution.resources)

        if execution.error is not None:
            timings["engine"] = round(engine_seconds, 4)
            return (
                Result(
                    outcome=Outcome.CRASH,
                    detail=f"{step_name}: {execution.error}" if len(steps) > 1 else execution.error,
                ),
                timings,
                resources,
            )

        if execution.timed_out:
            # A timeout is its own outcome. Collapsing it into "failed" loses
            # the one thing it says that a crash does not: the engine was
            # still working, and a longer budget might have produced a pose.
            timings["engine"] = round(engine_seconds, 4)
            detail = f"exceeded {timeout}s"
            if len(steps) > 1:
                detail = f"{detail} during {step_name}"
            return (Result(outcome=Outcome.TIMEOUT, detail=detail), timings, resources)

        if execution.returncode not in (0, None) and index < len(steps) - 1:
            # A failed earlier step must not be followed by the next one: the
            # docking would run against maps that were never written, and
            # whatever it produced would look like an engine result.
            timings["engine"] = round(engine_seconds, 4)
            return (
                Result(
                    outcome=Outcome.CRASH,
                    returncode=execution.returncode,
                    detail=f"{step_name} exited {execution.returncode}; later steps were not run",
                ),
                timings,
                resources,
            )

    timings["engine"] = round(engine_seconds, 4)
    if use_perf:
        # perf's own cost lands in these counters too. It is reported as a
        # separate block rather than subtracted, because a correction nobody
        # can check is worse than a number everybody knows is inclusive.
        resources.update(perf_counters(perf_output))

    started = time.perf_counter()
    result = adapter.parse(job, workdir, execution.returncode, execution.stdout, execution.stderr)
    timings["parse"] = round(time.perf_counter() - started, 4)

    return result, timings, resources


def run_experiment(
    adapter: Adapter,
    jobs: list[Job],
    store: ResultStore,
    workdir: Path,
    timeout: int,
    resume: bool = True,
    use_perf: bool = False,
) -> Reconciliation:
    workdir.mkdir(parents=True, exist_ok=True)

    # Written before anything runs, so that a run killed halfway can still be
    # told apart from a run that was quietly asked for less. Without it, the
    # only record of what was requested is the record of what succeeded.
    store.write_requested(jobs)

    if not resume:
        discarded = store.discard_results()
        if discarded:
            print(f"starting over: {discarded} previously recorded row(s) discarded")

    done = store.completed_keys() if resume else set()
    pending = [job for job in jobs if job.key not in done]

    if done:
        print(f"resuming: {len(done)} already done, {len(pending)} to run")
    else:
        print(f"{len(pending)} job(s) to run")

    for index, job in enumerate(pending, start=1):
        label = f"[{index}/{len(pending)}] {job.complex_id} seed={job.seed}"
        print(f"{label} ... ", end="", flush=True)

        result, timings, resources = run_job(
            adapter, job, attempt_directory(workdir, job), timeout, use_perf
        )
        store.append(job, result, timings, resources)

        detail = ""
        if result.outcome is Outcome.OK and result.poses:
            detail = f"best {result.poses[0].affinity:.2f} kcal/mol"
        elif result.detail:
            detail = result.detail.splitlines()[0][:60]
        print(f"{result.outcome.value}  {timings.get('engine', 0):.1f}s  {detail}")

    # Reconciled rather than merely counted: a run that died at job 300 of
    # 400 and a run configured for 300 produce identical outcome counts.
    return store.reconcile()
