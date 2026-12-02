import importlib.metadata
import subprocess
import sys

import pymupdf
import pytest

from redact.cli import main
from tests.conftest import make_pdf


def patterns(tmp_path, text="John Smith\nre:\\d{3}-\\d{4}\nnever matches\n"):
    p = tmp_path / "patterns.txt"
    p.write_text(text)
    return str(p)


def text_of(path):
    return "".join(page.get_text() for page in pymupdf.open(path))


def test_help():
    with pytest.raises(SystemExit) as e:
        main(["--help"])
    assert e.value.code == 0


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out == f"redact {importlib.metadata.version('redact')}\n"
    assert importlib.metadata.version("redact") == "0.1.0"


def test_module_entry_point():
    out = subprocess.run(
        [sys.executable, "-m", "redact", "--help"], capture_output=True, text=True, check=False
    )
    assert out.returncode == 0 and "--dry-run" in out.stdout


def tree(tmp_path):
    a = make_pdf(tmp_path / "a.pdf", lines=["Hi John Smith", "call 555-1234"])
    sub = tmp_path / "docs"
    (sub / "deep").mkdir(parents=True)
    b = make_pdf(sub / "deep" / "b.PDF", lines=["john smith"])
    return a, sub, b


def test_bulk_run_writes_tree(tmp_path):
    a, sub, b = tree(tmp_path)
    out = tmp_path / "out"
    assert main(["-p", patterns(tmp_path), "-o", str(out), str(a), str(sub)]) == 0
    assert "Smith" not in text_of(out / "a.pdf")
    assert "555-1234" not in text_of(out / "a.pdf")
    assert "smith" not in text_of(out / "docs" / "deep" / "b.PDF").lower()
    assert "Smith" in text_of(a)


def test_in_place_overwrites(tmp_path):
    a, _, _ = tree(tmp_path)
    assert main(["-p", patterns(tmp_path), "--in-place", str(a)]) == 0
    assert "Smith" not in text_of(a)
    assert "[REDACTED]" in text_of(a)


def test_in_place_and_output_conflict(tmp_path):
    a, _, _ = tree(tmp_path)
    with pytest.raises(SystemExit) as e:
        main(["-p", patterns(tmp_path), "-o", str(tmp_path / "o"), "--in-place", str(a)])
    assert e.value.code == 2


def test_requires_output_mode(tmp_path):
    a, _, _ = tree(tmp_path)
    with pytest.raises(SystemExit) as e:
        main(["-p", patterns(tmp_path), str(a)])
    assert e.value.code == 2


def test_in_place_untouched_without_matches(tmp_path):
    a = make_pdf(tmp_path / "plain.pdf", lines=["nothing to see"])
    before = a.read_bytes()
    assert main(["-p", patterns(tmp_path), "--in-place", str(a)]) == 0
    assert a.read_bytes() == before


def test_summary_counts(tmp_path, capsys):
    a, sub, _ = tree(tmp_path)
    main(["-p", patterns(tmp_path), "-o", str(tmp_path / "o"), str(a), str(sub)])
    out = capsys.readouterr().out
    assert f"{a}: 2 matches" in out
    assert "  John Smith  1" in out
    assert "Totals by pattern:" in out
    assert "  John Smith  2" in out
    assert "  never matches  0" in out
    assert "2 files redacted, 0 skipped, 3 matches" in out


def test_dry_run_writes_nothing(tmp_path, capsys):
    a, _, _ = tree(tmp_path)
    before = a.read_bytes()
    out_dir = tmp_path / "out"
    assert main(["-p", patterns(tmp_path), "--dry-run", "-o", str(out_dir), str(a)]) == 0
    assert main(["-p", patterns(tmp_path), "--dry-run", str(a)]) == 0
    assert main(["-p", patterns(tmp_path), "--dry-run", "--in-place", str(a)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Dry run: nothing written")
    assert "1 files redacted, 0 skipped, 2 matches" in out
    assert not out_dir.exists() and a.read_bytes() == before


def test_metadata_hits_listed(tmp_path, capsys):
    a = make_pdf(tmp_path / "m.pdf", lines=["John Smith"], metadata={"author": "John Smith"})
    main(["-p", patterns(tmp_path), "--dry-run", str(a)])
    assert "  John Smith (metadata)  1" in capsys.readouterr().out


def test_bad_files_skipped_others_processed(
    tmp_path, capsys, image_only_pdf, encrypted_pdf, corrupt_pdf
):
    good = make_pdf(tmp_path / "good.pdf", lines=["John Smith"])
    out = tmp_path / "out"
    args = [str(good), str(image_only_pdf), str(encrypted_pdf), str(corrupt_pdf)]
    assert main(["-p", patterns(tmp_path), "-o", str(out), *args]) == 1
    captured = capsys.readouterr()
    assert "Smith" not in text_of(out / "good.pdf")
    assert sorted(p.name for p in out.iterdir()) == ["good.pdf"]
    warnings = [ln for ln in captured.err.splitlines() if ln.startswith("warning:")]
    assert len(warnings) == 3
    assert f"warning: {encrypted_pdf}: skipped (encrypted)" in warnings
    assert "1 files redacted, 3 skipped, 1 matches" in captured.out


def test_invalid_regex_exits_2(tmp_path, capsys):
    a, _, _ = tree(tmp_path)
    p = patterns(tmp_path, "ok\nre:[bad\n")
    with pytest.raises(SystemExit) as e:
        main(["-p", p, "-o", str(tmp_path / "o"), str(a)])
    assert e.value.code == 2
    assert "patterns.txt:2: invalid regex" in capsys.readouterr().err
    assert not (tmp_path / "o").exists()
