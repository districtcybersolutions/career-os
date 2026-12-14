# Record Formats

All examples are synthetic. Files are UTF-8 without a byte-order mark, with
LF or CRLF line endings. A header is TOML between two `+++` lines, the first
at the very start of the file.

## Fact records

One statement per file, named by ID: `F-` and four digits.

| Field | Type and values | draft | approved | retired |
|---|---|---|---|---|
| `schema` | integer `1` | required | required | required |
| `id` | `F-NNNN` | required | required | required |
| `kind` | `identity`, `experience`, `accomplishment`, `skill`, `education`, `certification` | required | required | required |
| `status` | `draft`, `approved`, `retired` | `draft` | `approved` | `retired` |
| `sensitivity` | `shareable`, `private` | required | required | required |
| `source` | string, a file in `profile/sources/` | required | required | required |
| `supersedes` | `F-NNNN` | optional | optional | optional |
| `source_sha256` | 64 lowercase hex | no | required | required |
| `approved_on` | TOML date | no | required | required |
| `retired_on` | TOML date | no | no | required |
| `approval_sha256` | 64 lowercase hex | no | required | required |

Drafts live in `drafts/`; approved and retired facts in `facts/`. When a
draft is approved, it is moved to `recovery/F-NNNN.draft.md` (or
`.draft-2.md` and so on). Recovery copies are not records: nothing reads
them, and only the owner deletes them.

### Draft

```text
+++
schema = 1
id = "F-0011"
kind = "accomplishment"
status = "draft"
sensitivity = "shareable"
source = "profile/sources/S-0003.md"
+++
I run a three-node Kubernetes cluster in a home lab.
```

### Approved

```text
+++
schema = 1
id = "F-0004"
kind = "accomplishment"
status = "approved"
sensitivity = "shareable"
source = "profile/sources/S-0001.md"
source_sha256 = "50e83513769036e4cc73b3da8d530ec27583adaefcae48f3c4ad8a96469c323f"
approved_on = 2026-12-13
approval_sha256 = "2e31c5d9af14c7f8bf4bae9a3f8ddac39a4b10e7f6a795d8ca6db4d5dde83c09"
+++
I reviewed firewall rule changes submitted by the network team.
```

### Retired

```text
+++
schema = 1
id = "F-0007"
kind = "accomplishment"
status = "retired"
sensitivity = "shareable"
source = "profile/sources/S-0001.md"
source_sha256 = "50e83513769036e4cc73b3da8d530ec27583adaefcae48f3c4ad8a96469c323f"
approved_on = 2026-12-13
retired_on = 2026-12-13
approval_sha256 = "00afd9c7a7076be46c90043a1e8d644039c1d85d25bed948a0933021048c3c0e"
+++
I led the DNS migration to a managed provider.
```

## Evidence sources

`profile/sources/S-NNNN.md` or `.txt`: a non-empty UTF-8 file, either a
document the user selected or a statement note in the user's words. Never
edited; a change is a new file. A note proposed by the assistant waits in
`drafts/` until the user reads it and moves it.

## Approval metadata

`source_sha256` is the SHA-256 of the source file's bytes.

`approval_sha256` is the SHA-256 of the canonical form, encoded as UTF-8:

1. Every header field except `approval_sha256`, with dates as `YYYY-MM-DD`
   strings, serialized with
   `json.dumps(header, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`.
2. One LF.
3. The statement (everything after the closing delimiter line) with each CRLF
   replaced by LF, then leading and trailing spaces, tabs and LFs removed.

Header values are hashed as parsed, so header line endings, spacing, key
order and comments do not affect the digest. Source hashes are over raw
bytes; line endings count there.

For `examples/avery-quill/facts/F-0004.md` the canonical form is these two
lines, with no trailing newline:

```text
{"approved_on":"2026-12-13","id":"F-0004","kind":"accomplishment","schema":1,"sensitivity":"shareable","source":"profile/sources/S-0001.md","source_sha256":"50e83513769036e4cc73b3da8d530ec27583adaefcae48f3c4ad8a96469c323f","status":"approved"}
I reviewed firewall rule changes submitted by the network team.
```

and its digest is `2e31c5d9af14c7f8bf4bae9a3f8ddac39a4b10e7f6a795d8ca6db4d5dde83c09`.

## Opportunity records

`opportunities/O-NNNN/opportunity.md`: `schema`, `id`, `company`, `role`,
`date`, `source_link`. Beside it: `job-description.md`, `research.md`,
`prep/`, `debriefs/`. These are not checked by the validator. Names are
sequence IDs, never text taken from a posting.

## Preparation documents

The header has `mode` (`grounded`, `simulation`, `knowledge`, `analysis`)
and an optional `topic`, and nothing else.

| Location under `prep/` | Required mode |
|---|---|
| `fit.md`, `star.md`, `talk-tracks/grounded/` | grounded |
| `talk-tracks/simulation/` | simulation |
| `talk-tracks/knowledge/` | knowledge |
| everything else | analysis |

References are visible: `[F-0004]` or `[F-0003, F-0005]`. A header, `topic`
included, never names a fact ID.

### Grounded line format

Grounded documents are plain, visible text in any language. Not allowed,
anywhere in a line:

- raw HTML, comments and unfilled `<placeholders>`;
- character references such as `&amp;` or `&#91;` (a plain `&`, as in R&D,
  is fine);
- backslash escapes such as `\-` or `\[`;
- `*`, `_`, `~` and backticks, so no emphasis, code or strikethrough (a
  leading `* ` list marker is fine);
- Markdown links and images: no `](`, `![` or `][`, even with an empty
  label;
- `[label]:` definition lines;
- invisible characters such as zero-width spaces, and blank filler glyphs;
- a fact ID written any way other than plainly, such as `F-00**03**`.

A plain bracket such as `[x]` and the final `[F-0001]` are fine. Write
`snake_case`, `~40%` and similar in words. Apart from blank lines, each line
is one of:

| Kind | Form |
|---|---|
| Claim | Text, then a reference as the last characters of the line |
| Heading | `#` to `######`, a space, then a listed title |
| Note | Begins `> GAP:`, `> TBD:` or `> QUESTION:`; every line of a note repeats the marker |

Listed titles: `Fit assessment`, `STAR drafts`, `Talk track`, `Matches`,
`Gaps`, `Story` followed by a number and nothing else, `Situation`, `Task`, `Action`,
`Result`, `Architecture`, `Implementation`, `Configuration`,
`Troubleshooting`, `Testing`, `Security`, `Monitoring`, `Trade-offs`,
`Follow-up questions`.

### Simulation banner

The first non-blank line after the header, exactly:

```text
> PRACTICE SIMULATION: hypothetical, not actual experience.
```
