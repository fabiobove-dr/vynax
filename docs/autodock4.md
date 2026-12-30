# AutoDock4 as a reference engine

AutoDock4 is the independent reference point. Without it every comparison is
Vina against itself, and the benchmark can only measure drift rather than
quality.

```bash
make benchmark-ad4 CONFIG=benchmarks/configurations/<config>.yaml
```

## Nothing from AutoDock4 is in this repository

AutoDock4 and AutoGrid4 are **GPL-2.0**. They are located on the host and run
as separate processes over their documented parameter-file interface: the
adapter writes a GPF and a DPF, runs the two binaries, and reads the DLG.

That process boundary is what allows Vynax to compare itself against AutoDock4
while remaining Apache-2.0. Porting a routine out of AutoDock4 into `src/`
would be a licensing incident rather than a feature, and a test asserts that
none has been.

Install them from [autodock.scripps.edu](https://autodock.scripps.edu/). If
they are absent the adapter says so and names both:

```
engine 'autodock4' is not available.
AutoDock4 needs both executables on PATH and neither is bundled: missing
autogrid4, autodock4. They are GPL-2.0 and are run as separate processes,
never incorporated. Install them from https://autodock.scripps.edu/ and re-run.
```

## Map generation is timed separately

AutoGrid4 builds the maps; AutoDock4 docks against them. They appear as
`maps` and `docking` in every result row, never as one figure.

Reporting a single number would hide the trade a reader most needs to see: a
docking speed-up that doubles map generation is not a speed-up. If the map
step fails, the docking step is **not** run — it would dock against maps that
were never written, and whatever it produced would look like an engine result.

## Effort equivalence: the choice, stated

Vina searches with Monte Carlo, parameterised by `--exhaustiveness`.
AutoDock4 uses a Lamarckian genetic algorithm, parameterised by population
size, generations and energy evaluations.

**There is no principled conversion between them**, so this adapter does not
invent one. `--exhaustiveness` is not translated. Doing so would bury a
judgement call inside a constant where nobody would ever see it again.

Instead:

- Each engine runs at **its own published defaults**. AutoDock4's are written
  into the DPF rather than left implicit, so every run records the search it
  actually performed.
- Equal-effort comparison is done **at equal wall-clock time**, by the
  comparison layer, where the reader can see the basis.
- A report must say which of the two it is showing.

Per-job overrides are possible through the configuration's `extra` block, for
anyone who wants a different operating point and is willing to say so.

## Determinism

AutoDock4's default is `seed pid time` — process id and clock — which makes
every run irreproducible. The adapter fixes **both** of its seeds from the
job's seed.

This is not a preference. The whole premise of this project is that a result
can be reproduced from its record.

## A box too large is refused, not shrunk

AutoGrid4 allows at most 126 points along an axis: 47.25 Å at the default
0.375 Å spacing. A larger box is an error, not something to quietly clamp —
clamping would dock a smaller volume than the configuration asked for and
report the result as though the request had been honoured.

```
a 60 A box needs 160 grid points at 0.375 A spacing, and AutoGrid4 allows
126 (47.25 A). Use a coarser spacing or a smaller box; silently shrinking
the box would dock a different volume than the one configured.
```

## This adapter has not been validated

`describe()` reports `adapter_validated: false`, and that lands in the
manifest of every run and in every report built from one.

[#20](https://github.com/fabiobove-dr/vynax/issues/20) asks for a published
AutoDock4 result to be reproduced before any comparison from this adapter is
trusted. **That has not been done.** The binaries were not available on the
machine where it was written, so:

- The GPF and DPF follow AutoDock4's documented format but have never been
  fed to the real binaries.
- The DLG parser has only ever seen a constructed fixture. It reads the rows
  AutoDock4 marks with its own `RANKING` token — which exists precisely so
  they can be extracted — but a parser that has never met real output is a
  plausible source of wrong numbers, and the way that bites is silently.
- The RMSD columns carried through are AutoDock4's **own**: cluster RMSD and
  RMSD to its reference, which is not the crystal pose. They are not accuracy;
  accuracy is [`rmsd.py`](metrics.md)'s job, against a reference structure.

Validating it needs the binaries and a known complex. Until then, treat any
number from this adapter as untested plumbing.
