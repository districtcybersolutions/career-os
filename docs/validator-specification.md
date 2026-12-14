# Claim-Reference Validator Specification

Status: decisions approved by the owner on 2026-12-13. Implemented. Tightened
after the implementation review and again after the targeted re-review the
same day; the second batch is not yet independently reviewed.
File: `template/.career-os/tools/claims.py`. Python 3.11 or later, standard
library only. Formats are in `record-formats.md`; expected results are in
`../tests/fixtures/cases.toml`.

A pass means the format was followed and references resolve to eligible,
unchanged approved records. It does not show that a statement is accurate
or true.

## Commands

```text
claims.py check   --workspace DIR [FILE...]    read-only
claims.py approve --workspace DIR F-NNNN       owner only
claims.py retire  --workspace DIR F-NNNN       owner only
```

## Inputs to `check`

- Records: every `*.md` in `facts/`; every `F-*.md` in `drafts/`. Other
  files in `drafts/` are proposed notes and are ignored. `recovery/` is
  never read.
- Sources: only those a record names.
- Documents: every `*.md` under `opportunities/*/prep/`, or only the named
  files, which must be under a `prep/` folder. All records are read anyway.

## Line endings and bytes

- A record or document may use LF, CRLF or both. A CR not followed by LF is
  invalid (V-01 in a record, V-06 in a document). No byte-order mark.
- A delimiter line is exactly `+++` before its line ending.
- For parsing and `approval_sha256`, treat CRLF as LF. Converting a record
  between LF and CRLF therefore keeps its approval.
- `source_sha256` and the SHA-256 reported for a document are over the raw
  bytes. Converting a source's line endings changes it (V-04).
- `approve` and `retire` keep every byte they do not have to change. A
  rewritten header line keeps its own ending; an added line uses the ending
  of the opening delimiter. The statement is copied unchanged.

## Record rules

| Rule | Fails when |
|---|---|
| V-01 | Not UTF-8; header missing, unclosed or not TOML; a required field absent or an extra field present for its status; a value of the wrong type or outside its list; `schema` not 1; status not fitting the folder; statement with nothing visible |
| V-02 | File name is not `F-NNNN.md` or differs from a readable `id`; or two records across `facts/` and `drafts/` claim one ID |
| V-03 | `approval_sha256` does not match an approved or retired fact |
| V-04 | For an approved or retired fact: `source` is not inside `profile/sources/`, or is missing, not a regular file, not UTF-8, without a visible character, or does not match `source_sha256` |
| V-05 | `supersedes` names an ID with no record in `facts/`, or itself; or a fact and the fact it supersedes are both approved |

A record failing V-01 skips V-03, V-04 and V-05. **V-02 still applies to
it.** A V-05 pair fails both records. A draft's source is checked at
approval, not by `check`.

A malformed `supersedes` or hash string is V-01. A well-formed `supersedes`
naming no record is V-05.

### Which IDs a record claims

- Its file name, when that is `F-NNNN.md`.
- Its `id`, when **reliably readable**: from the parsed header; or, if the
  header is not valid TOML, from exactly one line `id = "F-NNNN"` (spaces
  around `=` optional) in the header region. That region runs to the closing
  delimiter, or to the first blank line if there is none. With no opening
  delimiter, no such line or more than one, no `id` is read.

## Document rules

| Rule | Applies to | Fails when |
|---|---|---|
| V-06 | all | Header missing, unclosed or not TOML; unknown field or mode; mode not fitting the location; a fact ID anywhere in the header |
| V-07 | grounded | A non-blank line is not a claim, listed heading or marked note; or is a `[label]:` definition; or holds any of: a code fence, raw HTML, a character reference, a backslash escape, Markdown formatting (`*`, `_`, `~`, backtick), a link or image, an invisible or filler character, or a disguised fact ID |
| V-08 | grounded, analysis | Any ID, written plainly or disguised, is unknown, a draft, retired or failing V-01 to V-05 |
| V-09 | grounded | Any ID, written plainly or disguised, is a `private` fact |
| V-10 | simulation, knowledge | Any fact ID, written plainly or disguised; or a simulation without its banner |
| V-11 | grounded | Nothing but listed headings and blank lines |

A source is a `.md` or `.txt` file. Only a plain `[F-0001]` or
`[F-0001, F-0002]` can end a claim, but every ID written anywhere in a line,
bracketed or not, is validated under V-08 to V-10. The words before a final
reference need two letters in a row, so a checkbox is not a claim.

A document failing V-06 is not checked further. Judge each line after
trimming leading and trailing whitespace. A claim needs words before its
final reference; a bullet marker alone does not count. References elsewhere
in a line are validated too.

