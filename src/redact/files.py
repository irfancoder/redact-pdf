"""Expand input arguments into source/destination jobs."""

from dataclasses import dataclass
from pathlib import Path


class UsageError(ValueError):
    """The inputs or output options can't be used."""


@dataclass(frozen=True)
class Job:
    src: Path
    dest: Path | None  # None: dry run with no output folder


def _is_pdf(path: Path) -> bool:
    return path.suffix.lower() == ".pdf"


def collect_inputs(inputs: list[Path], output: Path | None, in_place: bool) -> list[Job]:
    out_root = output.resolve() if output else None
    seen: set[Path] = set()
    jobs: list[Job] = []

    def add(src: Path, rel: Path) -> None:
        key = src.resolve()
        if key in seen:
            return
        seen.add(key)
        if out_root is not None:
            dest: Path | None = out_root / rel
        else:
            dest = src if in_place else None
        jobs.append(Job(src, dest))

    for arg in inputs:
        if arg.is_dir():
            base = arg.resolve()
            for found in sorted(p for p in arg.rglob("*") if p.is_file() and _is_pdf(p)):
                if out_root is not None and found.resolve().is_relative_to(out_root):
                    continue
                add(found, Path(base.name) / found.resolve().relative_to(base))
        elif arg.is_file() and _is_pdf(arg):
            add(arg, Path(arg.name))
        else:
            raise UsageError(f"{arg}: not a PDF file or directory")

    dests: dict[Path, Path] = {}
    for job in jobs:
        if job.dest is None:
            continue
        if out_root is not None and job.dest == job.src.resolve():
            raise UsageError(f"{job.src}: output would overwrite the source")
        if job.dest in dests:
            raise UsageError(f"{dests[job.dest]} and {job.src} both map to {job.dest}")
        dests[job.dest] = job.src
    return jobs
