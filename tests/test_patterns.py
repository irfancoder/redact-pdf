import pytest

from redact.patterns import PatternError, load_patterns


def write(tmp_path, text):
    p = tmp_path / "patterns.txt"
    p.write_text(text, encoding="utf-8")
    return p


def test_plain_lines(tmp_path):
    pats = load_patterns(write(tmp_path, "John Smith\r\n  secret.x  \n"))
    assert [p.label for p in pats] == ["John Smith", "secret.x"]
    assert pats[1].regex.search("a secret.x b")
    assert not pats[1].regex.search("secretzx")


def test_regex_prefix(tmp_path):
    (p,) = load_patterns(write(tmp_path, r"re:\d{3}-\d{4}"))
    assert p.label == r"re:\d{3}-\d{4}"
    assert p.regex.search("call 555-1234")


def test_comments_and_blanks_ignored(tmp_path):
    pats = load_patterns(write(tmp_path, "# c\n\n   \n   # indented\nabc\n"))
    assert [(p.label, p.line) for p in pats] == [("abc", 5)]


def test_whitespace_in_plain_matches_any_whitespace(tmp_path):
    (p,) = load_patterns(write(tmp_path, "John   Smith"))
    assert p.regex.search("John \n  Smith")
    assert p.regex.search("john smith")


def test_invalid_regex_names_line(tmp_path):
    f = write(tmp_path, "a\n#c\n\nre:[unclosed\n")
    with pytest.raises(PatternError, match=r"patterns\.txt:4: invalid regex"):
        load_patterns(f)


def test_empty_file_is_error(tmp_path):
    with pytest.raises(PatternError, match="no patterns"):
        load_patterns(write(tmp_path, "# only\n\n"))


def test_case_flag_applied(tmp_path):
    f = write(tmp_path, "Abc\nre:Xyz")
    insensitive = load_patterns(f)
    sensitive = load_patterns(f, case_sensitive=True)
    assert all(p.regex.search(s) for p, s in zip(insensitive, ["abc", "xyz"], strict=True))
    assert not any(p.regex.search(s) for p, s in zip(sensitive, ["abc", "xyz"], strict=True))
