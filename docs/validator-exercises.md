# Validator Implementation Exercises

`claims.py` now exists. These exercises are optional, for anyone who wants
to rebuild it.

You write `claims.py` and its tests in `tests/`. Work in order. Each
exercise ends when the named fixture cases behave as `cases.toml` says for
the rules built so far. Ask an assistant to review or explain, not to write
the code. Record any AI help in the development log.

To test without leaving cache files in the template, run the script as a
subprocess, or use `python3 -B`.

## Stage 1: fixtures and read-only parser

| # | Exercise | Cases | Explain |
|---|---|---|---|
| E1 | Read `cases.toml` and one case folder; print what you find | all load | Why does `tomllib` need the file opened in binary mode? |
| E2 | Split header from statement; report V-01 | `record-*`, `approval-*`, `approved-in-drafts`, `supersedes-malformed` | Which failures does `tomllib` catch, and which must you? |
| E3 | Check IDs across folders (V-02) | `duplicate-id`, `duplicate-id-malformed`, `malformed-id-ambiguous`, `id-filename-mismatch` | Which real interruption creates a duplicate? |

## Stage 2: references and exit codes

| # | Exercise | Cases | Explain |
|---|---|---|---|
| E4 | Supersession (V-05) | `supersedes-*` | Why fail both records? |
| E5 | Document header and mode (V-06) | `document-*`, `simulation-in-grounded-folder` | Why stop after a V-06? |
| E6 | Grounded line format (V-07, V-11) | `claim-without-reference`, `reference-not-at-end`, `unlisted-heading`, `unlisted-heading-only`, `unmarked-quote`, `fenced-code`, `simulation-relabeled-grounded` | What can still hide in a note? |
| E7 | References by mode (V-08, V-09, V-10) | `*-reference`, `simulation-missing-banner` | Why is a draft not evidence? |
| E8 | Statuses, report and exit codes | `valid`, `gaps-only-no-facts`, `claims-with-no-facts`, `document-not-utf8` | Why is "nothing to check" not 0? |

## Stage 3: paths and edit detection

| # | Exercise | Cases | Explain |
|---|---|---|---|
| E9 | Canonical form and digest (V-03); first reproduce the worked example | `modified-*`, `retired-reactivated`, `retired-damaged-record`, `crlf-valid` | Why sort keys? What does the digest not prevent? |
| E10 | Source rules and path guards (V-04); add your own symlink and non-regular tests | `source-*`, `simulation-as-source`, `retired-damaged-source` | Why resolve before comparing paths? |

## Stage 4: approval and atomic writes

| # | Exercise | Cases | Explain |
|---|---|---|---|
| E11 | `approve`: preview, cancel, recheck, narrow header write | copies of `valid` | What is the gap between preview and write? |
| E12 | `retire`; then simulate a failure before `os.replace` | copies of `valid` | What does atomic replacement not cover? |

## Finish

1. Reproduce and debug at least one failure; write down the cause.
2. Run `inflated-claim` and `simulation-copied-into-sources`. Both exit 0.
   Explain why, and what has to catch them.
3. Compare your tests with the acceptance criteria in the specification.
