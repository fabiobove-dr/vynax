# Cross-dataset split audit

[#21](https://github.com/fabiobove-dr/vynax/issues/21) freezes split
assignments *within* a dataset. That is not enough.

Different archives contain the same structure under different identifiers, so
a complex can sit in development in one dataset and in holdout in another.
Every guarantee the splits were supposed to give is gone, and **nothing looks
wrong**.

```bash
make benchmark-policy   # what overlap is permitted, and why
```

## The case this exists for

```python
Complex("casf",    "1IEP",   split=HOLDOUT,     chain="A", ligand="STI")
Complex("pdbbind", " 1iep ", split=DEVELOPMENT, chain="a", ligand="sti")
```

Two archives, two spellings, one structure. Matching is done on case-folded,
stripped identifiers, because an audit that treats `1IEP` and `1iep` as
distinct reports no overlap while the overlap is total.

## Kinds of overlap, kept apart

| | |
|---|---|
| `exact_duplicate` | same structure, chain and ligand — the same measurement twice |
| `same_structure` | same structure, different chain or ligand |
| `related_target` | different structures of the same protein — a generalisation question |
| `shared_scaffold` | related ligands — a weaker question still |

Collapsing these into "overlap" forces one threshold onto three different
claims. Only pairs in **different splits** are reported: two development
complexes sharing a target is a dataset, not a problem.

## The policy is declared before the audit runs

A threshold chosen after seeing the overlap is a description of the data, not
a rule about it — and it will always be chosen just loose enough to let the
current run through.

So the policy lives in
[`benchmarks/datasets/split-policy.yaml`](https://github.com/fabiobove-dr/vynax/blob/develop/benchmarks/datasets/split-policy.yaml),
is versioned, and the audit records which version it ran under. Loosening a
rule shows up in a diff rather than in a number that quietly moved.

```
split policy v1 · regime novel-target

  shared_scaffold    development ~ validation: up to 25
      A shared Murcko scaffold is a weak relationship; excluding every pair
      would cost more development data than the leakage risk is worth. Not
      permitted anywhere holdout is involved.

Any kind of overlap with no rule above is forbidden. Forgetting to
write a rule must fail closed, so zero is the default.
```

Three things that are deliberate:

- **Zero is the default.** A kind of overlap with no rule is forbidden.
  Forgetting to write a rule must fail closed.
- **Allowances are counts, not fractions.** A fraction moves when the dataset
  grows, and a rule that loosens itself as more data arrives is the opposite
  of a guard.
- **Nothing involving holdout is ever permitted.** Whatever is tolerated while
  tuning, the set results are reported on stays clean. A test asserts no rule
  in the shipped policy touches it.

The `regime` names the claim the splits support. "Works on a new structure of
a known target" tolerates shared targets; "works on a novel target" does not.
The rules only make sense next to it.

## Forbidden overlap stops the run before it starts

A leakage report nobody read is a leakage report that did not work.

```
split audit failed under policy v1 (novel-target). Forbidden overlap
between splits:

  FORBIDDEN  exact_duplicate    development ~ holdout: 1 (allowed 0)
      no rule declared; nothing is allowed by default

Tune on development, select on validation, report on holdout. An overlap
across those boundaries invalidates the result permanently, and no amount
of good faith repairs it afterwards.

Either exclude the overlapping complexes, or declare the overlap in the
policy with a reason -- deliberately, in a reviewable diff, not by widening
a threshold until the run passes.
```

The only moment leakage is cheap to fix is the moment before hours of docking
have been spent producing numbers that have to be thrown away.

## The publishable report carries counts, not identifiers

This is the part that is easy to get wrong while feeling diligent.

A list of the PDB IDs shared between CASF-2016 and PDBbind **is content
derived from a dataset that is not licensed for redistribution**. Publishing
the audit should not quietly republish a slice of the data it audited.

`publishable()` returns kinds, split pairs, counts and verdicts. The full
report keeps the pairs locally, because they still have to be fixable.

## Published partitions are their own track

A paper's train/test split is evidence about *that paper's* claims.
Overwriting it with our assignment makes its results incomparable, and
silently. `published_partitions()` keeps them labelled and separate.

## What has not been done

**No real dataset has been audited.** Every test uses synthetic metadata, by
design — CI fetches nothing. The registry records CASF-2016/PDBbind as
`blocking` and PoseBusters/Astex as `unaudited`, and those remain words until
somebody obtains the archives and runs this over them. A test checks the audit
*would* catch the CASF/PDBbind case given the metadata.

**The metadata has to be supplied.** Nothing here extracts chains, ligand
codes, UniProt accessions or scaffolds from an archive; it audits what it is
given. Chain and ligand come straight from the files, but target groups and
scaffolds need a mapping step that does not exist yet.

**`enforce` is not yet called by the runner.** The audit is available and
tested; wiring it into the pre-run checks needs the metadata step above,
since a runner that audits nothing passes everything.

**Scaffold identity is whatever the caller supplies.** Murcko scaffolds are
the obvious choice and are not computed here; two ligands can share one and
bind entirely differently, which is why the shipped policy treats scaffold
sharing as the weakest signal.
