"""Results over time, and the dashboard that plots them.

The dashboard's job is to show whether a number has moved. That makes its
failure mode specific: **a trend drawn through too few points is an invention**,
and it is a convincing one, because a line between two dots looks like a
direction.

So the history file holds one entry per published run, appended, never
rewritten; and the dashboard draws markers, adds a connecting line only once
there are enough runs to mean anything, and says in words how many runs it is
showing. With one run it shows one marker and says so.

Entries are keyed by the engine binary's SHA-256 rather than by a version
string. Two builds of the same tag are not the same engine, and a dashboard
that says otherwise hides the one thing a regression check is looking for.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import plotly.graph_objects as go

from reports.build import Report

#: Below this, a connecting line would imply a trend nobody measured.
MINIMUM_FOR_A_LINE = 3


@dataclass(frozen=True)
class Entry:
    recorded_at: str
    engine: str | None
    engine_sha256: str | None
    engine_version: str | None
    experiment: str | None
    dataset_version: str | None
    vynax_commit: str | None
    attempted: int
    succeeded: int
    failed: int
    engine_seconds_p50: float | None
    engine_seconds_p95: float | None
    best_affinity_median: float | None

    @property
    def success_rate(self) -> float:
        return self.succeeded / self.attempted if self.attempted else float("nan")


def entry_from(report: Report) -> Entry:
    identity = report.identity()
    phases = report.timings()["phases"]
    engine = phases.get("engine", {})
    affinities = sorted(report.best_affinities())
    median = affinities[len(affinities) // 2] if affinities else None

    return Entry(
        recorded_at=identity["recorded_at"] or report.generated_at,
        engine=identity["engine"],
        engine_sha256=identity["engine_sha256"],
        engine_version=identity["engine_version"],
        experiment=identity["experiment"],
        dataset_version=identity["dataset_version"],
        vynax_commit=identity["vynax_commit"],
        attempted=report.attempted(),
        succeeded=report.succeeded(),
        failed=report.attempted() - report.succeeded(),
        engine_seconds_p50=engine.get("p50") if engine.get("n") else None,
        engine_seconds_p95=engine.get("p95") if engine.get("n") else None,
        best_affinity_median=median,
    )


def append(entry: Entry, path: Path) -> bool:
    """Record a run. Returns False if this exact run was already recorded.

    Identity is the engine binary's SHA plus the experiment and the time it
    was recorded, so re-running the report generator over the same results
    directory does not add a second point and make one run look like two.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    key = (entry.engine_sha256, entry.experiment, entry.recorded_at)
    for existing in read(path):
        if (existing.engine_sha256, existing.experiment, existing.recorded_at) == key:
            return False
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(entry)) + "\n")
    return True


def read(path: Path) -> list[Entry]:
    if not Path(path).is_file():
        return []
    entries = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            entries.append(Entry(**json.loads(line)))
        except (json.JSONDecodeError, TypeError):
            continue
    return sorted(entries, key=lambda entry: entry.recorded_at)


def _series(entries: list[Entry], title: str, values, unit: str, baseline: float | None):
    xs = [entry.recorded_at for entry in entries]
    ys = [values(entry) for entry in entries]
    enough = len(entries) >= MINIMUM_FOR_A_LINE

    figure = go.Figure(
        go.Scatter(
            x=xs,
            y=ys,
            # A connecting line between two points looks like a direction.
            # It is not one, so it is not drawn until there is enough to join.
            mode="lines+markers" if enough else "markers",
            marker={"size": 10},
            hovertext=[
                f"{entry.engine_version or '?'}<br>{(entry.vynax_commit or '')[:7]}"
                f"<br>{entry.succeeded}/{entry.attempted} succeeded"
                for entry in entries
            ],
            name=title,
        )
    )
    if baseline is not None:
        figure.add_hline(
            y=baseline,
            line_dash="dash",
            opacity=0.6,
            annotation_text="frozen baseline",
            annotation_position="top left",
        )
    figure.update_layout(
        title=title,
        yaxis_title=unit,
        height=330,
        template="plotly_white",
        margin={"l": 60, "r": 20, "t": 50, "b": 45},
        showlegend=False,
    )
    return figure


def render(entries: list[Entry], baselines: dict[str, float] | None = None) -> str:
    """The dashboard. Honest about how little it may have to show."""
    baselines = baselines or {}
    from reports.html import STYLE, _table

    if not entries:
        note = (
            "<p class='note'>No runs recorded yet. This page exists so that the first "
            "one has somewhere to appear; it is not a result.</p>"
        )
        body = f"<h1>Vynax benchmark history</h1>{note}"
        return (
            "<!DOCTYPE html>\n<html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>Vynax benchmark history</title><style>{STYLE}</style></head>"
            f"<body>{body}</body></html>\n"
        )

    parts = [
        "<h1>Vynax benchmark history</h1>",
        f"<p class='sub'>{len(entries)} recorded run(s)</p>",
    ]

    if len(entries) < MINIMUM_FOR_A_LINE:
        parts.append(
            f"<p class='note warn'><b>{len(entries)} run(s) is not a trend.</b> "
            f"The points below are drawn without a connecting line on purpose: a line "
            f"between two dots looks like a direction, and no direction has been measured "
            f"yet. The line appears at {MINIMUM_FOR_A_LINE} runs.</p>"
        )

    first = True
    for title, getter, unit in (
        ("Success rate", lambda e: e.success_rate, "fraction of attempts"),
        ("Docking time (p50)", lambda e: e.engine_seconds_p50, "seconds"),
        ("Best affinity (median)", lambda e: e.best_affinity_median, "kcal/mol"),
    ):
        if all(getter(entry) is None for entry in entries):
            continue
        figure = _series(entries, title, getter, unit, baselines.get(title))
        parts.append(
            figure.to_html(
                full_html=False,
                include_plotlyjs=bool(first),
                config={"displaylogo": False},
            )
        )
        first = False

    parts.append("<h2>Every recorded run</h2>")
    parts.append(
        _table(
            ["recorded", "engine", "commit", "attempted", "failed", "p50 s", "binary SHA-256"],
            [
                [
                    entry.recorded_at,
                    entry.engine,
                    (entry.vynax_commit or "")[:7],
                    entry.attempted,
                    entry.failed,
                    None if entry.engine_seconds_p50 is None else f"{entry.engine_seconds_p50:.2f}",
                    (entry.engine_sha256 or "")[:16],
                ]
                for entry in entries
            ],
            numeric={3, 4, 5},
        )
    )
    parts.append(
        "<p class='note'>Runs are keyed by the engine binary's SHA-256, not by its version "
        "string. Two builds of the same tag are not the same engine, and a dashboard that "
        "said otherwise would hide the one thing a regression check is looking for.</p>"
    )

    body = "\n".join(parts)
    return (
        "<!DOCTYPE html>\n<html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>Vynax benchmark history</title><style>{STYLE}</style></head>"
        f"<body>{body}</body></html>\n"
    )


def write(entries: list[Entry], path: Path, baselines: dict[str, float] | None = None) -> Path:
    Path(path).write_text(render(entries, baselines), encoding="utf-8")
    return Path(path)
