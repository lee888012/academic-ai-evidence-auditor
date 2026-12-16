"""Command-line entry point."""

import argparse
import os
from pathlib import Path
import sys

from . import __version__
from .audit import EvidenceAuditor
from .io import InputFormatError, load_references
from .providers import RegistryClient
from .reports import write_reports


def build_parser():
    parser = argparse.ArgumentParser(
        prog="academic-evidence-auditor",
        description="Audit DOI-linked reference metadata using public Crossref and DataCite records.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("audit", help="audit a CSV or JSON batch and write JSON, CSV, and Markdown reports")
    audit.add_argument("input", type=Path, help="input .csv or .json file")
    audit.add_argument("--output-dir", type=Path, default=Path("audit-results"))
    audit.add_argument("--stem", default=None, help="report filename stem; defaults to <input-stem>-audit")
    audit.add_argument("--timeout", type=float, default=8.0, help="per-request timeout in seconds")
    audit.add_argument("--retries", type=int, default=2, help="maximum retries for transient errors")
    audit.add_argument(
        "--mailto",
        default=os.environ.get("AEA_MAILTO"),
        help="optional contact email sent as Crossref mailto and in the User-Agent; omitted by default",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "audit":
        parser.error("unknown command")
    try:
        references = load_references(args.input)
        client = RegistryClient(timeout=args.timeout, max_retries=args.retries, mailto=args.mailto)
        results = EvidenceAuditor(client).audit_batch(references)
        stem = args.stem or f"{args.input.stem}-audit"
        paths = write_reports(results, args.output_dir, stem)
    except (InputFormatError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    counts = {}
    for item in results:
        label = item.get("classification", "UNKNOWN")
        counts[label] = counts.get(label, 0) + 1
    print(f"Audited {len(results)} reference(s).")
    for label, count in sorted(counts.items()):
        print(f"{label}: {count}")
    print("Reports:")
    for kind, path in paths.items():
        print(f"{kind}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
