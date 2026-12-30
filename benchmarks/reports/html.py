"""The human-readable report.

Self-contained on purpose: Plotly is inlined rather than loaded from a CDN.
A report that needs the network to render is not archivable, and the point of
writing one is that somebody can open it in two years and check the numbers.
It costs a few megabytes.

What the layout is trying to prevent is a specific misreading. A success rate
with an invisible denominator is the easiest number in this field to get
wrong, so failures are placed beside every rate rather than in a footnote, and
timings are shown as percentiles because a mean docking time sits between the
fast body of the distribution and its long tail and describes neither.
"""

from __future__ import annotations

import html as html_escape
from pathlib import Path
from typing import Any

import plotly.graph_objects as go

from reports.build import Report

STYLE = """
:root { color-scheme: light dark; }
body { font-family: ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif;
       margin: 0 auto; max-width: 60rem; padding: 2rem 1.5rem 6rem; line-height: 1.6; }
h1 { margin-bottom: 0; font-size: 1.9rem; }
h2 { margin-top: 2.6rem; border-bottom: 1px solid currentColor; padding-bottom: .3rem;
     font-size: 1.25rem; opacity: .95; }
.sub { opacity: .7; margin-top: .3rem; }
table { border-collapse: collapse; width: 100%; font-size: .87rem; margin-top: .8rem; }
th, td { text-align: left; padding: .4rem .6rem; border-bottom: 1px solid rgba(128,128,128,.3); }
th { font-weight: 600; opacity: .8; }
td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; }
code { font-size: .85em; word-break: break-all; }
.cards { display: flex; flex-wrap: wrap; gap: .8rem; margin-top: 1rem; }
.card { border: 1px solid rgba(128,128,128,.35); border-radius: .5rem;
        padding: .7rem 1rem; min-width: 8.5rem; }
.card .v { font-size: 1.5rem; font-variant-numeric: tabular-nums; }
.card .k { opacity: .7; font-size: .8rem; }
.note { border-left: 3px solid currentColor; padding: .5rem 0 .5rem .9rem;
        opacity: .85; margin: 1.2rem 0; font-size: .92rem; }
.bad { color: #b4232c; } .warn { color: #946200; }
"""


def _escape(value: Any) -> str:
    return html_escape.escape("—" if value is None else str(value))


