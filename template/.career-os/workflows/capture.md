# Workflow: capture

Record new or corrected facts after real work. The rules in `AGENTS.md`
apply.

- Reads: what the user states; `facts/`, `drafts/`, file names in
  `profile/sources/`
- Writes: `drafts/` only
- Templates in `.career-os/templates/`: `source-note.md`, `fact-draft.md`

If you cannot write a file, show its path and full content and ask the user
to save it.

## Steps

1. Ask what the user actually did. Ask whether they reviewed, implemented or
   led it, and what they can say about the result. Accept "I don't know".
2. Nothing comes from a simulation, knowledge answer, job description,
   feedback or your own suggestion. If practice brought real work to mind,
   the user states it again here in their own words.
3. Write the words unchanged to `drafts/S-NNNN.md` from `source-note.md`.
   Take a number that no file in `profile/sources/` or `drafts/` uses,
   whatever its extension. Leave out confidential details.
4. Draft facts from that note only, as in `setup.md` step 4, with
   `source = "profile/sources/S-NNNN.md"`.
5. **Correction:** give the replacement a new ID and add
   `supersedes = "F-NNNN"` naming the old one.
6. Give the user the steps to run themselves, from the workspace folder:

   ```bash
   [ ! -e profile/sources/S-NNNN.md ] &&
   mv -n drafts/S-NNNN.md profile/sources/ &&
   [ ! -e drafts/S-NNNN.md ] &&
   python3 .career-os/tools/claims.py retire --workspace . F-OLD &&
   python3 .career-os/tools/claims.py approve --workspace . F-NEW ||
   { echo "STOPPED: nothing after the failed step ran."; false; }
   ```

   Give the `retire` line only for a correction. Keep the chain as it is:
   `mv -n` can skip a move and still report success, so the third line checks
   that the note has left `drafts/`.

If it stops:

- `drafts/S-NNNN.md` is still there: a source of that name already exists, or
  the move failed. Use a new number.
- The note moved but `retire` or `approve` did not finish: do not repeat the
  move. Run `check`, then run only the command that is still needed. A
  retired fact stays retired until its replacement is approved.

## Interview debriefs

If the user describes an interview, save it from the `debrief.md` template in
`opportunities/O-NNNN/debriefs/`. It is not evidence.
