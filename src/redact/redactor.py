"""Redact one PDF."""

import contextlib
import os
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from xml.dom import minidom
from xml.parsers.expat import ExpatError

import pymupdf

from redact.files import Job
from redact.matcher import find_matches
from redact.patterns import Pattern

REPLACEMENT = "[REDACTED]"


@dataclass
class FileResult:
    path: str
    page_counts: Counter[str] = field(default_factory=Counter)
    meta_counts: Counter[str] = field(default_factory=Counter)
    skipped: str | None = None
    error: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(self.page_counts.values()) + sum(self.meta_counts.values())


def _sub(text: str, patterns: list[Pattern], counts: Counter[str]) -> str:
    """Replace every match of every pattern, matching against the original text only."""
    spans: list[tuple[int, int]] = []
    for pattern in patterns:
        for found in pattern.regex.finditer(text):
            if found.end() > found.start():
                spans.append((found.start(), found.end()))
                counts[pattern.label] += 1
    out: list[str] = []
    pos = 0
    for start, end in sorted(spans):
        if start < pos:  # overlaps a span already replaced
            pos = max(pos, end)
            continue
        out.append(text[pos:start])
        out.append(REPLACEMENT)
        pos = end
    out.append(text[pos:])
    return "".join(out)


def _same_line(a: pymupdf.Rect, b: pymupdf.Rect) -> bool:
    overlap = min(a.y1, b.y1) - max(a.y0, b.y0)
    return a.intersects(b) and overlap > 0.5 * min(a.height, b.height)


def _merge_rects(rects: list[pymupdf.Rect]) -> list[pymupdf.Rect]:
    """Union overlapping rects on the same line, until stable, so they share one label."""
    merged = [pymupdf.Rect(r) for r in rects]
    changed = True
    while changed:
        changed = False
        for i, a in enumerate(merged):
            for j in range(i + 1, len(merged)):
                if _same_line(a, merged[j]):
                    merged[i] = a | merged.pop(j)
                    changed = True
                    break
            if changed:
                break
    return merged


def _inset(rect: pymupdf.Rect, direction: tuple[float, float]) -> pymupdf.Rect:
    """Shrink a rect across its line (not along it): MuPDF removes every glyph the rect
    touches, and at tight leading the full glyph box reaches into neighbouring lines. Text at
    other angles gets no inset."""
    dx, dy = direction
    if abs(dy) < 0.1:
        inset = rect.height * 0.25
        return pymupdf.Rect(rect.x0, rect.y0 + inset, rect.x1, rect.y1 - inset)
    if abs(dx) < 0.1:
        inset = rect.width * 0.25
        return pymupdf.Rect(rect.x0 + inset, rect.y0, rect.x1 - inset, rect.y1)
    return rect


def _redact_page(
    page: pymupdf.Page, rects: list[pymupdf.Rect], dirs: list[tuple[float, float]]
) -> None:
    for rect, direction in zip(rects, dirs, strict=True):
        page.add_redact_annot(_inset(rect, direction), fill=(1, 1, 1))
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_NONE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
        text=pymupdf.PDF_REDACT_TEXT_REMOVE,
    )
    rects = _merge_rects(rects)
    unit = pymupdf.get_text_length(REPLACEMENT, "helv", 1)
    for rect in rects:
        size = min(rect.height * 0.8, rect.width / unit)
        baseline = rect.y0 + rect.height / 2 + size * 0.35
        page.insert_text(
            (rect.x0, baseline), REPLACEMENT, fontname="helv", fontsize=size, color=(0, 0, 0)
        )


def _redact_metadata(doc: pymupdf.Document, patterns: list[Pattern], result: FileResult) -> None:
    kind, ref = doc.xref_get_key(-1, "Info")
    if kind == "xref":
        info = int(ref.split()[0])
        for key in doc.xref_get_keys(info):
            if key in ("CreationDate", "ModDate"):
                continue
            kind, value = doc.xref_get_key(info, key)
            if kind == "string" and value:
                new = _sub(value, patterns, result.meta_counts)
                if new != value:
                    doc.xref_set_key(info, key, pymupdf.get_pdf_str(new))

    xmp = doc.get_xml_metadata()
    if not xmp:
        return
    try:
        dom = minidom.parseString(xmp.encode("utf-8"))
    except ExpatError:
        hit = [p for p in patterns if p.regex.search(xmp)]
        if hit:
            for p in hit:
                result.meta_counts[p.label] += 1
            doc.del_xml_metadata()
            result.warnings.append("XMP metadata could not be parsed and matched; removed it")
        return
    before = sum(result.meta_counts.values())
    stack = [dom.documentElement]
    while stack:
        node = stack.pop()
        for attr in list(node.attributes.values()):
            attr.value = _sub(attr.value, patterns, result.meta_counts)
        for child in node.childNodes:
            if child.nodeType in (child.TEXT_NODE, child.CDATA_SECTION_NODE):
                child.data = _sub(child.data, patterns, result.meta_counts)
            elif child.nodeType == child.ELEMENT_NODE:
                stack.append(child)
    if sum(result.meta_counts.values()) != before:
        doc.set_xml_metadata("".join(n.toxml() for n in dom.childNodes))


def _save(doc: pymupdf.Document, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, suffix=".pdf.tmp")
    os.close(fd)
    try:
        doc.save(tmp, garbage=4, deflate=True, clean=True)
        os.replace(tmp, dest)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _open(job: Job, result: FileResult) -> pymupdf.Document | None:
    try:
        doc = pymupdf.open(job.src)
    except (RuntimeError, ValueError):
        result.skipped = "corrupt or not a PDF"
        return None
    if not doc.is_pdf:
        result.skipped = "not a PDF"
    elif doc.needs_pass:
        result.skipped = "encrypted"
    elif not any(page.get_text().strip() for page in doc):
        result.skipped = "no text layer"
    if result.skipped:
        doc.close()
        return None
    return doc


def redact_file(job: Job, patterns: list[Pattern], dry_run: bool = False) -> FileResult:
    result = FileResult(str(job.src))
    try:
        doc = _open(job, result)
        if doc is None:
            return result
        with contextlib.closing(doc):
            for page in doc:
                matches = find_matches(page, patterns)
                for m in matches:
                    result.page_counts[m.pattern.label] += 1
                if matches:
                    _redact_page(
                        page,
                        [r for m in matches for r in m.rects],
                        [d for m in matches for d in m.dirs],
                    )
            _redact_metadata(doc, patterns, result)
            if dry_run or job.dest is None:
                return result
            if job.dest == job.src:
                if result.total:
                    # in place: a symlink's target is replaced, not the link
                    _save(doc, job.dest.resolve())
            else:
                _save(doc, job.dest)
    except Exception as exc:
        result.error = f"{type(exc).__name__}: {exc}"
    return result
