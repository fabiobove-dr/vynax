# Summary

<!-- What changes, and why. Two or three sentences. -->

Closes #

## Kind of change

<!-- Exactly one. A PR that does two of these must be split — see AGENTS.md §2. -->

- [ ] `refactor/` — restructuring, bit-identical output
- [ ] `perf/` — optimisation, bit-identical output
- [ ] `science/` — changes a model, a parameter, or a number
- [ ] `feature/` — new functionality, opt-in
- [ ] `fix/` — corrects wrong behaviour
- [ ] `benchmark/` — validation infrastructure, does not touch `src/`
- [ ] `docs/` / `build/` / `ci/` — does not touch `src/`

## Numerical impact

- [ ] Output is **bit-identical** to the baseline — `make test-regression` passes exactly
- [ ] Output **changes**, deliberately — complete the scientific section below
- [ ] Not applicable — this PR does not touch the engine

## Scientific evidence

<!-- Required for `science/`. Delete this section only if the PR does not touch src/. -->

**What changes physically, and on what basis:**

**Datasets and split used:**

<!-- Tuning on the holdout set invalidates the result. State which split, honestly. -->

**Results:**

| Metric | Baseline | This PR | Δ | 95% CI | Paired |
|---|---|---|---|---|---|
|  |  |  |  |  |  |

**Failures:** <!-- crashes, timeouts, no-pose runs, before and after. Do not drop them. -->

**Legacy mode:** unchanged? If not, why is that acceptable?

**Known limitations:** <!-- where this is wrong, or not yet validated -->

## Performance evidence

<!-- Required for `perf/`. Delete if not applicable. -->

| | |
|---|---|
| Hardware / OS | |
| Compiler and flags | |
| Benchmark config | |
| Seeds | |
| Repetitions | |

| Metric | Baseline | This PR | Δ | 95% CI |
|---|---|---|---|---|
| Wall-clock |  |  |  |  |
| Peak RSS |  |  |  |  |

Timings separated into preparation / maps / docking / rescoring / I/O:

<!-- A speed-up in one phase paid for by another is not a speed-up. -->

Profile backing the change:

## Compatibility

- [ ] Legacy CLI compatibility tests pass
- [ ] Python API compatibility tests pass
- [ ] No change to default behaviour, or the change is documented and justified above

## Validation

```bash
# Commands a reviewer can run to check this
```

- [ ] Builds with GCC and Clang, Debug and Release
- [ ] `make test` passes
- [ ] `make test-regression` passes
- [ ] `make lint` and `make format` clean
- [ ] Sanitizers clean (if memory or threading is touched)

## Licensing

- [ ] No GPL-licensed code was copied into this repository
- [ ] Modified upstream files keep their original headers and carry a Vynax modification notice
- [ ] `UPSTREAM.md` divergence table updated, if behaviour changed
- [ ] New dependencies recorded in `THIRD_PARTY_NOTICES.md`, with a permissive licence

## Documentation

- [ ] `CHANGELOG.md` entry added
- [ ] User-facing documentation updated
- [ ] Limitations documented

## Anything that makes this change look worse

<!-- Say it here. Reviewers will find it anyway, and a PR that flags its own weak
     point gets merged faster than one that hides it. "Nothing" is a valid answer
     only if it is true. -->
