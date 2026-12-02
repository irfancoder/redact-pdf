"""Redact one PDF."""

import contextlib
import os
import shutil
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
INFO_KEYS = ("title", "author", "subject", "keywords", "creator", "producer")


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
    for pattern in patterns:
        text, n = pattern.regex.subn(lambda _m: REPLACEMENT, text)
        if n:
            counts[pattern.label] += n
    return text


def _redact_page(page: pymupdf.Page, rects: list[pymupdf.Rect]) -> None:
    for rect in rects:
        page.add_redact_annot(rect, fill=(1, 1, 1))
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_NONE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
        text=pymupdf.PDF_REDACT_TEXT_REMOVE,
    )
    unit = pymupdf.get_text_length(REPLACEMENT, "helv", 1)
    for rect in rects:
        size = min(rect.height * 0.8, rect.width / unit)
        baseline = rect.y0 + rect.height / 2 + size * 0.35
        page.insert_text(
            (rect.x0, baseline), REPLACEMENT, fontname="helv", fontsize=size, color=(0, 0, 0)
        )


def _redact_metadata(doc: pymupdf.Document, patterns: list[Pattern], result: FileResult) -> None:
    info = dict(doc.metadata or {})
    changed = {}
    for key in INFO_KEYS:
        value = info.get(key)
        if value:
            new = _sub(value, patterns, result.meta_counts)
            if new != value:
                changed[key] = new
    if changed:
        doc.set_metadata({**info, **changed})

    xmp = doc.get_xml_metadata()
    if not xmp:
        return
    try:
        dom = minidom.parseString(xmp.encode("utf-8"))
    except ExpatError:
        if any(p.regex.search(xmp) for p in patterns):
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
                    _redact_page(page, [r for m in matches for r in m.rects])
            _redact_metadata(doc, patterns, result)
            if dry_run or job.dest is None:
                return result
            if result.total:
                _save(doc, job.dest)
                return result
        if job.dest != job.src:
            job.dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(job.src, job.dest)
    except Exception as exc:
        result.error = f"{type(exc).__name__}: {exc}"
    return result
