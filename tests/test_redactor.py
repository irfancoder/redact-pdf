import re

import pymupdf
import pytest

from redact.files import Job
from redact.patterns import load_patterns
from redact.redactor import redact_file

SECRET = "John Smith"


def pats(tmp_path, text=SECRET, **kw):
    f = tmp_path / "p.txt"
    f.write_text(text)
    return load_patterns(f, **kw)


def run(tmp_path, src, text=SECRET, **kw):
    dest = tmp_path / "out" / "o.pdf"
    res = redact_file(Job(src, dest), pats(tmp_path, text, **kw))
    assert res.error is None, res.error
    return res, dest


def words(path):
    return pymupdf.open(path)[0].get_text("words")


def test_text_removed_from_content(tmp_path, pdf_factory):
    src = pdf_factory(lines=["Hello John Smith here", "john smith again"])
    res, dest = run(tmp_path, src)
    assert res.page_counts[SECRET] == 2
    text = pymupdf.open(dest)[0].get_text()
    assert not re.search("john\\s+smith", text, re.I)
    assert "[REDACTED]" in text


def test_neighbouring_text_kept(tmp_path, pdf_factory):
    src = pdf_factory(lines=["Hello John Smith here"])
    _, dest = run(tmp_path, src)
    text = pymupdf.open(dest)[0].get_text()
    assert "Hello" in text and "here" in text


def test_no_trace_in_raw_bytes(tmp_path, pdf_factory):
    src = pdf_factory(lines=["Hello John Smith here"], metadata={"title": "John Smith file"})
    _, dest = run(tmp_path, src)
    raw = dest.read_bytes()
    doc = pymupdf.open(dest)
    blobs = [raw]
    for xref in range(1, doc.xref_length()):
        if doc.xref_is_stream(xref):
            blobs.append(doc.xref_stream(xref))
    for blob in blobs:
        assert b"Smith" not in blob
        assert b"S m i t h" not in blob
    # a full rewrite: a single revision, no incremental update section
    assert raw.count(b"%%EOF") == 1


def test_wrapped_match_redacted(tmp_path, pdf_factory):
    src = pdf_factory(wrapped="Dear Mister Johnathan Smithers please reply")
    res, dest = run(tmp_path, src, "Johnathan Smithers")
    assert res.page_counts["Johnathan Smithers"] == 1
    text = pymupdf.open(dest)[0].get_text()
    assert "Johnathan" not in text and "Smithers" not in text
    assert text.count("[REDACTED]") == 2
    assert "Dear" in text and "reply" in text


def test_replacement_text_fits_box(tmp_path, pdf_factory):
    from redact.matcher import find_matches

    src = pdf_factory(lines=["Hello John Smith here", "x 1 y"])
    rects = [r for m in find_matches(pymupdf.open(src)[0], pats(tmp_path)) for r in m.rects]
    _, dest = run(tmp_path, src)
    hits = [w for w in words(dest) if "REDACTED" in w[4]]
    assert len(hits) == 1
    box = pymupdf.Rect(hits[0][:4])
    assert rects[0].contains(box + (0.01, 0.01, -0.01, -0.01))


def test_layout_unchanged(tmp_path, pdf_factory):
    src = pdf_factory(lines=["Hello John Smith here", "second line stays"])
    before = {w[4]: w[:4] for w in words(src)}
    _, dest = run(tmp_path, src)
    after = {w[4]: w[:4] for w in words(dest)}
    for word in ("Hello", "here", "second", "line", "stays"):
        assert after[word] == pytest.approx(before[word], abs=0.01)


def test_info_metadata_redacted(tmp_path, pdf_factory):
    src = pdf_factory(
        lines=["John Smith"], metadata={"title": "About John Smith", "author": "j smith"}
    )
    res, dest = run(tmp_path, src)
    meta = pymupdf.open(dest).metadata
    assert meta["title"] == "About [REDACTED]"
    assert meta["author"] == "j smith"
    assert res.meta_counts[SECRET] == 1


XMP = (
    '<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>'
    '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf='
    '"http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description xmlns:dc='
    '"http://purl.org/dc/elements/1.1/" dc:creator="John Smith"><dc:title>Memo for '
    'John Smith</dc:title></rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>'
)


def test_xmp_redacted(tmp_path, pdf_factory):
    src = pdf_factory(lines=["John Smith"], xmp=XMP)
    res, dest = run(tmp_path, src)
    xmp = pymupdf.open(dest).get_xml_metadata()
    assert "Smith" not in xmp
    assert "Memo for [REDACTED]" in xmp
    assert 'dc:creator="[REDACTED]"' in xmp
    assert "xpacket" in xmp
    assert res.meta_counts[SECRET] == 2


def test_bad_xmp_removed(tmp_path, pdf_factory):
    src = pdf_factory(lines=["John Smith"], xmp="<x:xmpmeta>John Smith <broken")
    res, dest = run(tmp_path, src)
    assert "Smith" not in pymupdf.open(dest).get_xml_metadata()
    assert any("XMP" in w for w in res.warnings)


@pytest.mark.parametrize(
    ("fixture", "reason"),
    [
        ("image_only_pdf", "no text layer"),
        ("encrypted_pdf", "encrypted"),
        ("corrupt_pdf", "corrupt"),
        ("not_a_pdf", "corrupt"),
    ],
)
def test_skip_reasons(tmp_path, request, fixture, reason):
    src = request.getfixturevalue(fixture)
    dest = tmp_path / "out" / "x.pdf"
    res = redact_file(Job(src, dest), pats(tmp_path))
    assert res.skipped and reason in res.skipped
    assert not dest.exists()


def test_no_match_in_place_untouched_and_dry_run(tmp_path, pdf_factory):
    src = pdf_factory(lines=["nothing here"])
    before = src.read_bytes()
    res = redact_file(Job(src, src), pats(tmp_path))
    assert res.total == 0 and src.read_bytes() == before
    src2 = pdf_factory("b.pdf", lines=["John Smith"])
    dest = tmp_path / "o2" / "b.pdf"
    res = redact_file(Job(src2, dest), pats(tmp_path), dry_run=True)
    assert res.total == 1 and not dest.parent.exists()
