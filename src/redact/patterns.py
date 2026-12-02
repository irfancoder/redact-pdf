"""Load the patterns file."""

import re
from dataclasses import dataclass
from pathlib import Path


class PatternError(ValueError):
    """The patterns file can't be used."""


@dataclass(frozen=True)
class Pattern:
    label: str
    line: int
    regex: re.Pattern[str]


def load_patterns(path: Path, case_sensitive: bool = False) -> list[Pattern]:
    flags = 0 if case_sensitive else re.IGNORECASE
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise PatternError(f"{path}: cannot read patterns: {exc}") from exc

    patterns: list[Pattern] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw.startswith("re:"):
            label, source = raw, raw[3:]
        else:
            label = raw.strip()
            source = r"\s+".join(re.escape(word) for word in label.split())
        try:
            regex = re.compile(source, flags)
        except re.error as exc:
            raise PatternError(f"{path}:{number}: invalid regex: {exc}") from exc
        patterns.append(Pattern(label, number, regex))
    if not patterns:
        raise PatternError(f"{path}: no patterns found")
    return patterns
