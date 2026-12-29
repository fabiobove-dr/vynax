# Telling a difference from noise

The layer that is allowed to say **indistinguishable**.

```bash
make benchmark-compare REFERENCE=benchmarks/results/a CANDIDATE=benchmarks/results/b
```

Every other part of `benchmarks/` produces numbers. This one decides whether a
number has earned a word like *faster* or *better*, and most of the time the
honest answer is that it has not.

The code is `benchmarks/analysis/compare.py`. It is called `analysis` and not
`statistics` because `benchmarks/` is on the test path, and a package of that
name shadows the standard library's `statistics` for everything imported after
it — which surfaces as a third-party library silently receiving an empty
module.

## The protocol

| Question | Method | Why this one |
|---|---|---|
| How large is the difference? | Mean paired difference, `candidate - reference` | Paired, so it cannot be a statement about which set was easier |
| How uncertain is it? | Paired bootstrap, 95%, fixed seed | RMSD is bounded below and long-tailed; a normal interval is wrong where it matters |
| Could it be chance? | Wilcoxon signed-rank | Same reason: no normality assumption, and the samples are small |
| Chance across many metrics? | Benjamini-Hochberg over the whole family | Twenty metrics at α = 0.05 produce one "finding" from noise alone |
| Did pairing bias the result? | Exact binomial (McNemar) on discordant failures | This is the bias pairing *introduces*, so it is tested, not assumed away |

The bootstrap seed is fixed. An interval that moves between runs of the same
analysis is not reportable, and arguing about which run to quote is worse than
having no interval at all.

## The verdict rule

Three values, and no fourth:

```
improvement | regression | indistinguishable
```

A difference is named only when **both** of these hold:

- the 95% confidence interval excludes zero, **and**
- the Benjamini-Hochberg corrected p-value is at or below 0.05.

Either one alone is the more sensitive rule. Requiring both is the
conservative one, and this layer exists to be conservative. There is no
"trend towards", no "approaching significance", and no separate verdict for a
difference that is real but trivially small — the effect size is reported with
its interval and the reader decides whether it is worth anything.

Below six paired complexes no verdict is given at all. A two-sided Wilcoxon
test on five pairs cannot reach p ≤ 0.05 whatever the data: its smallest
attainable p-value is 2 / 2⁵ = 0.0625. Reporting an interval from five
complexes as though a test had been passed is the arithmetic equivalent of
rounding up.

## Failure asymmetry

Pairing is the right way to compare docking engines, and it has exactly one
bias, which is unavoidable and therefore must be reported:

**Pairing removes from each engine the complexes it failed on.** The engine
that crashes more has its hardest cases deleted from its own score.

So the comparison counts the discordant failures — complexes one engine
completed and the other did not — and tests them with an exact binomial. When
that test is significant the comparison is marked `CONFOUNDED`:

```
best affinity (kcal/mol): regression  [CONFOUNDED by failure asymmetry]
  effect (candidate - reference) 1.158 [1.036, 1.281] (n=46)  [lower is better]
  p=2.84e-14  q=5.68e-14
  failures: reference only 12, candidate only 2, both 0 (p=0.0129)
```

The effect and the verdict are still printed. Suppressing them would be its
own form of dishonesty; the flag travels alongside them, saying that the 46
paired complexes are not a fair sample of the 60 attempted.

Concordant failures — complexes *both* engines failed — cost the comparison
power but bias it towards neither, and are reported separately for that
reason.

## What it does not do

- **It does not pool seeds correctly.** Repeated seeds of one complex are
  collapsed with a median, which treats them as independent replicates of a
  single measurement. That is conservative and sufficient to compare two
  engines; modelling the correlation between seeds is [#61][61].
- **It does not compare pose accuracy from the CLI yet.** RMSD needs the
  dataset's reference ligands, which arrive with the report layer ([#26][26]).
  The machinery is there — `within()` turns RMSDs into success indicators so
  that a success *rate* goes through the identical paired path — but nothing
  wires it to a dataset.
- **It is frequentist.** A Bayesian treatment was deliberately deferred: it
  would have to earn its place by answering a question this cannot, and so far
  none has come up.
- **It does not decide equivalence.** "Indistinguishable" means no difference
  was measured, which is not the same as showing the two are the same. Proving
  that needs a non-inferiority margin stated in advance, which is [#61][61].

## Assumptions, stated plainly

- Complexes are exchangeable within a dataset split. They are not, quite —
  targets cluster by family — which is what [#63][63] is for.
- The bootstrap resamples complexes, so its interval covers variation between
  complexes, not variation between repeated runs on one complex.
- Benjamini-Hochberg controls the false discovery rate across the metrics
  given to `correct()` in a single call. Metrics compared in separate calls
  are separate families, and splitting a family to get a better q-value is
  cheating.

[26]: https://github.com/fabiobove-dr/vynax/issues/26
[61]: https://github.com/fabiobove-dr/vynax/issues/61
[63]: https://github.com/fabiobove-dr/vynax/issues/63
