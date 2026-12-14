# Workflow: talk-track

A technical talk track for one technology and one opportunity. The rules in
`AGENTS.md` and the claim-line rules in `prepare.md` apply.

- Reads: `facts/`, one opportunity
- Writes: `opportunities/O-NNNN/prep/talk-tracks/` only
- Templates in `.career-os/templates/`: the three `talk-track-*.md`

If you cannot write a file, show its path and full content and ask the user
to save it.

Only facts usable under `prepare.md` step 2 count.

## Choose the mode

| Mode | When | Folder |
|---|---|---|
| grounded | The user has approved, shareable facts about it | `grounded/` |
| knowledge | How the user would approach it | `knowledge/` |
| simulation | Practice telling a story that did not happen | `simulation/`, only on request |

With no eligible fact, never write a grounded claim: write the knowledge
version and say why.

## Steps

1. Take the next `T-NNNN` not used in any of the three folders.
2. Start from the template and keep all nine sections.
3. Grounded: claim lines only where approved facts support them; every other
   section says `> TBD:` and what is missing.
4. Knowledge: "I would". No fact references, no "I did". Put configuration
   and code examples here.
5. Simulation: keep the banner as the first line after the header. Use
   `[COMPANY]`, `[PROJECT]`, `[TECHNOLOGY]`, `[ENVIRONMENT]` and `[RESULT]`
   instead of names and numbers. No fact references. It never becomes a fact
   or a source.
6. Run the check as in `prepare.md` step 7, or say "not checked".
