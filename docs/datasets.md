# Datasets

No benchmark dataset has been used yet. This page records the policy that will
apply when they are, so that it is on record before any result exists rather
than after.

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
