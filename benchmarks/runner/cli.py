"""vynax-bench: run a benchmark experiment against any docking engine.

    vynax-bench run --config benchmarks/configurations/smoke.yaml --engine vynax
    vynax-bench engines
    vynax-bench summary --output benchmarks/results/smoke-vynax

The runner is independent of the Vynax engine. It drives any docking
executable through an adapter, so a comparison does not depend on Vynax's own
code being correct -- which it would, if the benchmark were part of the thing
it benchmarks.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "benchmarks"))

from engines.registry import build  # noqa: E402

from runner.config import Experiment  # noqa: E402
from runner.provenance import Provenance  # noqa: E402
from runner.results import ResultStore  # noqa: E402
from runner.run import run_experiment  # noqa: E402


def cmd_run(args: argparse.Namespace) -> int:
    experiment = Experiment.load(args.config, REPO_ROOT)
    adapter = build(args.engine, REPO_ROOT, args.binary)

    if not adapter.available():
        # Reported as unavailable rather than run anyway: an absent binary
        # would otherwise produce a column of failures that reads as the
        # engine performing badly.
        print(
            f"engine '{args.engine}' is not available: no binary at "
            f"{getattr(adapter, 'binary', '?')}",
            file=sys.stderr,
        )
        print("build it, or pass --binary", file=sys.stderr)
        return 2

    absent = experiment.missing_inputs()
    if absent:
        print(f"{len(absent)} input file(s) missing:", file=sys.stderr)
        for item in absent[:10]:
            print(f"  {item}", file=sys.stderr)
        return 2

    output = args.output or (
        REPO_ROOT / "benchmarks" / "results" / f"{experiment.name}-{args.engine}"
    )
    store = ResultStore(output)

    provenance = Provenance.collect(REPO_ROOT)
    store.write_manifest(
        {
            "experiment": experiment.to_dict(),
            "engine": adapter.describe(),
            "provenance": provenance.to_dict(),
        }
    )

    print(f"experiment  {experiment.name} v{experiment.version}")
    print(f"dataset     {experiment.dataset} {experiment.dataset_version}")
    print(f"engine      {adapter.describe().get('version_string') or args.engine}")
    print(f"seeds       {experiment.seeds}")
    print(f"output      {output}")
    if "NOT the pinned" in provenance.toolchain.source:
        print(
            "WARNING     not running in the pinned container; "
            "these numbers are comparable to nothing else"
        )
    if provenance.hardware.governor not in (None, "performance"):
        print(
            f"WARNING     CPU governor is '{provenance.hardware.governor}', "
            f"which makes timings unreliable"
        )
    print()

    summary = run_experiment(
        adapter,
        experiment.jobs(),
        store,
        workdir=output / "work",
        timeout=experiment.timeout_seconds,
        resume=not args.no_resume,
    )

    print()
    print("─── outcomes ───")
    for outcome, count in sorted(summary.items()):
        print(f"  {outcome:14s} {count}")

    # Failures are reported, never dropped. The exit code stays 0 because a
    # run that recorded failures did its job; deciding whether the failures
    # matter is the analysis layer's work, not the runner's.
    return 0


def cmd_engines(args: argparse.Namespace) -> int:
    print("Engines the runner can drive. An adapter is a class in")
    print("benchmarks/engines/; adding one does not touch the runner.")
    print()
    for name in ("vynax", "vynax-vinardo", "vina-1.2.7"):
        adapter = build(name, REPO_ROOT)
        mark = "available" if adapter.available() else "not built"
        print(f"  {name:16s} {mark:12s} {getattr(adapter, 'binary', '')}")
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    store = ResultStore(args.output)
    if not store.results_path.is_file():
        print(f"no results at {store.results_path}", file=sys.stderr)
        return 2

    if store.manifest_path.is_file():
        manifest = json.loads(store.manifest_path.read_text())
        print(f"experiment  {manifest['experiment']['name']} v{manifest['experiment']['version']}")
        print(f"engine      {manifest['engine'].get('version_string')}")
        print(f"binary      {manifest['engine'].get('sha256', '')[:16]}")
        print(f"recorded    {manifest['provenance']['recorded_at']}")
        print()

    summary = store.summary()
    total = sum(summary.values())
    print(f"─── {total} job(s) ───")
    for outcome, count in sorted(summary.items()):
        print(f"  {outcome:14s} {count:5d}  {100 * count / total:5.1f}%")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vynax-bench",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run an experiment")
    run.add_argument("--config", type=Path, required=True)
    run.add_argument("--engine", required=True)
    run.add_argument("--binary", type=Path, help="override the engine's binary path")
    run.add_argument("--output", type=Path, help="where to write results")
    run.add_argument(
        "--no-resume",
        action="store_true",
        help="start over instead of continuing an interrupted run",
    )
    run.set_defaults(func=cmd_run)

    engines = sub.add_parser("engines", help="list engines and whether they are available")
    engines.set_defaults(func=cmd_engines)

    summary = sub.add_parser("summary", help="outcome counts for a finished run")
    summary.add_argument("--output", type=Path, required=True)
    summary.set_defaults(func=cmd_summary)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