def _table(headers: list[str], rows: list[list[Any]], numeric: set[int] | None = None) -> str:
    numeric = numeric or set()
    head = "".join(
        f'<th class="{"n" if i in numeric else ""}">{_escape(h)}</th>'
        for i, h in enumerate(headers)
    )
    body = "".join(
        "<tr>"
        + "".join(
            f'<td class="{"n" if i in numeric else ""}">{_escape(cell)}</td>'
            for i, cell in enumerate(row)
        )
        + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _flatten(prefix: str, value: Any, into: list[tuple[str, Any]]) -> None:
    if isinstance(value, dict):
        for key, inner in value.items():
            _flatten(f"{prefix}.{key}" if prefix else key, inner, into)
    else:
        into.append((prefix, value))


def _figure(figure: go.Figure, first: bool) -> str:
    return figure.to_html(
        full_html=False,
        include_plotlyjs=bool(first),
        config={"displaylogo": False},
    )


def render(report: Report) -> str:
    identity = report.identity()
    attempted, succeeded = report.attempted(), report.succeeded()
    failures = report.failures()
    failed = attempted - succeeded

    parts: list[str] = []
    first_figure = True

    # ── header ────────────────────────────────────────────────────────────────
    parts.append(
        f"<h1>{_escape(identity['experiment'])} · {_escape(identity['engine'])}</h1>"
        f"<p class='sub'>{_escape(identity['engine_version'])}<br>"
        f"generated {_escape(report.generated_at)}</p>"
    )

    governor = report.provenance.get("hardware", {}).get("governor")
    toolchain = report.provenance.get("toolchain", {}).get("source")
    warnings = []
    if governor and governor != "performance":
        warnings.append(
            f"The CPU frequency governor was <b>{_escape(governor)}</b>. Timings below are "
            f"not comparable with timings taken on a machine set to <code>performance</code>; "
            f"the difference reads as an optimisation and is not one."
        )
    if toolchain != "/etc/vynax-toolchain":
        warnings.append(
            "This run was not made in the pinned container, so its timings are comparable "
            "with nothing else."
        )
    for warning in warnings:
        parts.append(f"<p class='note warn'>{warning}</p>")

    # ── what happened ─────────────────────────────────────────────────────────
    parts.append("<h2>Outcomes</h2>")
    failed_class = " bad" if failed else ""
    parts.append(
        "<div class='cards'>"
        f"<div class='card'><div class='v'>{attempted}</div><div class='k'>attempted</div></div>"
        f"<div class='card'><div class='v'>{succeeded}</div><div class='k'>succeeded</div></div>"
        f"<div class='card'><div class='v{failed_class}'>{failed}</div>"
        f"<div class='k'>failed</div></div>"
        f"<div class='card'><div class='v'>{succeeded / attempted * 100:.1f}%</div>"
        f"<div class='k'>of attempts</div></div>"
        "</div>"
    )
    parts.append(
        "<p class='note'>The denominator is <b>attempts</b>, not rows. A job that crashed "
        "before writing anything is still an attempt. Excluding failures is the most common "
        "way a docking benchmark flatters an engine, and it flatters it exactly where it is "
        "weakest.</p>"
    )
    if failures:
        parts.append(
            _table(
                ["outcome", "count"],
                sorted(failures.items(), key=lambda item: -item[1]),
                numeric={1},
            )
        )

    # ── affinity ──────────────────────────────────────────────────────────────
    affinities = report.best_affinities()
    if affinities:
        parts.append("<h2>Best affinity per attempt</h2>")
        figure = go.Figure(go.Histogram(x=affinities, nbinsx=max(6, len(affinities) // 3)))
        figure.update_layout(
            xaxis_title="kcal/mol",
            yaxis_title="attempts",
            height=320,
            margin={"l": 50, "r": 20, "t": 25, "b": 45},
            template="plotly_white",
        )
        parts.append(_figure(figure, first_figure))
        first_figure = False
        parts.append(
            f"<p class='sub'>{len(affinities)} of {attempted} attempts produced a pose. "
            f"This is the engine's own score, not an accuracy measurement: a confident "
            f"score and a correct pose are different claims.</p>"
        )

    # ── timings ───────────────────────────────────────────────────────────────
    timings = report.timings()
    phases = {name: value for name, value in timings["phases"].items() if value["n"]}
    if phases:
        parts.append("<h2>Timing</h2>")
        parts.append(
            _table(
                ["phase", "n", "missing", "p50", "p95", "p99", "unit"],
                [
                    [
                        name,
                        value["n"],
                        value["missing"],
                        f"{value['p50']:.3f}",
                        f"{value['p95']:.3f}",
                        f"{value['p99']:.3f}",
                        value["unit"].strip(),
                    ]
                    for name, value in phases.items()
                ],
                numeric={1, 2, 3, 4, 5},
            )
        )
        parts.append(
            "<p class='note'>Percentiles, never a mean. The mean sits between the fast body "
            "of the distribution and its long tail and describes neither. Phases are "
            "separated because a 2x speed-up in docking that doubles map generation is not "
            "a speed-up.</p>"
        )

    resources = {name: value for name, value in timings["resources"].items() if value["n"]}
    if resources:
        parts.append("<h2>Resources</h2>")
        parts.append(
            _table(
                ["measure", "n", "p50", "p95", "p99", "unit"],
                [
                    [
                        name,
                        value["n"],
                        f"{value['p50']:.3f}",
                        f"{value['p95']:.3f}",
                        f"{value['p99']:.3f}",
                        value["unit"].strip(),
                    ]
                    for name, value in resources.items()
                ],
                numeric={1, 2, 3, 4},
            )
        )

    # ── accuracy, or its absence ──────────────────────────────────────────────
    parts.append("<h2>Pose accuracy and validity</h2>")
    parts.append(
        "<p class='note'>Not measured in this run. Accuracy needs reference structures, "
        "and validity needs them loadable; neither was available here. This heading is "
        "present rather than omitted because an absent section reads as "
        "<i>not applicable</i>, and a reader cannot tell that apart from <i>not done</i>.</p>"
    )

    # ── per attempt ───────────────────────────────────────────────────────────
    rows = report.rows()
    parts.append(f"<h2>Each attempt ({len(rows)})</h2>")
    shown = rows[:200]
    parts.append(
        _table(
            ["complex", "seed", "cpu", "outcome", "poses", "best", "engine s", "RSS KiB"],
            [
                [
                    row["complex_id"],
                    row["seed"],
                    row["cpu"],
                    row["outcome"],
                    row["pose_count"],
                    None if row["best_affinity"] is None else f"{row['best_affinity']:.2f}",
                    None if row["engine_seconds"] is None else f"{row['engine_seconds']:.2f}",
                    None if row["max_rss_kb"] is None else f"{row['max_rss_kb']:.0f}",
                ]
                for row in shown
            ],
            numeric={1, 2, 4, 5, 6, 7},
        )
    )
    if len(rows) > len(shown):
        parts.append(
            f"<p class='sub'>{len(rows) - len(shown)} further rows are in the CSV and JSON "
            f"exports. They are not omitted from the data, only from this table.</p>"
        )

    # ── provenance ────────────────────────────────────────────────────────────
    parts.append("<h2>Provenance</h2>")
    flattened: list[tuple[str, Any]] = []
    for section in ("experiment", "engine", "provenance"):
        _flatten(section, report.manifest.get(section, {}), flattened)
    parts.append(_table(["field", "value"], [[key, value] for key, value in flattened]))
    parts.append(
        "<p class='note'>Recorded automatically. A provenance field a human fills in by "
        "hand is wrong by the third run.</p>"
    )

    body = "\n".join(parts)
    title = f"{identity['experiment']} · {identity['engine']} · Vynax benchmark"
    return (
        "<!DOCTYPE html>\n<html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{_escape(title)}</title><style>{STYLE}</style></head>"
        f"<body>{body}</body></html>\n"
    )


def write(report: Report, path: Path) -> Path:
    path.write_text(render(report), encoding="utf-8")
    return path
