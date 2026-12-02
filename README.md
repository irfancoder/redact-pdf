# redact

Truly redact text across many PDFs. `redact` reads a patterns file and, for every match in
every PDF, removes the text from the page content and draws a black `[REDACTED]` on a white
box in its place. The layout does not move. The same patterns are applied to the document
metadata (info dictionary and XMP).

## Install

### Homebrew

```sh
brew install irfancoder/tools/redact
redact --version
```

macOS. Update with `brew upgrade redact`. The formula installs `redact` with its own copy of
PyMuPDF, so nothing else on your system changes.

### From source

```sh
uv tool install .
redact --help
```

Needs Python 3.11+.

## Usage

```sh
redact -p patterns.txt -o out/ a.pdf b.pdf docs/     # write redacted copies to out/
redact -p patterns.txt --in-place docs/              # overwrite the originals
redact -p patterns.txt --dry-run docs/               # only report, write nothing
```

- Directories are searched recursively for `*.pdf`. A file argument goes to `out/<name>`; a
  file under a directory argument goes to `out/<dirname>/<path inside it>`.
- `-o` and `--in-place` are mutually exclusive; one is required unless `--dry-run` is given.
  With `--in-place`, files with no matches are not touched. With `-o`, they are still rewritten (fully, dropping old revisions) into the output.
- `--case-sensitive` turns off the default case-insensitive matching.

Example summary:

```
a.pdf: 3 matches
  John Smith  2
  re:\d{3}-\d{4}  1
Totals by pattern:
  John Smith  2
  re:\d{3}-\d{4}  1
1 files redacted, 0 skipped, 3 matches
```

"files redacted" counts files that were processed (not skipped), including those with no
matches.

## Patterns file

UTF-8, one pattern per line.

```
# comments and blank lines are ignored
John Smith
re:\d{3}-\d{4}
```

- A plain line matches that text; any run of whitespace in it matches any run of whitespace
  (including a line break).
- A line starting `re:` is a Python regular expression (the rest of the line, as written).
  Line breaks in the page read as a single space.
- An invalid regex, or a file with no patterns, stops the run with exit code 2 before any PDF
  is touched.

Two inputs whose output paths differ only by letter case (`Report.pdf` and `report.pdf`) are
treated as a collision on every platform, and the run stops with exit code 2. This keeps
case-insensitive file systems (macOS, Windows) from silently overwriting one output with the
other. Date entries (`CreationDate`, `ModDate`) in the info dictionary are left alone.

## Exit codes

- `0`: every file was processed.
- `1`: at least one file was skipped (no text layer, password needed, corrupt or not a PDF) or
  failed. Warnings go to stderr; the other files are still processed.
- `2`: usage or patterns error.

## What it does not cover

Plain text in page content and document metadata only. Not redacted: annotations, form
fields, bookmarks, text inside images (no OCR), text outside the visible page box, words
split by a hyphen across lines, and a match that spans two pages. Output is saved as a full
rewrite (never an incremental save), unencrypted.

## Licence

AGPL-3.0-or-later; see [LICENSE](LICENSE). [PyMuPDF](https://pymupdf.readthedocs.io), which
`redact` is built on, is licensed under the AGPL too.

`packaging/redact.rb` is the draft of the Homebrew formula kept in the tap
(`irfancoder/homebrew-tools`).
