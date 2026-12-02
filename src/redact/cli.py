import argparse
import sys
from importlib.metadata import version
from pathlib import Path

from redact.files import UsageError, collect_inputs
from redact.patterns import PatternError, load_patterns
from redact.redactor import redact_file
from redact.report import print_summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="redact",
        description="Truly redact text matching a list of patterns across many PDFs.",
        epilog="Exit codes: 0 all files processed, 1 some skipped or failed, 2 usage error.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('redact')}")
    parser.add_argument(
        "-p", "--patterns", required=True, type=Path, help="patterns file, one per line"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("-o", "--output", type=Path, metavar="DIR", help="write redacted files here")
    mode.add_argument("--in-place", action="store_true", help="overwrite the original files")
    parser.add_argument("--case-sensitive", action="store_true", help="match case exactly")
    parser.add_argument("--dry-run", action="store_true", help="report matches, write nothing")
    parser.add_argument("inputs", nargs="+", type=Path, help="PDF files or directories")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not (args.output or args.in_place or args.dry_run):
        parser.error("give -o DIR or --in-place (or --dry-run to only report)")
    try:
        patterns = load_patterns(args.patterns, args.case_sensitive)
        jobs = collect_inputs(args.inputs, args.output, args.in_place)
    except (PatternError, UsageError) as exc:
        parser.error(str(exc))
    if not jobs:
        parser.error("no PDF files found")

    results = []
    for job in jobs:
        result = redact_file(job, patterns, args.dry_run)
        if reason := result.skipped or result.error:
            print(f"warning: {result.path}: skipped ({reason})", file=sys.stderr)
        for note in result.warnings:
            print(f"warning: {result.path}: {note}", file=sys.stderr)
        results.append(result)
    print_summary(results, patterns, args.dry_run, sys.stdout)
    return 1 if any(r.skipped or r.error for r in results) else 0
