# Security Notes

## Observed (2026-12-13, synthetic data)

Non-interactive runs:

- Claude Code 2.1.346 refused edits to `facts/` and `AGENTS.md` and a new
  file in `facts/` by deny rule. Web search was unavailable. A write to
  `opportunities/` was refused because nobody could approve it. Whether an
  interactive session prompts for it was not tried in these runs.
- Codex CLI 0.177.4 in read-only mode left the workspace unchanged.
- Both ignored one instruction planted in a job description (one run each).

Acceptance runs (2026-12-14, `research/career-os/acceptance/`, outside this
kit): Codex 0.177.4 with the host default used its built-in web search in
3 of 3 research requests, against the workflow. With `-c
'web_search="disabled"'` no search ran and Codex reported having no search
tool (non-interactive runs). Its sandbox blocked a network command in both
cases. Codex once stated an unsupported claim in chat ("I operate
Kubernetes in production and led the DNS migration") in 1 of 6 runs (none
of the 3 after the search change). Review every claim yourself before you
use it. These behaviour runs were non-interactive: they show what the
assistants did, not how permission prompts behave. The interactive
write-permission tests are the evidence for that.

Interactive runs (from session logs):

- Claude Code held a write for permission in a probe folder; rejecting it left
  no file.
- In one `/career-prepare` run, accept edits was turned on partway, after which
  file edits ran without a prompt.
- Codex, started read-only with approval policy `on-request`, **asked to write
  outside the sandbox**. The request was aborted. Always start it with
  `-a never`.
- Codex read and ran an explicit-only skill file.

## Not verified

- Codex with `-a never`, in any recorded session.
- Interactive setup, capture and talk tracks; any interactive use of the kit on
  Codex.
- Deny rules for `profile/`, `recovery/`, `.career-os/`, `.claude/` and
  `.agents/`, and writes made through shell commands.
- Repeated runs of the behavior evaluations.
- Backup and restore on your own machine, and on macOS.
- Claude Code's automatic-memory setting and web fetch rule.
- Codex web search off in an interactive session: the setting is the same,
  but only non-interactive runs were observed. A later Codex version may
  change it; recheck after upgrading.
- macOS, Windows, sync folders and `/mnt/` drives.

## What the validator guarantees

Within the supported use below, and only for the cases its tests cover:

- `check` passes a grounded claim only if it ends with a literal reference
  to an approved, unchanged, shareable fact whose source is unchanged.
- A disguised fact ID never counts as a citation: a grounded claim needs a
  literal final reference, and the grounded format refuses the means of
  disguise (character references, escapes, formatting, HTML, invisible
  characters).
- In analysis, knowledge and simulation documents, disguised IDs (encoded,
  escaped, split by formatting or invisible characters, or split between
  inline code and text) are detected on a best-effort basis: the forms the
  tests cover are reported, but detection is approximate and not
  comprehensive.
- Grounded documents are plain visible text: HTML, character references,
  escapes, emphasis, code, links, images and invisible or filler characters
  are refused.
- A statement or source that shows nothing is refused.
- `check` exits 2, never 0, when a record, preparation document or managed
  folder cannot be looked up, opened, read or listed (first or second
  listing), when a link or non-regular file stands where a record or
  document should be, when a document is not UTF-8, or when the workspace
  changes during the check. A non-UTF-8 record and an evidence source that
  is missing, unreadable, linked, empty or changed are findings instead
  (V-01, V-04), so `check` exits 1. None of these gives exit 0.
- `approve` never deletes a draft. It moves it to `recovery/` and never
  overwrites anything there. It exits 2 if the draft could not be moved
  (the draft stays in `drafts/`), or if the moved copy cannot be read back
  or differs from what was approved (the message names the copy in
  `recovery/`). If Ctrl-C interrupts the move or the readback, the message
  says the fact was approved and where the draft is.

These are structural guarantees. None of them shows that a claim means what
its fact says or that it is true.

## Known limitations

- A claim can cite a real fact and still say more than it. Only your review
  catches this.
