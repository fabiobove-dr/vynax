# Benchmark reports

A benchmark nobody can read is a benchmark nobody will check.

```bash
make report RESULTS=benchmarks/results/<run> OUTPUT=build/report
```

produces four files from one results directory:

| | |
|---|---|
| `report.json` | Everything, machine-readable: identity, full manifest, summary, timings, one object per attempt |
| `results.csv` | One row per attempt, for analysis |
| `report.html` | The human-readable report, self-contained |
| `history.html` | The dashboard, drawn from recorded runs |

The dashboard also builds with the site, from `benchmarks/history.jsonl`:
[**benchmark history**](benchmarks/index.html).

## The CSV repeats its provenance on every row

A comment preamble is the usual way to attach context to a CSV, and it is not
enough. The first thing anybody does with one is open it in a spreadsheet,
which drops `#` lines, or copy three rows into a slide.

So the identifying fields are **columns**, on every row:

```
engine,engine_sha256,engine_version,dataset,dataset_version,
experiment,experiment_version,vynax_commit,recorded_at,complex_id,seed,...
```

It makes the file wider. It is also the only form of context that survives the
way these files are actually used — a row that has escaped its file still says
which engine binary, which dataset version and which seed produced it.

## The HTML report does not need the network

Plotly is inlined rather than loaded from a CDN, so the report is about 4 MB
and opens offline, in two years, from an archive. A report that needs a CDN to
render is not evidence of anything once the CDN moves.

It is also readable without this repository, which is the point: a third party
has to be able to see the numbers, the conditions that produced them, and the
failures.

## What the layout is trying to prevent

**A success rate with an invisible denominator.** Failures sit beside every
rate, never in a footnote, and the denominator is *attempts* — a job that
crashed before writing anything is still an attempt.

**A mean docking time.** Timings are p50 / p95 / p99. The mean sits between the
fast body of the distribution and its long tail and describes neither. Phases
are separated, because a 2× speed-up in docking that doubles map generation is
not a speed-up.

**A section that is absent rather than empty.** If a run has no reference
structures it has no accuracy, and the report says so under the heading
instead of omitting it. An absent section reads as *not applicable*, and a
reader cannot tell that apart from *not done*.

**A timing taken under the wrong conditions, presented as a result.** If the
CPU governor was not `performance`, or the run was not made in the pinned
container, the report says so at the top in both cases.

## A trend drawn through too few points is an invention

It is a convincing one, because a line between two dots looks like a
direction.

The dashboard draws **markers only** until there are at least three recorded
runs, says in words how many it is showing, and with none shows an empty page
that says it is not a result. Seeding it with a smoke run so it looked
populated would be worse than showing nothing.

Runs are keyed by the **engine binary's SHA-256**, not by its version string.
Two builds of the same tag are not the same engine, and a dashboard that said
otherwise would hide the one thing a regression check is looking for.

Re-running the report generator over the same results directory does not add a
second point.

## What has not been done

**No baseline reference line is plotted yet.** The dashboard supports one, and
there is no frozen baseline measurement to draw: that needs a dataset, which
needs the licences in [datasets](datasets.md).

**Accuracy and validity are not in the report yet.** The metric layer computes
them ([metrics](metrics.md)), but wiring them in needs reference structures,
and no run so far has had any.

**The dashboard shows a single experiment's history at a time.** Comparing two
engines over time in one view is not implemented; use
`make benchmark-compare` for a comparison at a point in time.
