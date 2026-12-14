# Tests

`fixtures/cases.toml` lists every case and its expected result. Each folder
in `fixtures/cases/` is a small synthetic workspace. Most are **deliberately
invalid**; never copy them into a real workspace.

Run `python3 -B -m unittest discover -s tests` from the kit folder. Tests
of `approve` and `retire` must work on a temporary copy of a case, never on the fixture itself. Symlink and
non-regular-file cases are not stored here, because they do not survive ZIP
files; create them inside a test.

`crlf-valid` and `source-line-endings-changed` contain CRLF on purpose. Do
not let an editor convert them. When a Git repository is created, mark
`tests/fixtures/**` as `-text`.
