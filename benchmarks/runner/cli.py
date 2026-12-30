"""vynax-bench: run a benchmark experiment against any docking engine.

    vynax-bench run --config benchmarks/configurations/smoke.yaml --engine vynax
    vynax-bench engines
    vynax-bench summary --output benchmarks/results/smoke-vynax
    vynax-bench performance --output benchmarks/results/smoke-vynax
    vynax-bench compare --reference RUN_A --candidate RUN_B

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

from datasets import registry as dataset_registry  # noqa: E402
from datasets.fetch import fetch as fetch_dataset  # noqa: E402
from datasets.leakage import Policy as SplitPolicy  # noqa: E402
from engines.registry import build  # noqa: E402
from reports import history as report_history  # noqa: E402
from reports import html as report_html  # noqa: E402
from reports.build import load as load_report  # noqa: E402

from runner.config import Experiment  # noqa: E402
from runner.measure import perf_available  # noqa: E402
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
            f"engine '{args.engine}' is not available.\n{adapter.why_unavailable()}",
            file=sys.stderr,
        )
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

    # Probed once, before the run, rather than discovered per job: perf is
    # present and unusable in most containers, and finding that out a thousand
    # times would bury the run's real output under a thousand identical
    # failures instead of one sentence.
    use_perf = args.perf
    perf_note = perf_available() if args.perf else "not requested"
    if args.perf and perf_note is not None:
        print(f"WARNING     hardware counters unavailable: {perf_note}")
        print("            continuing without them; timings and memory are unaffected")
        use_perf = False

    provenance = Provenance.collect(REPO_ROOT)
    manifest = {
        "experiment": experiment.to_dict(),
        "engine": adapter.describe(),
        "provenance": provenance.to_dict(),
        # Recorded either way. A result set with no counters and a result set
        # whose counters were silently skipped look identical otherwise.
        "hardware_counters": "collected" if use_perf else (perf_note or "not requested"),
    }

    # Checked before the manifest is overwritten: overwriting it first would
    # destroy the only evidence of what produced the rows already in the file.
    conflict = store.resume_conflict(manifest)
    if conflict and not args.no_resume:
        print(f"refusing to resume into {output}:", file=sys.stderr)
        print(f"  {conflict}", file=sys.stderr)
        print(
            "Resumption trusts the rows already recorded and never runs those "
            "jobs again, so this would leave one results file holding two "
            "runs' numbers with nothing saying so. Use a different --output, "
            "or --no-resume to start the directory over.",
            file=sys.stderr,
        )
        return 2

    store.write_manifest(manifest)

    print(f"experiment  {experiment.name} v{experiment.version}")
    print(f"dataset     {experiment.dataset} {experiment.dataset_version}")
    print(f"engine      {adapter.describe().get('version_string') or args.engine}")
    print(f"seeds       {experiment.seeds}")
    print(f"cpu         {experiment.cpus}")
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

    reconciliation = run_experiment(
        adapter,
        experiment.jobs(),
        store,
        workdir=output / "work",
        timeout=experiment.timeout_seconds,
        resume=not args.no_resume,
        use_perf=use_perf,
    )

    print()
    print("─── reconciliation ───")
    print(reconciliation)

    # Failures are reported, never dropped. The exit code stays 0 because a
    # run that recorded failures did its job; deciding whether the failures
    # matter is the analysis layer's work, not the runner's.
    #
    # An unreconciled run is different. Rows that are missing, unexpected or
    # counted twice mean the results file does not describe the run that was
    # asked for, and that is a defect in the run itself.
    return 0 if reconciliation.complete else 1


def cmd_engines(args: argparse.Namespace) -> int:
    print("Engines the runner can drive. An adapter is a class in")
    print("benchmarks/engines/; adding one does not touch the runner.")
    print()
    for name in ("vynax", "vynax-vinardo", "vina-1.2.7", "autodock4"):
        adapter = build(name, REPO_ROOT)
        mark = "available" if adapter.available() else "not built"
        where = getattr(adapter, "binary", None)
        if where is None:  # an adapter that needs more than one executable
            where = " + ".join(
                str(getattr(adapter, attribute))
                for attribute in ("autogrid", "autodock")
                if getattr(adapter, attribute, None) is not None
            )
        print(f"  {name:16s} {mark:12s} {where}")

    print()
    print("AutoDock4 and AutoGrid4 are GPL-2.0. They are located on the host and")
    print("run as separate processes; no AutoDock4 source is in this repository,")
    print("and that boundary is what keeps the Vynax engine Apache-2.0.")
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

    reconciliation = store.reconcile()
    print(reconciliation)
    if not reconciliation.complete:
        print()
        print("This run's results do not describe the run that was requested.")
        return 1
    return 0


# ── performance ───────────────────────────────────────────────────────────────


def cmd_performance(args: argparse.Namespace) -> int:
    from performance.metrics import (
        cpu_efficiency,
        parallel_efficiency,
        phase_latencies,
        resource_latencies,
        throughput,
    )

    store = ResultStore(args.output)
    if not store.results_path.is_file():
        print(f"no results at {store.results_path}", file=sys.stderr)
        return 2

    records = list(store.records())
    if store.manifest_path.is_file():
        manifest = json.loads(store.manifest_path.read_text())
        hardware = manifest.get("provenance", {}).get("hardware", {})
        print(f"engine     {manifest['engine'].get('version_string')}")
        print(f"hardware   {hardware.get('cpu_model')}  x{hardware.get('cpu_count')}")
        governor = hardware.get("governor")
        if governor not in (None, "performance"):
            # Said before the numbers, not after. A laptop on powersave and a
            # server on performance produce different timings from identical
            # code, and the difference reads as an optimisation.
            print(f"WARNING    CPU governor is '{governor}', which makes these timings unreliable")
        print()

    print("─── latency by phase ───")
    print("Separated on purpose: a speed-up in docking paid for by slower")
    print("map generation is not a speed-up.")
    for phase, distribution in phase_latencies(records).items():
        print(f"  {phase:9s} {distribution}")

    print()
    print("─── resources ───")
    for name, distribution in resource_latencies(records).items():
        print(f"  {name:22s} {distribution}")
    print(f"  {'cpu per wall second':22s} {cpu_efficiency(records)}")

    scalings = parallel_efficiency(records)
    print()
    print("─── parallel scaling ───")
    if scalings:
        for scaling in scalings:
            print(f"  {scaling}")
    else:
        print("  not measured: this run used one core count. Set `cpu: [1, 2, 4, 8]`")
        print("  in the configuration to measure speed-up on identical work.")

    print()
    print("─── throughput ───")
    measured = throughput(records)
    print(measured)
    if args.cost_per_cpu_hour is not None:
        print(f"cost       {measured.money_per_1000(args.cost_per_cpu_hour):.4f} per 1000 ligands")
    else:
        print("No currency figure: pass --cost-per-cpu-hour with a rate somebody")
        print("is actually paying. A plausible default would end up quoted as measured.")
    return 0


# ── comparison ────────────────────────────────────────────────────────────────


def _rows_per_complex(store: ResultStore, value) -> dict[str, list[float | None]]:
    """Every row a complex produced, in the runner's fixed job order.

    A complex that appears in the results at all is in the mapping, so a
    failure arrives at the analysis layer as an explicit None rather than as
    an absence nobody notices.

    Repeated seeds are kept as separate rows rather than averaged away. They
    are not independent complexes -- eight seeds of one complex are one
    complex measured eight times -- and `analysis/decision.py` is what knows
    the difference. Collapsing them here would make that impossible to
    recover downstream.
    """
    collected: dict[str, list[float | None]] = {}
    for record in sorted(store.records(), key=lambda r: r["job"].get("seed", 0)):
        complex_id = record["job"]["complex_id"]
        number = value(record) if record.get("outcome") == "ok" else None
        collected.setdefault(complex_id, []).append(None if number is None else float(number))
    return collected


def _per_complex(store: ResultStore, value) -> dict[str, float | None]:
    """One number per complex: the median of its rows.

    For the "is there a difference at all" comparison, where the unit is the
    complex and the seeds are replicates of one measurement. The decision
    layer does not use this -- it needs the rows.
    """
    from statistics import median

    return {
        key: (median(found) if (found := [v for v in rows if v is not None]) else None)
        for key, rows in _rows_per_complex(store, value).items()
    }


def _best_affinity(record: dict) -> float | None:
    poses = record.get("poses") or []
    # poses[0] is the engine's own best, not the lowest number present: which
    # pose the engine put first is part of what is being compared.
    return poses[0].get("affinity") if poses else None


def _provenance_differences(left: Path, right: Path) -> list[str]:
    """Fields that differ between two runs' provenance and change the numbers.

    Timings compared across two machines measure the machines. This does not
    refuse the comparison -- pose quality is still meaningful across hardware
    -- but it says so before the numbers, where it cannot be missed.
    """
    try:
        a = json.loads((left / "manifest.json").read_text())["provenance"]
        b = json.loads((right / "manifest.json").read_text())["provenance"]
    except (OSError, KeyError, json.JSONDecodeError):
        return ["provenance missing from one or both runs"]

    differences = []
    for section, field in (
        ("hardware", "cpu_model"),
        ("hardware", "cpu_count"),
        ("hardware", "governor"),
        ("toolchain", "source"),
    ):
        first, second = a.get(section, {}).get(field), b.get(section, {}).get(field)
        if first != second:
            differences.append(f"{section}.{field}: {first!r} vs {second!r}")
    return differences


def _margin(text: str) -> tuple[str, float]:
    endpoint, _, value = text.partition("=")
    try:
        return endpoint, float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected ENDPOINT=VALUE, got {text!r}") from None


def cmd_compare(args: argparse.Namespace) -> int:
    from analysis.compare import compare_metric, correct
    from analysis.decision import Protocol, decide, pair_within_units

    stores = [ResultStore(args.reference), ResultStore(args.candidate)]
    for store in stores:
        if not store.results_path.is_file():
            print(f"no results at {store.results_path}", file=sys.stderr)
            return 2
    reference, candidate = stores

    print(f"reference  {args.reference}")
    print(f"candidate  {args.candidate}")
    for difference in _provenance_differences(args.reference, args.candidate):
        print(f"WARNING    {difference}")
    print()

    # Only what the runner records for every engine. Pose accuracy needs the
    # dataset's reference ligands and arrives with the report layer (#26).
    metrics = (
        ("affinity", "best affinity (kcal/mol)", _best_affinity, True),
        (
            "wall",
            "engine wall time (s)",
            lambda r: (r.get("timings_seconds") or {}).get("engine"),
            True,
        ),
    )

    comparisons = correct(
        [
            compare_metric(
                label,
                _per_complex(reference, extract),
                _per_complex(candidate, extract),
                lower_is_better=lower_is_better,
            )
            for _, label, extract, lower_is_better in metrics
        ]
    )

    for comparison in comparisons:
        print(comparison)
        print()

    print("Verdicts are corrected across the metrics above. 'indistinguishable'")
    print("means no difference was measured, not that the engines are equal.")

    margins = dict(args.margin or [])
    known = {key for key, *_ in metrics}
    if unknown := sorted(set(margins) - known):
        print(
            f"no such endpoint: {', '.join(unknown)}. Known: {', '.join(sorted(known))}",
            file=sys.stderr,
        )
        return 2
    if not margins:
        print()
        print("No acceptance decision: pass --margin ENDPOINT=VALUE to declare what")
        print("counts as a meaningful loss. There is no default, because a margin is")
        print("a judgement about the endpoint and one chosen here would be a number")
        print("nobody decided on.")
        print(f"Endpoints: {', '.join(sorted(known))}")
        return 0

    print()
    print("─── acceptance decisions ───")
    print("Resampling is over complexes, not over rows: repeated seeds are one")
    print("complex measured several times, not several complexes.")
    print()
    for key, label, extract, lower_is_better in metrics:
        margin = margins.get(key)
        if margin is None:
            continue
        print(
            decide(
                Protocol(endpoint=label, lower_is_better=lower_is_better, margin=margin),
                pair_within_units(
                    _rows_per_complex(reference, extract),
                    _rows_per_complex(candidate, extract),
                ),
            )
        )
        print()
    return 0


# ── datasets ──────────────────────────────────────────────────────────────────


def cmd_dataset_list(args: argparse.Namespace) -> int:
    datasets = dataset_registry.load()
    print(f"{'name':16s} {'split':12s} {'commercial use':19s} {'state'}")
    print("─" * 74)
    for name, dataset in sorted(datasets.items()):
        status, _ = dataset.verify()
        print(
            f"{name:16s} {dataset.split.value:12s} "
            f"{dataset.commercial_use.value:19s} {status.value}"
        )

    print()
    print("Vynax redistributes no dataset. Several are behind a registration")
    print("or an agreement; the registry records how to obtain them.")

    overlaps = dataset_registry.known_overlaps()
    if overlaps:
        print()
        print("Known cross-dataset overlaps:")
        for overlap in overlaps:
            print(f"  {' + '.join(overlap['between'])}  [{overlap['status']}]")
            print(f"    {overlap['reason'].strip()}")
    return 0


def cmd_dataset_show(args: argparse.Namespace) -> int:
    datasets = dataset_registry.load()
    dataset = datasets.get(args.name)
    if dataset is None:
        print(f"no dataset '{args.name}'. Known: {', '.join(sorted(datasets))}", file=sys.stderr)
        return 2

    status, detail = dataset.verify()
    print(f"{dataset.title}")
    print(f"  purpose        {dataset.purpose}")
    print(f"  citation       {dataset.citation.strip()}")
    if dataset.doi:
        print(f"  doi            https://doi.org/{dataset.doi}")
    print(f"  source         {dataset.source.get('url')} ({dataset.source.get('kind')})")
    print(f"  version        {dataset.version}")
    print(f"  split          {dataset.split.value}")
    print(f"  licence        {dataset.licence}")
    print(f"  commercial use {dataset.commercial_use.value}")
    print(f"  reviewed       {dataset.licence_reviewed or 'NOT REVIEWED'}")
    print(f"  sha256         {dataset.sha256 or 'NOT RECORDED'}")
    print(f"  state          {status.value}: {detail}")
    if dataset.licence_evidence:
        print()
        print("  licence evidence:")
        for line in dataset.licence_evidence.strip().split(". "):
            print(f"    {line.strip()}")
    if dataset.notes:
        print()
        print(f"  notes: {dataset.notes.strip()}")
    return 0


def cmd_dataset_policy(args: argparse.Namespace) -> int:
    """Print the split policy, so it can be read before a run rather than
    after a result."""
    policy = SplitPolicy.load(args.policy)
    print(f"split policy v{policy.version} · regime {policy.regime}")
    print()
    if not policy.rules:
        print("  no overlap is permitted between any splits")
    for rule in policy.rules:
        left, right = (split.value for split in rule.between)
        print(f"  {rule.kind.value:18s} {left} ~ {right}: up to {rule.max_overlapping}")
        if rule.reason:
            print(f"      {rule.reason.strip()}")
    print()
    print("Any kind of overlap with no rule above is forbidden. Forgetting to")
    print("write a rule must fail closed, so zero is the default.")
    return 0


def cmd_dataset_verify(args: argparse.Namespace) -> int:
    datasets = dataset_registry.load()
    chosen = datasets if args.all else {args.name: datasets[args.name]}

    failed = 0
    for name, dataset in sorted(chosen.items()):
        status, detail = dataset.verify()
        if status is dataset_registry.VerifyStatus.OK:
            print(f"  ok       {name}  {detail[:16]}")
        elif status is dataset_registry.VerifyStatus.ABSENT and args.all:
            # Not fetched is not a failure when checking everything; it is the
            # normal state of a repository that redistributes nothing.
            print(f"  absent   {name}")
        else:
            print(f"  FAIL     {name}: {detail}")
            failed += 1

    if failed:
        print()
        print(f"{failed} dataset(s) cannot be used. An unverified dataset fails:")
        print("a result from an archive nobody can identify is not reproducible.")
        return 1
    return 0


def cmd_dataset_fetch(args: argparse.Namespace) -> int:
    datasets = dataset_registry.load()
    dataset = datasets.get(args.name)
    if dataset is None:
        print(f"no dataset '{args.name}'. Known: {', '.join(sorted(datasets))}", file=sys.stderr)
        return 2
    fetch_dataset(dataset, acknowledge_unreviewed=args.acknowledge_unreviewed)
    return 0


def cmd_dataset_record_checksum(args: argparse.Namespace) -> int:
    """Print the hash of a fetched archive, for a human to paste in.

    Deliberately not written automatically. A checksum that writes itself
    verifies nothing: the point of recording it is that somebody looked at
    where the archive came from and vouched for it.
    """
    datasets = dataset_registry.load()
    dataset = datasets.get(args.name)
    if dataset is None:
        print(f"no dataset '{args.name}'", file=sys.stderr)
        return 2
    if not dataset.archive_path.is_file():
        print(f"not fetched: {dataset.archive_path}", file=sys.stderr)
        return 2

    digest = dataset_registry.sha256_of(dataset.archive_path)
    print(f"{dataset.archive_path}")
    print(f"  sha256: {digest}")
    print()
    print("Paste this into benchmarks/datasets/registry.yaml under")
    print(f"  datasets.{args.name}.sha256")
    print("and say in the pull request where the archive came from. It is not")
    print("written automatically: a checksum that records itself verifies")
    print("nothing, because nobody vouched for the source.")
    return 0


# ── reports ───────────────────────────────────────────────────────────────────

DEFAULT_HISTORY = Path(__file__).resolve().parents[1] / "history.jsonl"


def cmd_report(args: argparse.Namespace) -> int:
    report = load_report(args.results)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)

    written = [
        report.write_json(output / "report.json"),
        report.write_csv(output / "results.csv"),
        report_html.write(report, output / "report.html"),
    ]

    attempted, succeeded = report.attempted(), report.succeeded()
    print(f"{report.identity()['experiment']} · {report.identity()['engine']}")
    print(f"  {succeeded} of {attempted} attempts succeeded")
    for outcome, count in sorted(report.failures().items(), key=lambda item: -item[1]):
        print(f"    {outcome}: {count}")

    if not args.no_history:
        entry = report_history.entry_from(report)
        added = report_history.append(entry, Path(args.history))
        entries = report_history.read(Path(args.history))
        written.append(report_history.write(entries, output / "history.html"))
        if not added:
            print("  this run was already in the history; not recorded twice")
        if len(entries) < report_history.MINIMUM_FOR_A_LINE:
            print(
                f"  history has {len(entries)} run(s): the dashboard shows points without"
                f" a trend line, because no trend has been measured"
            )

    print()
    for path in written:
        print(f"  {path}")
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
        "--perf",
        action="store_true",
        help="collect hardware counters with perf stat, where it is permitted",
    )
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

    performance = sub.add_parser("performance", help="timing, memory and parallel scaling")
    performance.add_argument("--output", type=Path, required=True)
    performance.add_argument(
        "--cost-per-cpu-hour",
        type=float,
        help="turn CPU-hours into money, at a rate you are actually paying",
    )
    performance.set_defaults(func=cmd_performance)

    compare = sub.add_parser("compare", help="is the difference between two runs real?")
    compare.add_argument("--reference", type=Path, required=True, help="the baseline run")
    compare.add_argument("--candidate", type=Path, required=True, help="the run under test")
    compare.add_argument(
        "--margin",
        action="append",
        type=_margin,
        metavar="ENDPOINT=VALUE",
        help="what counts as a meaningful loss for an endpoint; repeatable. "
        "Declare it before reading the results, not after.",
    )
    compare.set_defaults(func=cmd_compare)

    report = sub.add_parser("report", help="JSON, CSV and HTML from a results directory")
    report.add_argument(
        "--results", required=True, type=Path, help="a results directory produced by `run`"
    )
    report.add_argument("--output", required=True, type=Path)
    report.add_argument(
        "--history",
        default=DEFAULT_HISTORY,
        type=Path,
        help="the history file the dashboard is drawn from",
    )
    report.add_argument(
        "--no-history", action="store_true", help="do not record this run in the history"
    )
    report.set_defaults(func=cmd_report)

    dataset = sub.add_parser("dataset", help="the benchmark dataset registry")
    dataset_sub = dataset.add_subparsers(dest="dataset_command", required=True)

    listing = dataset_sub.add_parser("list", help="registered datasets and their state")
    listing.set_defaults(func=cmd_dataset_list)

    show = dataset_sub.add_parser("show", help="provenance and licence for one dataset")
    show.add_argument("name")
    show.set_defaults(func=cmd_dataset_show)

    verify = dataset_sub.add_parser("verify", help="check archives against the registry")
    verify.add_argument("name", nargs="?")
    verify.add_argument("--all", action="store_true")
    verify.set_defaults(func=cmd_dataset_verify)

    policy_cmd = dataset_sub.add_parser("policy", help="the declared split-overlap policy")
    policy_cmd.add_argument(
        "--policy",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "datasets" / "split-policy.yaml",
    )
    policy_cmd.set_defaults(func=cmd_dataset_policy)

    fetch_cmd = dataset_sub.add_parser("fetch", help="download a dataset, with its checksum")
    fetch_cmd.add_argument("name")
    fetch_cmd.add_argument(
        "--acknowledge-unreviewed",
        action="store_true",
        help="fetch a dataset whose licence nobody has reviewed",
    )
    fetch_cmd.set_defaults(func=cmd_dataset_fetch)

    record = dataset_sub.add_parser(
        "record-checksum", help="hash a fetched archive, for a human to record"
    )
    record.add_argument("name")
    record.set_defaults(func=cmd_dataset_record_checksum)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
