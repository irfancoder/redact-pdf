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


def test_bad_xmp_only_match_is_saved(tmp_path, pdf_factory):
    src = pdf_factory(lines=["nothing here"], xmp="<x:xmpmeta>John Smith <broken")
    res, dest = run(tmp_path, src)
    assert res.meta_counts[SECRET] == 1
    assert "Smith" not in pymupdf.open(dest).get_xml_metadata()
    assert b"Smith" not in dest.read_bytes()
    # in place too
    res = redact_file(Job(src, src), pats(tmp_path))
    assert res.total == 1 and b"Smith" not in src.read_bytes()


def test_overlapping_patterns_draw_one_label(tmp_path, pdf_factory):
    src = pdf_factory(lines=["Hello John Smith here"])
    res, dest = run(tmp_path, src, "John\nJohn Smith")
    assert res.total == 2
    page = pymupdf.open(dest)[0]
    assert [w[4] for w in page.get_text("words")].count("[REDACTED]") == 1
    assert "Smith" not in page.get_text()


def test_custom_info_keys_redacted(tmp_path, pdf_factory):
    src = pdf_factory(lines=["x"], metadata={"title": "t"})
    doc = pymupdf.open(src)
    info = int(doc.xref_get_key(-1, "Info")[1].split()[0])
    doc.xref_set_key(info, "Company", pymupdf.get_pdf_str("John Smith Ltd"))
    doc.saveIncr()
    doc.close()
    res, dest = run(tmp_path, src)
    doc = pymupdf.open(dest)
    info = int(doc.xref_get_key(-1, "Info")[1].split()[0])
    assert doc.xref_get_key(info, "Company")[1] == "[REDACTED] Ltd"
    assert res.meta_counts[SECRET] == 1


def test_patterns_do_not_match_inserted_replacement(tmp_path, pdf_factory):
    src = pdf_factory(lines=["x"], metadata={"title": "About John Smith"})
    res, dest = run(tmp_path, src, "John Smith\nredacted")
    assert pymupdf.open(dest).metadata["title"] == "About [REDACTED]"
    assert res.meta_counts["redacted"] == 0


def test_output_without_matches_is_rewritten(tmp_path, pdf_factory):
    src = pdf_factory(lines=["plain"])
    doc = pymupdf.open(src)
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, b"orphanzz", compress=False)
    doc.saveIncr()
    doc.close()
    assert b"orphanzz" in src.read_bytes()
    res, dest = run(tmp_path, src)
    assert res.total == 0
    assert b"orphanzz" not in dest.read_bytes()


def _leading_pdf(path, leading, fontsize=10):
    doc = pymupdf.open()
    page = doc.new_page()
    rows = ["Name: John Smith keepkeepkeep", "keepkeepme Jane Doe tailtail"]
    for i, row in enumerate(rows):
        page.insert_text(
            (72, 100 + i * fontsize * leading), row, fontname="helv", fontsize=fontsize
        )
    doc.save(path)
    return path


@pytest.mark.parametrize("leading", [0.95, 1.0, 1.1])
def test_neighbouring_lines_survive_tight_leading(tmp_path, leading):
    src = _leading_pdf(tmp_path / "t.pdf", leading)
    res, dest = run(tmp_path, src, "John Smith\nJane Doe")
    assert res.total == 2
    page = pymupdf.open(dest)[0]
    got = [w[4] for w in page.get_text("words")]
    for word in ("Name:", "keepkeepkeep", "keepkeepme", "tailtail"):
        assert word in got
    assert got.count("[REDACTED]") == 2
    text = page.get_text()
    assert "John" not in text and "Smith" not in text and "Jane" not in text and "Doe" not in text


def test_in_place_redacts_symlink_target(tmp_path, pdf_factory):
    target = pdf_factory("target.pdf", lines=["John Smith"])
    link = tmp_path / "link.pdf"
    link.symlink_to(target)
    res = redact_file(Job(link, link), pats(tmp_path))
    assert res.error is None and res.total == 1
    assert link.is_symlink()
    assert "Smith" not in pymupdf.open(target)[0].get_text()


def test_info_dates_left_alone(tmp_path, pdf_factory):
    src = pdf_factory(lines=["x"], metadata={"creationDate": "D:20240101120000Z", "title": "t"})
    res, dest = run(tmp_path, src, r"re:\d{6,}")
    assert res.total == 0
    assert pymupdf.open(dest).metadata["creationDate"] == "D:20240101120000Z"


@pytest.mark.parametrize("rotate", [90, 270])
def test_vertical_text_fully_removed(tmp_path, rotate):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((300, 400), "Name: John Smith here", fontsize=12, rotate=rotate)
    src = tmp_path / "v.pdf"
    doc.save(src)
    res, dest = run(tmp_path, src)
    assert res.total == 1
    text = pymupdf.open(dest)[0].get_text()
    assert not set("JohnSmit") & set(text.replace("Name", "").replace("here", "")), text
    assert "Name" in text and "here" in text


def test_output_symlink_not_followed(tmp_path, pdf_factory):
    src = pdf_factory("src.pdf", lines=["Hi John Smith"])
    before = src.read_bytes()
    out = tmp_path / "out"
    out.mkdir()
    (out / "o.pdf").symlink_to(src)
    res = redact_file(Job(src, out / "o.pdf"), pats(tmp_path))
    assert res.error is None and res.total == 1
    assert src.read_bytes() == before
    assert not (out / "o.pdf").is_symlink()
