"""Optional downloader for current public EPSS and CISA KEV feeds.

The application ships offline fixtures and never requires network access. This
script refreshes separate ``data/public`` files so the shipped fixtures stay stable.
"""

import argparse
import gzip
import json
from pathlib import Path

import httpx

from app.config import settings

EPSS_URL = "https://epss.empiricalsecurity.com/epss_scores-current.csv.gz"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
EPSS_FILENAME = "epss_latest.csv"
KEV_FILENAME = "kev_latest.json"


def _write_validated_bytes(payload: bytes, destination: Path, validator: str) -> Path:
    """Validate the download shape before writing so fixtures are never half-updated."""
    if validator == "csv" and b"cve" not in payload[:4096].lower():
        raise ValueError(f"{destination.name}: downloaded payload does not look like EPSS CSV")
    if validator == "json":
        parsed = json.loads(payload.decode("utf-8"))
        if not isinstance(parsed, dict) or "vulnerabilities" not in parsed:
            raise ValueError(f"{destination.name}: downloaded payload is not a CISA KEV feed")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(payload)
    return destination


def fetch_url(
    client: httpx.Client,
    url: str,
    destination: Path,
    validator: str,
    gzipped: bool = False,
) -> Path:
    """Download, optionally decompress, validate and persist one public feed."""
    response = client.get(url)
    response.raise_for_status()
    payload = gzip.decompress(response.content) if gzipped else response.content
    return _write_validated_bytes(payload, destination, validator)


def build_parser() -> argparse.ArgumentParser:
    """Define the small CLI used by operators to refresh public feeds."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=settings.data_dir / "public")
    parser.add_argument("--epss-url", default=EPSS_URL)
    parser.add_argument("--kev-url", default=KEV_URL)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the planned downloads and destination paths without network calls",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    """Fetch both feeds unless ``--dry-run`` was requested."""
    args = build_parser().parse_args(argv)
    outputs = {
        "EPSS": (args.epss_url, args.output_dir / EPSS_FILENAME, "csv", True),
        "KEV": (args.kev_url, args.output_dir / KEV_FILENAME, "json", False),
    }
    if args.dry_run:
        for name, (url, destination, _, _) in outputs.items():
            print(f"{name}: {url} -> {destination}")
        return

    with httpx.Client(timeout=args.timeout, follow_redirects=True) as client:
        for name, (url, destination, validator, gzipped) in outputs.items():
            written = fetch_url(client, url, destination, validator, gzipped)
            print(f"{name}: wrote {written} ({written.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
