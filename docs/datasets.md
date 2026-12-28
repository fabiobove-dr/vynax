# Datasets

No benchmark dataset has been used yet. The registry and its tooling now
exist, so this page records both the policy and what is actually enforced.

```bash
make benchmark-datasets   # what is registered, and its licence status
make benchmark-verify     # check fetched archives against the registry
```

The machine-readable record is
[`benchmarks/datasets/registry.yaml`](https://github.com/fabiobove-dr/vynax/blob/develop/benchmarks/datasets/registry.yaml).

## An unverified dataset fails

`sha256: null` in the registry means **nobody has verified that archive**. It
does not mean any archive will do: verification treats it as a failure, and the
dataset cannot be used for a benchmark.

Every checksum in the registry today is `null`, because recording one requires
downloading the archive and hashing it. Writing a plausible-looking hash for a
file nobody has fetched would be fabricating evidence — the precise failure
this project exists to prevent. The nulls stay until someone fetches the
archive and vouches for where it came from.

For the same reason `record-checksum` prints the hash for a human to paste in
rather than writing it automatically. A checksum that records itself verifies
nothing.

## Licence status, as reviewed

| Dataset | Licence | Commercial use | Split |
|---|---|---|---|
| PoseBusters Benchmark set | CC-BY-4.0 | **Permitted**, with attribution | validation |
| Astex Diverse Set | CCDC test set agreement | Requires the agreement | development |
| CASF-2016 | PDBbind-CN agreement | Requires the agreement | **holdout** |
| PDBbind | PDBbind-CN agreement | **Not reviewed** | development |
| DUD-E | Not determined | **Not reviewed** | development |

Reviewed from public sources on 2026-12-28, with the evidence recorded per
entry in the registry. **"Requires the agreement" means the agreement has not
been read** — somebody must read it before a commercial claim rests on that
dataset. Saying anything stronger would be claiming a clearance nobody did.

Fetching a dataset marked *not reviewed* requires an explicit
`--acknowledge-unreviewed`, because a dataset whose licence nobody has read is
a liability rather than an asset.

## Nothing is scraped around an agreement

A dataset behind a registration or an agreement cannot be fetched
automatically. The tool prints how to obtain it and where to put the archive,
and stops:

```
'casf-2016' cannot be fetched automatically.

Register on PDBbind-CN and accept its licence agreement, then download
the CASF-2016 package. Vynax records how to obtain it, never a scraped copy.
```

Scraping around an agreement would be a licensing incident dressed up as
convenience.

## Nothing is redistributed

Vynax does not host or ship benchmark datasets. Each is fetched by the
benchmark runner from its original source, recorded with:

- source URL and version
- checksum
- licence
- **whether commercial use is permitted**

Several widely used docking datasets are academic-use-only. Mixing one into a
comparison that is later used commercially is a licensing problem for the
person who ran it, so the registry makes the status explicit rather than
leaving it to be looked up.

Tests never fetch anything. There is no network access in the test run;
datasets are fetched deliberately by the benchmark runner.

## Intended datasets

Each will get its own licence review before use.

| Dataset | For |
|---|---|
| Astex Diverse Set | pose prediction |
| PoseBusters | pose prediction and physical validity |
| CASF-2016 | scoring, ranking, docking power |
| PDBbind | affinity |
| LIT-PCBA | virtual screening enrichment |
| CrossDocked2020 | cross-docking |
| CovDocker | covalent docking |
| DUD-E | enrichment — with its known decoy bias noted wherever it is used |

Listing a dataset here is not a commitment to use it. A dataset whose licence
does not clearly permit the intended use is not used, whatever its scientific
value.

## Splits

Four, and the boundary between them is not negotiable:

| Split | Used for |
|---|---|
| regression | bit-exactness; small and fast |
| development | tuning |
| validation | selecting between candidates |
| holdout | reporting, once |

Tune on development. Select on validation. Report on holdout.

Touching the holdout set during development invalidates the result
permanently. There is no repair procedure.

### Known overlaps, recorded before they cause a problem

Freezing splits inside a dataset is not enough: different archives hold the
same structures under different identifiers, so a complex can be in
development in one and holdout in another.

| | |
|---|---|
| CASF-2016 + PDBbind | **blocking** — CASF-2016 is drawn from PDBbind, so the overlap is near-total by construction |
| PoseBusters + Astex | **unaudited** — both curated from the PDB; individual complexes may appear in both |

Auditing this properly is [#63](https://github.com/fabiobove-dr/vynax/issues/63).
Recorded now so it is not discovered after a result.

### Leakage

Splits are checked for near-duplicates, not just for distinct identifiers. Two
complexes with different PDB codes, the same protein family and a ligand
differing by one methyl group are not independent, and treating them as such
inflates every number computed from them.

The similarity check and its thresholds are recorded with the split, so a
reader can judge whether they agree with where the line was drawn.

## NeoraLab-internal datasets

Kept separate from this repository and out of any published comparison. A
result that cannot be reproduced from public data is not presented as
independently verifiable, because it is not.

## Provenance in every report

Every published comparison records dataset version and configuration version
alongside the engine SHAs. A number without the dataset version it came from
cannot be reproduced, and is therefore not a result this project will quote.
