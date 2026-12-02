# build-check: GOAL-homebrew, Part A

## Environment

- Homebrew 7.0.18-31-g5673bd6 (homebrew-core revision 6f087c7ff98)
- macOS 15.7.9, arm64 (Apple silicon). The x86_64 wheel URLs and sha256s were copied from PyPI
  but not run here.
- `python@3.15` (3.15.2) was not installed before the check; brew installed it for the build.

## Tarball

`git archive --format=tar.gz --prefix=redact-pdf-0.1.0/ -o redact-pdf-0.1.0.tar.gz 54ba4b1`
(the commit holding the final `packaging/redact.rb`; later commits change only README and this file)
sha256 `a735f133df11f0d731e11f6af29b014d935877dd597df50448aec95786cae47e`.

## Commands and outcome

Throwaway tap: `brew tap-new --no-git local/redact-check`. `packaging/redact.rb` copied to its
`Formula/` with `url` replaced by `file://…/redact-pdf-0.1.0.tar.gz` plus that `sha256` (the draft
has no sha256).

| Step | Result |
|---|---|
| `brew install --build-from-source local/redact-check/redact` | OK, 152 files, 56.3MB, built in 5 s. |
| `redact --version` | `redact 0.1.0` |
| `ls "$(brew --prefix redact)/bin"` | `redact` (only) |
| `brew test local/redact-check/redact` | passes (exit 0): generates a PDF with `John Smith`, runs redact, asserts `[REDACTED]` present and `Smith` absent, asserts `--version` output |
| `brew audit --strict local/redact-check/redact` | no output, clean |
| `brew uninstall redact`, `brew untap local/redact-check` | OK; `redact` no longer on PATH |

Cleanup: `brew uninstall redact` removed `python@3.15` and `mpdecimal` itself (brew's own
autoremove of now-unused dependencies). `brew list --formula` after matches the list before.

## Fixes made while checking

1. First install failed: `uv_build` runs `shutil.which("uv-build")`, which is not on PATH during
   the build ("uv-build was not properly installed"). Fix: `ENV.prepend_path "PATH", libexec/"bin"`
   before `pip_install_and_link`.
2. First audit: `unless … ==` style → `if … !=`. Two other findings (`version` redundant, ordering)
   came from my test harness adding a `version` line for the `file://` tarball; the draft has none,
   and the harness no longer adds it.

The `:nounzip` + wheel-path approach worked first time; no fallback was needed. `python@3.15` works,
so no downgrade to 3.14. No `depends_on :macos` added (assumption left as in the plan).

## Acceptance criteria

1. LICENSE/metadata: met. `head -3 LICENSE` is the AGPL v3 header (661 lines). Wheel `METADATA` has
   `License-Expression: AGPL-3.0-or-later` and `License-File: LICENSE`; wheel contains
   `redact-0.1.0.dist-info/licenses/LICENSE`.
2. `--version`: met. `uv run redact --version` → `redact 0.1.0`; `tests/test_cli.py::test_version`.
3. Formula shape: met, `packaging/redact.rb` (class, virtualenv in libexec, pinned pymupdf
   1.27.2.3 wheels for both arches with sha256, only `bin/redact` linked per the `ls` above).
4. `test do`: met, `brew test` passes.
5. This file: met.
6. README: met, "Homebrew" and "From source" under Install, and a "Licence" section.
7. `uv run ruff check . && uv run ruff format --check . && uv run pytest`: all pass, 62 passed.

## Not verified

- The x86_64 formula path (no Intel machine).
- The real `v0.1.0` tarball URL and its sha256 (Part B, after the tag).
- `brew audit --strict` against the draft as written (no sha256), as opposed to the checked copy.
- /simplify: run by hand on the diff (the harness forbids starting subagents); nothing to apply.
