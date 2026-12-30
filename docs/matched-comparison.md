# Comparing at matched cost and matched quality

"Which engine is faster" is not a question until you say *at what quality*,
and "which is more accurate" is not a question until you say *at what cost*.

An engine can always be made faster by searching less. The honest comparison
is therefore two comparisons, and both are reported.

## The fastest low-quality run must not win

This is the failure the module is built around.

The naive implementation asks which engine was quickest and reports the
answer. An engine configured to search barely at all wins that every time,
having never reached the quality it was supposed to be compared at.

With a fast engine that plateaus low and a slower one that goes higher:

```
── matched quality 0.70 ──
 winner: good
 reason: fast did not reach it at all: its best measured quality is 0.6,
         at a cost of 4

── matched cost 4.0 ──
 winner: fast
 reason: good did not reach it at all: its cheapest measured setting costs 6
```

Every one of `fast`'s settings costs less than every one of `good`'s. It still
loses the matched-quality comparison, because `time_to_quality` returns
`Unreachable` rather than its cheapest point.

Neither engine is better. Which one wins depends on where you ask, and that is
the finding — not something to resolve into a single verdict.

## No extrapolation beyond measured support

A budget grid produces **points, not a curve**.

Asking what an engine would do at a cost *between* two measured points is
interpolation, and `quality_at_cost` answers with a point that was actually
measured at or below the budget. Asking what it would do beyond the largest
budget anybody ran is invention:

```
good cannot reach 0.99: its best measured quality is 0.81, at a cost of 12
(measured 0.72 to 0.81)
```

A frontier drawn past its data is the most persuasive wrong picture in this
field.

`Unreachable` is deliberately **not `None`**. A caller that forgets to check
`None` gets a crash somewhere else; a caller that forgets to check this gets
an object that says, in every string it produces, that the question was not
answered.

## A requested parameter is not a shared budget

Vina's `--exhaustiveness` and AutoDock4's `ga_num_evals` are settings of
different searches. Equating them is not a protocol, it is an assumption —
see [AutoDock4 as a reference engine](autodock4.md).

Cost here is always **measured**: CPU seconds or wall seconds that actually
elapsed. The setting that produced a point is recorded for traceability and
is never compared across engines.

Wall and CPU time answer different questions and can disagree sharply — an
engine using eight threads badly has low wall time and high CPU time. Both are
reported, and a comparison records which one it matched on.

## Phases are not summed

| | |
|---|---|
| `cold_setup` | paid once per receptor |
| `warm_reuse` | what a screening campaign actually pays |
| `end_to_end` | what a user waits for |

An engine that wins on one can lose on another, and quoting whichever is
kindest is the easiest misrepresentation available here.

## Overlapping intervals decide nothing

If the two confidence intervals overlap, the comparison has no winner and says
so. Reporting which midpoint is higher would be reporting noise.

## The frontier drops dominated points

A setting that costs more *and* achieves less is one nobody should choose.
Showing it on a chart invites a reader to compare two engines at points
neither would be run at.

## Interleaved repetitions

The default job order runs every repetition of a condition together: a
complex's seeds are adjacent, and each seed's thread counts are adjacent
within them.

Drift over a long run — the machine warming up, another process arriving,
thermal throttling — is therefore charged to whichever complexes and settings
happened to run late. In a long timing campaign that turns a property of the
machine into an apparent property of an engine or a setting.

Setting `order_seed` in a configuration shuffles the order so each condition
is spread across the whole run, making drift noise in every condition instead
of bias in one. It stays reproducible: the shuffle is seeded and the seed is
recorded in the manifest, because a run that reorders between invocations
cannot be compared with itself.

It is off by default, since it changes the order of existing experiments and a
configuration should say when its numbers are timings.

## What has not been done

**Nothing here has been run on real data.** The module is tested against
synthetic curves with known answers, which is what catches the mistakes above,
and does not show that the protocol produces a useful picture of two real
engines. There is no dataset yet.

**Operating points are not assembled from results automatically.** The caller
builds them from measured costs and qualities. The wiring from a results
directory through the metric layer to a set of points is not written, because
it needs reference structures to compute quality from.

**The frontier is not plotted.** [#26](https://github.com/fabiobove-dr/vynax/issues/26)'s
report layer does not yet draw it; the issue asks for raw points published
with the frontier, and that needs the assembly above first.
