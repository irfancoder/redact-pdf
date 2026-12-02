"""Fixture PDFs, generated at run time."""

import pymupdf
import pytest


def make_pdf(path, lines=(), wrapped=None, metadata=None, xmp=None):
    """Write a one-page PDF. `lines` are drawn at y=100, 130, ...; `wrapped` is text put in a
    narrow box so that it wraps."""
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(lines):
        page.insert_text((72, 100 + 30 * i), line, fontname="helv", fontsize=12)
    if wrapped:
        rest = page.insert_textbox(
            pymupdf.Rect(72, 400, 160, 500), wrapped, fontname="helv", fontsize=12
        )
        assert rest >= 0, "wrapped text did not fit its box"
    if metadata:
        doc.set_metadata(metadata)
    if xmp:
        doc.set_xml_metadata(xmp)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def pdf_factory(tmp_path):
    def factory(name="doc.pdf", **kwargs):
        return make_pdf(tmp_path / name, **kwargs)

    return factory


@pytest.fixture
def image_only_pdf(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 200, 200), fill=(0.5, 0.5, 0.5))
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
    pix.clear_with(200)
    page.insert_image(pymupdf.Rect(220, 50, 300, 130), pixmap=pix)
    path = tmp_path / "image_only.pdf"
    doc.save(path)
    return path


@pytest.fixture
def encrypted_pdf(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "secret", fontname="helv")
    path = tmp_path / "encrypted.pdf"
    doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    return path


@pytest.fixture
def corrupt_pdf(tmp_path):
    path = tmp_path / "corrupt.pdf"
    path.write_bytes(b"%PDF-1.7\n garbage")
    return path


@pytest.fixture
def not_a_pdf(tmp_path):
    path = tmp_path / "not_a_pdf.pdf"
    path.write_text("just some plain text, not a pdf at all\n")
    return path
