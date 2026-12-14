# Career OS

A local folder of Markdown records for interview preparation based on facts
you have approved, used with Claude Code or Codex.

**Status: 0.1.0 Preview.** Tested only with synthetic data on Linux (WSL2):
automated tests, interactive write-permission tests on both hosts, and
non-interactive behaviour evaluations. Read `SECURITY.md` before adding
real data, and use only sanitized, non-sensitive professional information.
MIT License (`LICENSE`).

**Preview limitation: technical depth.** In synthetic evaluation, grounded
preparation was personal and claim-accurate but below the project's
technical-depth target, and study guides list topics and practice scenarios
without worked answers. For depth, ask for knowledge-mode talk tracks on the
topics you need. In two synthetic runs on one topic, these met the depth
and usefulness targets in AI-assisted scoring (not scored by a person), but
both missed a provider caveat in their design. The validator does not check
technical content, and example code is illustrative and untested: verify
everything against current documentation and study beyond the kit. Utility
has not been compared with real preparation.

## Requirements

- Python 3.11 or later (tested on 3.14). No packages to install.
- Supported: Linux under WSL2 (tested: Ubuntu 26.04). Other Linux systems
  and macOS are untested. Native Windows is not supported.
- Claude Code (tested: 2.1.346) or Codex CLI (tested: 0.177.4), started with
  the commands in step 2, or any chat assistant with the validator run
  separately. See "Supported environments" in `SECURITY.md`.
- Git (tried: 2.53), for setup only: step 1 uses it to confirm the new
  workspace is not inside a Git working tree, and stops if it cannot. The
  validator, `claims.py`, needs only Python and its standard library; it
  never runs Git. The workspace is not a Git repository.

## 1. Create your workspace

Run from this folder.

```bash
W=~/career-workspace
if [ -e "$W" ]; then
  echo "STOPPED: $W already exists"; false
elif ! { cp -r template "$W" && mv "$W/workspace.gitignore" "$W/.gitignore"; }; then
  echo "STOPPED: the copy failed; delete $W and try again"; false
else
  answer=$(env -i HOME="$HOME" PATH="$PATH" LC_ALL=C \
    GIT_DISCOVERY_ACROSS_FILESYSTEM=1 \
    git -C "$W" rev-parse --is-inside-work-tree 2>&1) && status=0 || status=$?
  case "$status:$answer" in
    0:*) echo "STOPPED: $W is inside a Git working tree; move it outside"
       false ;;
    "128:fatal: not a git repository (or any of the parent directories): .git")
       echo "Created $W (outside Git)" ;;
    *) echo "STOPPED: could not check whether $W is inside Git ($answer)."
       echo "Setup needs Git: install or fix it, delete $W, run this again."
       false ;;
  esac
fi
```

The block reports "outside Git" only when Git exits with status 128 and
prints exactly the one line above (Git 2.53 in English, which `LC_ALL=C`
asks for). Git runs with only `HOME` and `PATH` from your environment, so
no inherited `GIT_*` setting can redirect or limit its search, and
`GIT_DISCOVERY_ACROSS_FILESYSTEM=1` makes it also look above mount points.
It changes no Git configuration. If Git is missing, or answers in any other
way, it stops.

To update a workspace that already exists, use "Upgrade" below.

## 2. Start an assistant in the workspace

```bash
cd ~/career-workspace
claude --permission-mode manual --strict-mcp-config   # should ask before writing
codex -s read-only -a never -c 'web_search="disabled"'  # you save its output
```

Do not use auto-accept or bypass modes. Codex cannot write here: it prints
each file and you save it at the path it names. Keep `web_search="disabled"`:
without it, Codex's built-in web search is available and was used from the
workspace in testing. Codex may print a notice that `-c` is deprecated; the
setting still applies. Neither assistant isolates your data: read "Privacy
limits" in `SECURITY.md` before adding real data.

## 3. Add your facts

1. Run `/career-setup` (Claude Code) or `$career-setup` (Codex).
2. Save your résumé as text in `profile/sources/`. Remove contact details
   and anything confidential first. With no résumé, answer the assistant's
   questions and move the note it writes into `profile/sources/`.