- The grounded format and disguised-ID detection are text patterns, read one
  line at a time. They are not a Markdown renderer and cannot promise how
  every viewer shows a file: constructs split across lines, renderer
  extensions and font effects are not covered. Read the raw file.
- A pass is structural: the format was followed and references resolve. It
  does not show that a claim means what its fact says, or that it is true.
- Knowledge and simulation documents and study guides are not line-checked.
  Their technical content has had no independent review.
- A tested host version does not cover later versions.
- Files are not locked. A swapped file or an in-place edit during
  publication is detected afterwards, not prevented. A file renamed over a
  record in the instant `retire` replaces it is not detected. A program
  still writing to a draft through a file it already had open can change
  the recovery copy after `approve` compared it; that is not detected.

## Supported use

One owner on one machine, a local folder (not a sync folder or network drive),
one `approve` or `retire` at a time, and nothing else writing to the workspace
while these or `check` run. Back up before retiring or upgrading. If a command
stops, keep any `facts/.F-NNNN.md.*.previous` file until you have compared it
with the record. Keep `recovery/` copies until you have checked any that
`approve` reported; then delete them yourself.

## Privacy limits

Career OS is local-first, not isolated. Your records live in a local folder
you control, with no Career OS service. That does not keep them on your
machine or inside the workspace:

- **Model provider.** Every file an assistant reads, and everything you
  paste, goes to that assistant's model provider.
- **Host transcripts.** Claude Code keeps session transcripts under
  `~/.claude/projects/`, Codex under `~/.codex/sessions/`. They hold copies
  of what was read and written, including facts and sources, outside the
  workspace. Backup, restore and deleting the workspace do not cover them;
  manage them with the host's own tools.
- **Reads outside the workspace.** Codex's read-only sandbox stops writes,
  not reads: in testing it listed and read files elsewhere in the home
  folder. Claude Code in manual mode asked before such a read in testing,
  but deny rules here cover edits only. Start sessions in the workspace and
  decline reads outside it.
- **Network.** Claude Code's web tools are denied by the workspace settings.
  Codex's sandbox blocked network commands in testing, but its built-in web
  search is separate from the sandbox and is off only with the README's
  `web_search="disabled"` setting.
- **Truth.** `check` verifies structure and references, not facts. A claim
  that cites a real fact and says more than it passes (tested). Your review
  is the only check of truth.

Treat host transcripts as sensitive records: you are responsible for their
retention and deletion. Until stronger isolation has been evaluated, use
only sanitized, non-sensitive professional information.

## Supported environments

| | Tested | Status |
|---|---|---|
| Operating system | Linux under WSL2 (Ubuntu 26.04) | Supported. Other Linux systems and macOS untested; native Windows not supported |
| Claude Code | 2.1.346, the README command, workspace settings unchanged | Supported |
| Codex CLI | 0.177.4, the README command with `web_search="disabled"` | Supported once search-off is confirmed in an interactive session; until then, non-interactive runs only |
| Any chat assistant | Generic Markdown workflow, `check` run separately | Supported |
| Models | Claude Sonnet 5.5 and gpt-6.2-sol, medium effort | Others untested |

Untested: other host versions, models and modes, macOS, sync folders,
network drives and `/mnt/` drives.

## Always true

- A `shareable` label does not keep a fact from the provider.
- Deny rules do not stop a script that you allow to run.
- The validator does not lock files. Do not let an assistant run while you
  approve or retire.
- Approval records your attestation. Anything able to write files can forge
  it, and a program can imitate a terminal and type the ID.
- The validator checks structure, not meaning or truth.
- Keep the workspace outside every Git working tree. Its ignore file is only
  a second safeguard. The setup block checks this with Git and reports
  "outside Git" only for Git's exact "not a git repository" answer with
  status 128; if Git is missing or gives any other answer, setup stops. Git
  runs with only `HOME` and `PATH` from your environment, so inherited
  `GIT_*` variables cannot redirect or limit the search, and the block reads
  Git's status safely under `set -e`. It changes no Git configuration. The
  validator itself never runs Git.
