"""Find pattern matches on a page and the boxes they cover."""

from dataclasses import dataclass

import pymupdf

from redact.patterns import Pattern

# Boxes hug the glyphs instead of spanning the full line height.
pymupdf.TOOLS.set_small_glyph_heights(True)

_FLAGS = pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_LIGATURES


@dataclass(frozen=True)
class Match:
    pattern: Pattern
    rects: list[pymupdf.Rect]
    dirs: list[tuple[float, float]]  # text direction of the line each rect is on


def _page_chars(
    page: pymupdf.Page,
) -> tuple[str, list[tuple[int, pymupdf.Rect] | None], dict[int, tuple[float, float]]]:
    """The page text, one entry per character: (line id, bbox) or None for a separator, and
    each line's direction."""
    text: list[str] = []
    boxes: list[tuple[int, pymupdf.Rect] | None] = []
    line_id = 0
    dirs: dict[int, tuple[float, float]] = {}
    for block in page.get_text("rawdict", flags=_FLAGS)["blocks"]:
        if block["type"] != 0:
            continue
        for line in block["lines"]:
            line_id += 1
            dirs[line_id] = tuple(line["dir"])
            if text:
                text.append(" ")
                boxes.append(None)
            for span in line["spans"]:
                for char in span["chars"]:
                    text.append(char["c"])
                    boxes.append((line_id, pymupdf.Rect(char["bbox"])))
    return "".join(text), boxes, dirs


def find_matches(page: pymupdf.Page, patterns: list[Pattern]) -> list[Match]:
    text, boxes, dirs = _page_chars(page)
    matches: list[Match] = []
    for pattern in patterns:
        for found in pattern.regex.finditer(text):
            if found.start() == found.end():
                continue
            per_line: dict[int, pymupdf.Rect] = {}
            for box in boxes[found.start() : found.end()]:
                if box is None:
                    continue
                line_id, rect = box
                if rect.is_empty:
                    continue
                per_line[line_id] = per_line.get(line_id, rect) | rect
            if per_line:
                matches.append(Match(pattern, list(per_line.values()), [dirs[i] for i in per_line]))
    return matches
