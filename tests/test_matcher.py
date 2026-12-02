import pymupdf

from redact.matcher import find_matches
from redact.patterns import load_patterns


def pats(tmp_path, text, **kw):
    f = tmp_path / "p.txt"
    f.write_text(text)
    return load_patterns(f, **kw)


def page_of(path):
    return pymupdf.open(path)[0]


def test_plain_match_rects(tmp_path, pdf_factory):
    page = page_of(pdf_factory(lines=["Hello John Smith here"]))
    (m,) = find_matches(page, pats(tmp_path, "John Smith"))
    (rect,) = m.rects
    expected = page.search_for("John Smith")[0]
    assert abs(rect.x0 - expected.x0) < 1.5 and abs(rect.x1 - expected.x1) < 1.5
    assert rect.y0 > 80 and rect.y1 < 110


def test_regex_match(tmp_path, pdf_factory):
    page = page_of(pdf_factory(lines=["call 555-1234 or 555-9999"]))
    ms = find_matches(page, pats(tmp_path, r"re:\d{3}-\d{4}"))
    assert len(ms) == 2


def test_case_insensitive_default(tmp_path, pdf_factory):
    page = page_of(pdf_factory(lines=["JOHN smith"]))
    assert len(find_matches(page, pats(tmp_path, "John Smith"))) == 1


def test_case_sensitive_flag(tmp_path, pdf_factory):
    page = page_of(pdf_factory(lines=["JOHN smith"]))
    assert find_matches(page, pats(tmp_path, "John Smith", case_sensitive=True)) == []


def test_match_wraps_lines(tmp_path, pdf_factory):
    page = page_of(pdf_factory(wrapped="Dear Mister Johnathan Smithers please reply"))
    assert len(page.get_text("words")) > 4
    (m,) = find_matches(page, pats(tmp_path, "Johnathan Smithers"))
    assert len(m.rects) == 2
    assert m.rects[0].y0 != m.rects[1].y0

