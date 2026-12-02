import pytest

from redact.files import UsageError, collect_inputs


def touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


def test_output_paths_mirror_inputs(tmp_path):
    a = touch(tmp_path / "a.pdf")
    b = touch(tmp_path / "docs" / "sub" / "b.pdf")
    out = tmp_path / "out"
    jobs = collect_inputs([a, tmp_path / "docs"], out, False)
    assert {j.src: j.dest for j in jobs} == {
        a: out.resolve() / "a.pdf",
        b: out.resolve() / "docs" / "sub" / "b.pdf",
    }


def test_dir_searched_recursively_case_insensitive_ext(tmp_path):
    touch(tmp_path / "d" / "x.PDF")
    touch(tmp_path / "d" / "n" / "y.pdf")
    touch(tmp_path / "d" / "z.txt")
    jobs = collect_inputs([tmp_path / "d"], tmp_path / "o", False)
    assert sorted(j.src.name for j in jobs) == ["x.PDF", "y.pdf"]


def test_colliding_outputs_rejected(tmp_path):
    a = touch(tmp_path / "one" / "a.pdf")
    b = touch(tmp_path / "two" / "a.pdf")
    with pytest.raises(UsageError, match="both map"):
        collect_inputs([a, b], tmp_path / "out", False)


def test_duplicate_inputs_deduped(tmp_path):
    a = touch(tmp_path / "a.pdf")
    jobs = collect_inputs([a, tmp_path / "." / "a.pdf", tmp_path], tmp_path / "out", False)
    assert len(jobs) == 1


def test_output_dir_inside_input_dir_excluded(tmp_path):
    touch(tmp_path / "in" / "a.pdf")
    touch(tmp_path / "in" / "out" / "in" / "a.pdf")
    jobs = collect_inputs([tmp_path / "in"], tmp_path / "in" / "out", False)
    assert [j.src.name for j in jobs] == ["a.pdf"]
    assert len(jobs) == 1


def test_missing_input_is_error(tmp_path):
    with pytest.raises(UsageError, match="not a PDF"):
        collect_inputs([tmp_path / "nope.pdf"], tmp_path / "o", False)
    touch(tmp_path / "t.txt")
    with pytest.raises(UsageError):
        collect_inputs([tmp_path / "t.txt"], tmp_path / "o", False)


def test_in_place_and_dry_run_destinations(tmp_path):
    a = touch(tmp_path / "a.pdf")
    assert collect_inputs([a], None, True)[0].dest == a
    assert collect_inputs([a], None, False)[0].dest is None


def test_destination_equal_to_source_rejected(tmp_path):
    a = touch(tmp_path / "a.pdf")
    with pytest.raises(UsageError, match="overwrite"):
        collect_inputs([a], tmp_path, False)


def test_case_only_collision_rejected(tmp_path):
    a = touch(tmp_path / "x" / "A.pdf")
    b = touch(tmp_path / "y" / "a.pdf")
    with pytest.raises(UsageError, match="both map"):
        collect_inputs([a, b], tmp_path / "out", False)


def test_symlink_pointing_outside_input_dir(tmp_path):
    target = touch(tmp_path / "elsewhere" / "a.pdf")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "link.pdf").symlink_to(target)
    (job,) = collect_inputs([tmp_path / "docs"], tmp_path / "out", False)
    assert job.dest == (tmp_path / "out" / "docs" / "link.pdf").resolve()