3. The assistant proposes one fact per file in `drafts/`. Check each against
   what really happened and edit it if needed.
4. In your own terminal, approve the ones that are true:

```bash
cd ~/career-workspace
python3 .career-os/tools/claims.py approve --workspace . F-0001
```

To go through every draft in turn (you still type each ID):

```bash
for f in drafts/F-*.md; do
  python3 .career-os/tools/claims.py approve --workspace . "$(basename "$f" .md)"
done
```

Approval moves each draft to `recovery/F-NNNN.draft.md` instead of deleting
it. If `approve` prints `APPROVED, NEEDS YOUR ATTENTION`, the draft changed
after you confirmed it: compare the recovery copy with the fact, and capture
anything missing as a new draft. Nothing reads `recovery/`. When you no
longer need a copy, delete it yourself:

```bash
rm recovery/F-0001.draft.md
```

## 4. Prepare for a job

Run `/career-prepare` or `$career-prepare` and paste the job description. The
workflow produces a fit assessment, STAR drafts and a study guide, then
offers talk tracks: ask for the ones you want. Then:

```bash
python3 -B .career-os/tools/claims.py check --workspace .
```

Exit code 0 means passed and 1 means findings. 2 is not a pass: no grounded
claim was checked, or something could not be checked. A pass is
structural only: compare every claim with the fact it cites yourself.

## 5. After real work

Run `/career-capture` or `$career-capture`. To correct a fact, retire the old
one and approve its replacement:

```bash
python3 .career-os/tools/claims.py retire --workspace . F-0001
```

## Backup, restore and upgrade

Do not let an assistant or editor change the workspace while you do these.

```bash
# Back up (the copy is private data too)
B=~/career-backups/$(date +%F-%H%M%S)
mkdir -p ~/career-backups &&
[ ! -e "$B" ] &&
cp -a ~/career-workspace "$B" &&
diff -r ~/career-workspace "$B" &&
echo "Backup verified: $B" || { echo "BACKUP FAILED: do not rely on $B"; false; }
```

Restore into a new folder. Put the backup's name in place of `<folder>`:

```bash
# Restore
B=~/career-backups/<folder>
R=~/career-workspace-restored
[ -d "$B" ] &&
[ ! -e "$R" ] &&
cp -a "$B" "$R" &&
diff -r "$B" "$R" &&
echo "Restore matches the backup: $R" || { echo "RESTORE FAILED: see above"; false; }
```

Then run `check` on the restored folder. It should give the same result as
before the backup. `diff` compares file contents, not permissions or dates.

Back up first, then upgrade from the new kit folder:

```bash
# Upgrade
W=~/career-workspace
cp -r template/.career-os/. "$W/.career-os/" &&
cp -r template/.agents/. "$W/.agents/" &&
cp -r template/.claude/. "$W/.claude/" &&
cp template/AGENTS.md template/CLAUDE.md "$W/" &&
echo "Upgraded $W" || { echo "UPGRADE FAILED: restore the backup"; false; }
```

An upgrade replaces only kit files. It does not remove files that a new
version no longer has.

## Try the synthetic example

```bash
W=~/career-os-synthetic
[ ! -e "$W" ] &&
cp -r template "$W" &&
mv "$W/workspace.gitignore" "$W/.gitignore" &&
cp -r examples/avery-quill/{profile,facts,drafts,opportunities} "$W/" &&
python3 -B "$W/.career-os/tools/claims.py" check --workspace "$W" ||
{ echo "STOPPED: $W already exists, or a step or the check failed"; false; }
```

## Contents

| Path | What it is |
|---|---|
| `template/` | Copied to create a private workspace |
| `examples/avery-quill/` | Synthetic persona and two opportunities |
| `tests/` | `python3 -B -m unittest discover -s tests` |
| `evals/` | What the assistants were observed to do |
| `docs/` | Record formats and validator specification |
| `LICENSE` | MIT License |
