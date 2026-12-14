# Changelog

## 0.1.0 Preview

- Workspace template, adapters and record templates.
- Setup, prepare, talk-track and capture workflows.
- Claim-reference validator: `check`, `approve` and `retire`.
- Synthetic persona, fixtures and tests.

After the 2026-12-13 implementation review:

- Grounded documents reject raw HTML, placeholders and definition lines.
- Grounded documents reject Markdown links, images and reference-style links.

After the 2026-12-13 targeted re-review:

- Grounded documents are plain visible text: no character references,
  escapes, emphasis, code, strikethrough or invisible characters.
- Disguised fact IDs are found in every mode and never count as citations.
- Filler-only statements, sources and claims are rejected; claims in
  scripts with vowel signs, such as Hindi, are accepted.
- `check` reports problems met only by its second listing.
- A missing `facts/` or `drafts/` makes `retire` or `approve` exit 2.
- `approve` moves the draft to `recovery/` and compares it, never deleting
  it; a late change exits 2 and is kept.
- README command blocks return non-zero when they fail.

After the 2026-12-13 focused re-review:

- Fact IDs are also looked for in a flattened form that deletes no text,
  so a `<5 … >` span can no longer hide a disguised ID.
- Claims need two real letters: numbers, superscripts and modifier letters
  alone are rejected.
- `approve` names the recovery copy when it was moved but could not be read
  back.
- The README setup block returns its real status, including the Git check.

After the 2026-12-13 verification of those corrections:

- A formatting character next to a fact ID no longer hides it
  (`A_F-0001`).
- Ctrl-C after approval says the fact was approved and where the draft is.
- Setup needs Git: it reports "outside Git" only when Git confirms it.
- A workspace that cannot be searched makes `check` exit 2, not crash.

After the 2026-12-13 recheck:

- Character references are also read as written, as inline code shows
  them, so `` `A&zwnj;F-0001` `` is found.
- Setup accepts only Git's exact "not a git repository" answer with status
  128 as "outside Git"; it also looks above mount points.

After the 2026-12-13 final verification:

- An ID split between inline code and text by character references is
  found. Detection outside grounded documents is documented as
  best-effort.
- Setup runs Git with only `HOME` and `PATH`, so inherited `GIT_*`
  variables cannot hide a working tree, and it works under `set -e`.
- Headers cannot name facts; fact IDs match whole words only.
- Blank-looking statements and sources are rejected.
- Unusable managed folders make `approve` and `retire` exit 2.
- `check` notices records or documents that change while it runs.
- `retire` keeps the replaced record until the new one is confirmed.
- Capture stops if the note was not moved; setup works without a résumé.
- Setup, backup and restore commands no longer copy into existing folders.

After the 2026-12-14 acceptance runs:

- The README starts Codex with `-c 'web_search="disabled"'`; without it,
  Codex's built-in web search was available and used from the workspace.
- `SECURITY.md` has a "Privacy limits" section: local-first is not
  isolation; model provider, host transcripts, reads outside the
  workspace, network and the validator's limit on truth.

After the 2026-12-14 owner decisions:

- `AGENTS.md` forbids web search from the workspace and says how to get
  company research from a separate session.
- `SECURITY.md` records the Codex unsupported-claim observation, the
  sanitized-information condition, transcript responsibility and supported
  environments.
- MIT License added. Copyright holder: District Cyber Solutions, LLC.
- Repository `.gitignore` for Python caches, virtual environments, editor
  files and local environment configuration.

Known limitation in the 0.1.0 preview:

- **Technical depth.** In synthetic evaluation, grounded preparation was
  personal and claim-accurate but below the project's technical-depth
  target, and study guides list topics and practice scenarios without
  worked answers. Knowledge-mode talk tracks, made on request, met the
  depth and usefulness targets in AI-assisted scoring in two synthetic runs
  on one topic (service account key rotation, Claude Code and Codex); they
  were not scored by a person. Both missed Google Cloud's caveat against
  storing service account keys in Secret Manager. The validator does not
  check technical content, and example code is illustrative and untested:
  verify it against current documentation. Utility has not been compared
  with real preparation; that comparison is deferred to real-world use.
