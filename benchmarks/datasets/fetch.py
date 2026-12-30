"""Fetching datasets: deliberate, checksummed, and never automatic.

No dataset is fetched as a side effect of anything. Tests never reach the
network. A dataset arrives because somebody ran this and accepted what its
licence requires.

Several datasets cannot be fetched at all: they are behind a registration or
an agreement, and the registry records how to obtain them rather than a scraped
copy. Scraping around an agreement would be a licensing incident dressed up as
convenience.
"""

from __future__ import annotations

import shutil
import urllib.request
from pathlib import Path

from datasets.registry import CommercialUse, Dataset, sha256_of

USER_AGENT = "vynax-benchmark/1 (+https://github.com/fabiobove-dr/vynax)"


def fetch(dataset: Dataset, acknowledge_unreviewed: bool = False) -> Path:
    if dataset.commercial_use is CommercialUse.UNCLEAR:
        # Not offered an acknowledgement flag on purpose. UNREVIEWED means
        # nobody has looked yet, and a researcher can reasonably proceed at
        # their own risk; UNCLEAR means somebody looked and found no licence,
        # which no flag here can repair.
        raise SystemExit(
            f"'{dataset.name}': licence reviewed, and there is none.\n"
            f"  {dataset.licence}\n"
            f"\nA copyright notice without a grant permits nothing by default.\n"
            f"Ask the maintainers for written terms before using it in anything\n"
            f"that will be published or sold."
        )
    if dataset.commercial_use is CommercialUse.UNREVIEWED and not acknowledge_unreviewed:
        raise SystemExit(
            f"'{dataset.name}' has no licence review.\n\n"
            f"A dataset whose licence nobody has read is a liability rather\n"
            f"than an asset: a result built on it cannot be published or used\n"
            f"commercially without someone going back and checking anyway.\n\n"
            f"Review it and record the result in registry.yaml, or pass\n"
            f"  --acknowledge-unreviewed\n"
            f"to fetch it for exploration only."
        )

    if dataset.commercial_use is CommercialUse.PROHIBITED:
        raise SystemExit(
            f"'{dataset.name}' does not permit commercial use. Fetching it is\n"
            f"allowed, but any result from it must say so. Remove this guard\n"
            f"deliberately if that is understood."
        )

    if dataset.needs_manual_retrieval:
        instructions = dataset.source.get("instructions", "").strip()
        raise SystemExit(
            f"'{dataset.name}' cannot be fetched automatically.\n\n"
            f"{instructions}\n\n"
            f"Source: {dataset.source.get('url')}\n"
            f"Place the archive at:\n  {dataset.archive_path}\n\n"
            f"Then run:  vynax-bench dataset record-checksum {dataset.name}"
        )

    url = dataset.source.get("url")
    archive = dataset.source.get("archive")
    if not url or not archive:
        raise SystemExit(
            f"'{dataset.name}' has no direct archive URL in the registry. "
            f"Add one, or record retrieval instructions instead."
        )

    dataset.archive_path.parent.mkdir(parents=True, exist_ok=True)
    download_url = f"{url.rstrip('/')}/files/{archive}"

    print(f"fetching {dataset.name}")
    print(f"  from {download_url}")
    print(f"  to   {dataset.archive_path}")

    request = urllib.request.Request(download_url, headers={"User-Agent": USER_AGENT})
    temporary = dataset.archive_path.with_suffix(dataset.archive_path.suffix + ".partial")
    try:
        with (
            urllib.request.urlopen(request, timeout=300) as response,
            temporary.open("wb") as handle,
        ):
            shutil.copyfileobj(response, handle)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise SystemExit(f"could not fetch {dataset.name}: {error}") from error

    digest = sha256_of(temporary)

    if dataset.sha256 is None:
        # Downloaded, but the registry has nothing to check it against. The
        # file is kept and the hash printed; recording it is a separate,
        # deliberate act, because a checksum that writes itself verifies
        # nothing.
        temporary.rename(dataset.archive_path)
        print()
        print(f"  sha256 {digest}")
        print("  no checksum was recorded for this dataset, so nothing was")
        print("  verified. Record it with:")
        print(f"      vynax-bench dataset record-checksum {dataset.name}")
        return dataset.archive_path

    if digest != dataset.sha256:
        temporary.unlink(missing_ok=True)
        raise SystemExit(
            f"checksum mismatch for {dataset.name}; the download was discarded.\n"
            f"  expected {dataset.sha256}\n"
            f"       got {digest}\n"
            f"Either the source changed or the download was corrupted. Both\n"
            f"mean the archive is not the one results were produced from."
        )

    temporary.rename(dataset.archive_path)
    print(f"  verified {digest}")
    return dataset.archive_path