A fact ID counts only as a whole word: `QF-12345`, `F-00012` and `F-0001a`
are not IDs.

A character is **visible** if it is printable, not a space, not a combining
mark on its own, and not a blank glyph: U+034F, U+115F, U+1160, U+17B4,
U+17B5, U+180B to U+180F, U+2800, U+3164, U+FE00 to U+FE0F, U+FFA0 and
U+E0100 to U+E01EF. A statement or source with no visible character is
blank.

The words before a final reference need two **letters** in a row. A letter
is an uppercase, lowercase, titlecase or other letter (Unicode Lu, Ll, Lt,
Lo) that is not a superscript or subscript form and not a blank glyph.
Combining marks and modifier letters (Lm) are skipped, so Hindi vowel signs
and the Japanese long-vowel mark do not break a word. Numbers of any kind
(`23`, `²³`, `½`, `①`, `Ⅻ`) are not letters. This is a heuristic: it
refuses content with no letters, not content without meaning, so two
letters of nonsense still count.

### Grounded format

Grounded documents are a deliberately restricted format: a claim must be
plain, visible text. Anything that could hide words or rebuild an ID is
refused, not interpreted. Allowed: ordinary Unicode text, including `&` as
in R&D, `<` before a space or digit, and `->`; plain brackets such as `[x]`
or `[Backups]`; a leading `* ` list marker; the listed headings and marked
notes; and literal references. Refused anywhere in a line, notes included
(V-07):

