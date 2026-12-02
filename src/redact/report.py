"""The end-of-run summary."""

from collections import Counter
from typing import TextIO

from redact.patterns import Pattern
from redact.redactor import FileResult


def print_summary(
    results: list[FileResult], patterns: list[Pattern], dry_run: bool, out: TextIO
) -> None:
    if dry_run:
        print("Dry run: nothing written", file=out)
    totals: Counter[str] = Counter()
    for r in results:
        if r.skipped or r.error:
            print(f"{r.path}: skipped ({r.skipped or r.error})", file=out)
            continue
        print(f"{r.path}: {r.total} matches", file=out)
        for label, n in r.page_counts.items():
            print(f"  {label}  {n}", file=out)
        for label, n in r.meta_counts.items():
            print(f"  {label} (metadata)  {n}", file=out)
        totals.update(r.page_counts)
        totals.update(r.meta_counts)
    print("Totals by pattern:", file=out)
    for label in dict.fromkeys(p.label for p in patterns):
        print(f"  {label}  {totals[label]}", file=out)
    skipped = sum(1 for r in results if r.skipped or r.error)
    done = len(results) - skipped
    print(f"{done} files redacted, {skipped} skipped, {sum(totals.values())} matches", file=out)