| Construct | Matched as |
|---|---|
| Raw HTML, comments, autolinks, `<placeholders>` | `<` followed by a letter, `!`, `?` or `/` |
| Character references | `&#` or `&name;` |
| Backslash escapes | `\` before ASCII punctuation |
| Emphasis, code, strikethrough | `*` (except a leading `* `), `_`, `~`, backtick |
| Links and images | `](`, `![` or `][` |
| Invisible characters | Format characters (Unicode Cf) other than the joiners U+200C and U+200D, which some scripts need; the blank glyphs above |
| Disguised fact IDs | See "Shown text" |

These are text patterns, so they also refuse harmless uses such as
`snake_case`, `~40%` or a backtick. Write those in words. Other modes keep
full Markdown.

### Shown text (approximate)

To find IDs that a viewer would show but the raw text hides, each line of
every document is also read in four derived forms:

- **flattened:** character references decoded and invisible characters
  removed. Each backslash, `*`, `_`, `~` and backtick becomes a formatting
  boundary rather than being deleted. An ID may have boundaries between its
  characters (`**F**-0001`, `F\-0001`); a boundary beside it separates it
  from the next letter, so `A_F-0001` contains the ID `F-0001`, while
  `AF-0001` does not. Nothing else is changed, so no text can drop out of
  the scan.
- **literal:** the same, but character references are left as written, as
  a viewer shows them inside inline code: `` `A&zwnj;F-0001` `` shows
  `;F-0001`.
- **ID characters:** the same, but a character reference (ending in `;`)
  becomes the character it stands for if that is `F`, `-` or a digit, and
  a formatting boundary otherwise. A reference can then complete an ID but
  never join or hide one, whether a viewer decodes it (outside code) or
  not (inside code): `` `A&zwnj;F`&#45;0001 `` contains `F-0001`.
- **shown:** HTML comments and tags removed first, then flattened. A tag
  begins `<` followed by a letter, `/`, `!` or `?`, as in the grounded
  format; `<5 … >` is text, not a tag.

The forms can disagree. An ID found in any of them and not in the raw line
is **disguised**:

- grounded: V-07, and also checked under V-08 and V-09;
- analysis: checked under V-08;
- knowledge and simulation: V-10.

A disguised ID never counts as a citation: only a literal final `[F-NNNN]`
ends a claim. Grounded documents do not rely on these forms: their format
refuses character references, escapes, formatting and HTML outright.

In analysis, knowledge and simulation documents, which keep Markdown,
detection is **approximate and best-effort**. It reports the disguises its
tests cover. It does not claim to find every way a viewer could display an
ID. None of these forms is a Markdown renderer. A known residual case: an
ID-character reference shown literally inside inline code next to the ID, as
in `` `&#70;F`&#45;0099 ``, which shows `&#70;F-0099`. No form contains
`F-0099` with a break before it, so it is not reported. In a grounded
document the same text fails V-07, because the format refuses character
references and code. Detection reads one line at a time, so a construct
split across lines (an HTML comment, for instance) is not seen. It does not
cover renderer extensions (`^`, `==`, math) or how fonts draw text. It can
also report an ID where a viewer would show none, such as `F\-0001` inside a
code block, or `A&zwnj;F-0001` outside one.

The check reads text with simple patterns and does not promise how any
viewer displays a document. A pass means the format was followed and the
references resolve. It says nothing about whether a claim means what its
fact says (semantic accuracy) or whether it happened (factual truth).
Review the raw text against the cited facts.

## Document results

| Status | When |
|---|---|
| passed | Grounded, at least one claim, no finding |
| not-applicable | Grounded, no claim, at least one note, no finding |
| not-line-checked | Simulation, knowledge or analysis, no finding |
| failed | Any finding in this document |
| could-not-check | Cannot be opened or is not UTF-8 |

A document's status depends only on its own findings. A record problem
elsewhere still makes the run fail.

## Exit codes of `check`

In this order:

1. **2** if anything could not be checked: a record, preparation document or
   managed folder that cannot be looked up, opened, read or listed (by the
   first or the second listing); a link or non-regular file where a record
   or document is expected; a non-UTF-8 document; a change during the check;
   bad usage; no workspace. A non-UTF-8 record (V-01) and an evidence source
   that is missing, unreadable, linked, outside `profile/sources/`, empty or
   changed (V-04) are findings instead: rule 2 below, exit 1.
2. **1** if there is any finding.
3. **0** if at least one grounded document passed.
4. **2** otherwise: there was no grounded claim to check.

## Output

Each finding: path, rule ID, plain-language reason. Each document: path,
SHA-256 of the bytes read, status. Then counts, and always:

> Structural check only. It does not show that any statement is accurate or
> true.

Never print the content of `private` facts in findings. Never write a pass
into a file.

## Paths

`--workspace` is required. Validate an ID before building a path from it.
Resolve each path and require it to stay in its expected folder. A symlinked
record, document or managed folder is a path violation (exit 2). A source
that is a symlink or lies outside `profile/sources/` is a V-04 finding, and
must not be read.

A named file is refused if its path has `..` or a trailing slash. Records,
sources and documents are opened one folder at a time without following
links, starting at the top of the filesystem, so a link swapped in after the
workspace path is resolved is not used. This needs Linux or macOS.

Documents are listed through open folder handles, without following links.
After reading, records and documents are listed again (named files: records
only). A difference, or a problem that only the second listing meets (such
as a link that appeared), is "could not check" (exit 2). This notices files
added, removed or renamed, not one edited after it was read.

A header that is not one `key = value` per line is V-01. A blank line, for
the ID scan, includes one holding only spaces.

## `approve`

1. Require an interactive terminal on input and output.
2. Require the draft to pass V-01 and V-02; no file of that ID in `facts/`;
   an eligible source; and any superseded fact already retired and valid (V-01, V-02).
3. Show the header, statement and source path, and the source text when it
   is under 40 lines.
4. Ask the user to type the ID. Anything else cancels.
5. Repeat every check in step 2 and re-read draft and source. If anything
   fails or changed, stop.
6. Set `status`, `source_sha256`, `approved_on`, `approval_sha256`.
7. Write to a temporary file in `facts/`, flush, `fsync`, then publish it
   with a hard link, which never overwrites.
8. Move the draft into `recovery/` with one rename, as
   `recovery/F-NNNN.draft.md`, or `F-NNNN.draft-2.md` and so on if that
   name is taken. Create `recovery/` (mode 700) if needed. Never overwrite
   or delete anything in `recovery/`. If interrupted before the move, V-02
   reports the duplicate.
9. Read the moved file back and compare it with the draft that was
   approved. Same: print the fact and where the draft is kept, exit 0.
   Different: the draft was changed after approval; say so, name the kept
   file and exit 2. Cannot be read back: say the fact was approved and the
   draft moved, name the kept file, say it is unverified, exit 2. The same
   if Ctrl-C interrupts this step. Ctrl-C during step 8: say the fact was
   approved and the draft is in `drafts/` or `recovery/`, exit 2.

Approval reads only the copy it has just moved, and only to compare it.
`check`, `retire` and the record inventory never read `recovery/`. Its
copies are the owner's to delete once they are no longer needed.

## `retire`

Require a terminal, an approved fact passing V-01, and the typed ID. Before
changing anything, evaluate V-03 and V-04 on the record as it is.

- **Intact:** set `status`, `retired_on` and a new `approval_sha256`.
- **Damaged** (either fails): show the failure and warn. Set only `status`
  and `retired_on`. Leave `approval_sha256` and `source_sha256` untouched,
  so `check` keeps reporting the damage.

Replace the file atomically. First keep the current file as a hard link,
`facts/.F-NNNN.md.<random>.previous`. Remove it only when the new content
reads back as written **and** the kept file still holds what was approved for
retirement. Otherwise exit 2 and name the kept file. To clear a damaged record, restore the approved
record and source from backup, then retire it. Until then `check` exits 1.

Exit codes of `approve` and `retire`: 0 done; 1 refused or cancelled; 2
could not run, including a linked, missing or unreadable managed folder or
record that stops the workspace being checked. A refusal or a failure before
publication leaves every record and source unchanged. After publication:

- `approve` cannot move the draft to `recovery/` (a linked or unusable
  folder, no free name): exit 2; the draft stays in `drafts/`; the message
  says to compare and delete it; V-02 reports both until then.
- `approve` finds the moved draft differs from what was approved, or
  cannot read it back: exit 2, prints "APPROVED, NEEDS YOUR ATTENTION",
  names the kept file in `recovery/` and says to compare.
- The published file does not read back as written: exit 2 and says what to
  restore or delete. A temporary file that cannot be removed
gets a warning, and `check` ignores it. Ctrl-C at the prompt changes
nothing. During steps 8 and 9 of `approve` it is reported as above. At any
other moment the message says the change may have been made and to look in
`facts/`, `drafts/` and `recovery/`.

## Operating assumptions and recovery

- One owner, one machine, a local filesystem. Not a sync folder, network
  drive or `/mnt/` drive.
- One `approve` or `retire` at a time, and no assistant or editor writing to
  the workspace while `check`, `approve` or `retire` runs.
- A backup exists before `retire` or an upgrade.

Nothing locks the files. An in-place edit or a substituted file during
publication is detected afterwards, not prevented. A file renamed over the
record in the instant between keeping the old link and replacing it is not
detected. After approval the draft is moved, not deleted, so an edit made
before the move is kept in `recovery/` and reported. A program still
writing through a file it already had open can change the recovery copy
after the comparison; that is not detected. Two `approve` commands taking
the same recovery name in the same instant could replace a recovery copy;
running one command at a time avoids this.

| Left behind | Meaning | What to do |
|---|---|---|
| `.F-NNNN.md.*.tmp` | Stopped before publishing | Delete it; run the command again |
| `.F-NNNN.md.*.previous` | Retirement stopped or could not be confirmed | Compare with `facts/F-NNNN.md`; keep the right one |
| The same ID in `drafts/` and `facts/` | Approval stopped before moving the draft | Compare, then delete the draft |
| `recovery/F-NNNN.draft*.md` | The draft as it was when approval moved it | If `approve` said to, compare with `facts/F-NNNN.md`. Delete it when no longer needed |

## Writing headers

The header is one `key = value` per line. Change or add only the lines for
`status`, `source_sha256`, `approved_on`, `retired_on` and
`approval_sha256`; keep every other byte; parse the result again before
saving it.

## Acceptance criteria

- Every case in `cases.toml` gives its exit code, rule set and statuses.
- Every rule has a test that fails if the rule is removed.
- AC-01: an empty fact folder, a gaps-only document and an empty grounded
  document never give exit 0.
- AC-12: retire then approve works; an edited fact, edited source or retired
  reference each fails.
- Retiring a damaged fact leaves its stored hashes unchanged and still
  reported.
- LF and CRLF copies of a record give the same digest, and writes preserve
  line endings.
- `check` changes no file. A cancelled or interrupted `approve` or `retire`
  leaves the original intact.
- Tests exist for symlinks, traversal, non-regular files and a draft changed
  after preview.
- No third-party import.

## Decisions approved by the owner (2026-12-13)

1. A bad `source` value is a V-04 finding, not a path violation.
2. V-11 is "nothing but listed headings and blank lines", so a badly formed
   line reports V-07 alone.
3. A non-UTF-8 record is V-01, a source V-04, a document could-not-check.
4. A damaged fact can be retired, but never with a new approval digest.
5. A record failing V-01 skips V-03 to V-05, not V-02.
6. LF and CRLF are accepted, as under "Line endings and bytes".
7. Malformed `supersedes` or hash strings are V-01; unknown IDs are V-05.
8. Grounded documents allow no Markdown link, image or reference-style link
   (V-07), with no Markdown parser added.
9. After the targeted re-review: grounded documents are plain visible text,
   with no character references, escapes, emphasis, code, strikethrough or
   invisible characters. Other modes keep Markdown. Disguised IDs are found
   in all modes and never count as citations.
10. `approve` moves the draft to `recovery/` and compares it. It never
    deletes or overwrites a recovery copy.

## Open questions

- Is typing each ID tolerable when first importing dozens of facts?
- May two approved facts supersede the same retired fact? Not restricted.
- Python 3.11 is the stated minimum, but only 3.14 is installed here.
