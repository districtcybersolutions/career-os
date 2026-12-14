"""Regression tests for the 2026-12-13 targeted re-review.

IDs refer to research/career-os/targeted-rereview-reconciliation.md.
"""
import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from test_claims import CASES, ROOT, SCRIPT, Refused, WorkspaceTest, check, claims
from test_remediation import DocumentTest, Terminal, bash_blocks

GLOBALS = check.__globals__
KNOWLEDGE = "talk-tracks/knowledge/T-0009.md"
SIMULATION = "talk-tracks/simulation/T-0008.md"
BANNER = "> PRACTICE SIMULATION: hypothetical, not actual experience."
FILLERS = ("\u3164\u3164", "\uffa0\uffa0", "\u115f\u1160", "\u2800\u2800")


class GroundedFormatTests(DocumentTest):
    """RR-01 and R-01: grounded documents are plain, visible text."""

    def assert_rejected(self, lines):
        for line in lines:
            with self.subTest(ascii(line)):
                code, rules = self.result(line)
                self.assertEqual(code, 1)
                self.assertIn("V-07", rules)

    def test_encoded_references(self):
        self.assert_rejected([
            "I wrote a script &#91;F-000&#51;&#93; [F-0001]",
            "I wrote a script &#70;-0099 [F-0001]",
            "I wrote a script &#x46;-0003. [F-0001]",
            "I wrote a script &lsqb;F-0003&rsqb; [F-0001]",
            "I wrote a backup script. &#91;F-0001&#93;",
        ])

    def test_escaped_references(self):
        self.assert_rejected([
            r"I wrote a script F\-0003 [F-0001]",
            r"I wrote a script \[F-0003\] [F-0001]",
            r"I wrote a backup script. \[F-0001\]",
        ])

    def test_references_with_invisible_characters(self):
        self.assert_rejected([
            "I wrote a script F-\u200b0003 [F-0001]",
            "I wrote a script F\u2060-0003 [F-0001]",
            "I wrote a script F\u00ad-0003 [F-0001]",
            # Joiners are allowed in text (Persian, Indic) but not in an ID.
            "I wrote a script F-\u200c0003 [F-0001]",
            "I wrote a script F\u200d-0003 [F-0001]",
            "I wrote a backup script. [F-\u200d0001]",
        ])

    def test_references_split_by_formatting(self):
        self.assert_rejected([
            "I wrote a script F-00**03** [F-0001]",
            "I wrote a script F-00*03* [F-0001]",
            "I wrote a script F-00_03_ [F-0001]",
            "I wrote a script F-00`03` [F-0001]",
            "I wrote a script F-~~9~~0003 [F-0001]",
        ])

    def test_disguised_reference_never_supports_a_claim(self):
        # An eligible fact, written only in disguise, is not a citation.
        self.assert_rejected([
            "I wrote a backup script. F-00**01**",
            r"I wrote a backup script. F\-0001",
            "I wrote a backup script. &#70;-0001",
        ])

    def test_other_formatting_is_rejected(self):
        self.assert_rejected([
            "I **led** the migration. [F-0001]",
            "I wrote `backup.py`. [F-0001]",
            "I wrote it ~~alone~~. [F-0001]",
            "I wrote snake_case code. [F-0001]",
            "I wrote R&amp;D scripts. [F-0001]",
            r"I wrote 3\* scripts. [F-0001]",
            "> GAP: **Kubernetes**",
        ])

    def test_invisible_filler_claims(self):
        self.assert_rejected(
            [f"{filler} [F-0001]" for filler in FILLERS]
            + [f"- {filler} [F-0001]" for filler in FILLERS]
            + ["&#x3164;&#x3164; [F-0001]",
               "I wrote it\u200b. [F-0001]",
               "I wrote\u3164it. [F-0001]"])

    def test_legitimate_unicode_claims_pass(self):
        for line in ("Я написал скрипт резервного копирования. [F-0001]",
                     "我编写了备份脚本。 [F-0001]",
                     "मैंने बैकअप स्क्रिप्ट लिखी। [F-0001]",
                     "मैंने स्क्रिप्ट लिखी। [F-0001]",
                     "كتبت نص النسخ الاحتياطي. [F-0001]",
                     "من اسکریپت پشتیبان\u200cگیری را نوشتم. [F-0001]",
                     "I wrote R&D backup scripts for José and Zoë. [F-0001]",
                     "I wrote scripts for Jose\u0301. [F-0001]",
                     "* I wrote a backup script. [F-0001]",
                     "1. I wrote a backup script (Python). [F-0001, F-0002]",
                     "I wrote it in C:\\Users\\me. [F-0001]",
                     "I cut the run time to <5 minutes. [F-0001]",
                     "> GAP: Kubernetes."):
            with self.subTest(line):
                self.assertEqual(self.result(line), (0, set()))


class DisplayedReferenceTests(DocumentTest):
    """RR-01: other modes keep Markdown; disguised IDs are still found."""

    DISGUISED = ("&#70;-0001", "&#x46;-0001", r"F\-0001", "F-00**01**",
                 "F-00_01_", "F-\u200b0001", "F-<span></span>0001",
                 "F-<!-- x -->0001")

    def rules_of(self, relative, header, body):
        path = self.write_document(relative, header, body)
        return check(self.ws, [str(self.ws / path)]).rules()

    def test_knowledge_and_simulation_find_disguised_ids(self):
        for text in self.DISGUISED:
            with self.subTest(ascii(text)):
                self.assertEqual(self.rules_of(
                    KNOWLEDGE, 'mode = "knowledge"', f"I would do it {text}"),
                    {"V-10"})
                self.assertEqual(self.rules_of(
                    SIMULATION, 'mode = "simulation"',
                    f"{BANNER}\nI did it {text}"), {"V-10"})

    def test_analysis_checks_disguised_ids(self):
        self.assertEqual(self.rules_of(
            "notes.md", 'mode = "analysis"', "Compare &#70;-0099 here."),
            {"V-08"})

    def test_rich_markdown_stays_allowed_outside_grounded(self):
        body = ("## Approach\n\nI would use **Terraform** and `aws iam`, "
                "set `max_session_duration`, see [docs](https://example."
                "invalid), ~~skip~~ nothing, and R&amp;D \\*notes\\*.\n"
                "```bash\necho ok\n```")
        self.assertEqual(self.rules_of(KNOWLEDGE, 'mode = "knowledge"', body),
                         set())
        self.assertEqual(self.rules_of(
            "notes.md", 'mode = "analysis"', body + "\nSee [F-0001]."), set())


class VisibleStatementTests(WorkspaceTest):
    """R-12: a statement or source made only of fillers was accepted."""

    def draft_with(self, statement):
        path = self.write_draft()
        path.write_text(path.read_text().replace(
            "I wrote unit tests.", statement), encoding="utf-8")

    def test_filler_only_statement_is_invalid(self):
        for statement in (*FILLERS, "\u034f", "\u0301\u0301", "\u3164 \u200b"):
            with self.subTest(ascii(statement)):
                self.draft_with(statement)
                self.assertEqual(check(self.ws).rules(), {"V-01"})
                with self.assertRaises(Refused):
                    self.run_approve()

    def test_filler_only_source_is_refused(self):
        self.write_draft(source="profile/sources/S-0002.md")
        for text in FILLERS:
            with self.subTest(ascii(text)):
                (self.ws / "profile/sources/S-0002.md").write_text(
                    text + "\n", encoding="utf-8")
                with self.assertRaisesRegex(Refused, "empty"):
                    self.run_approve()

    def test_legitimate_unicode_statements_are_accepted(self):
        for statement in ("मैंने टेस्ट लिखे।", "我写了测试。", "José",
                          "Jose\u0301", "R&D"):
            with self.subTest(statement):
                self.draft_with(statement)
                self.assertEqual(check(self.ws).findings, [])


class SecondListingTests(WorkspaceTest):
    """R-06: a problem seen only by the second listing was discarded."""

    def on_call(self, name, number, change):
        """Run `change` just before call `number` of the validator's `name`."""
        real, calls = GLOBALS[name], []

        def wrapper(*args, **kwargs):
            calls.append(True)
            if len(calls) == number:
                change()
            return real(*args, **kwargs)

        return mock.patch.dict(GLOBALS, {name: wrapper})

    def test_link_that_appears_only_in_the_second_listing(self):
        prep = self.ws / "opportunities/O-0001/prep"
        # find_documents runs twice; the second run is the second listing.
        with self.on_call(
                "find_documents", 2,
                lambda: (prep / "evil.md").symlink_to(prep / "fit.md")):
            report = check(self.ws)
        self.assertEqual(report.exit_code(), 2, report.problems)
        self.assertIn("symbolic link", " ".join(report.problems))

    def test_record_folder_linked_only_in_the_second_listing(self):
        (self.ws / "drafts/F-0006.md").unlink()
        self.assertEqual(check(self.ws).exit_code(), 0)
        empty = self.top / "empty"
        empty.mkdir()

        def swap():
            (self.ws / "drafts").rename(self.top / "moved")
            (self.ws / "drafts").symlink_to(empty)

        # Records are first listed by load_records; listed_records is the
        # second listing.
        with self.on_call("listed_records", 1, swap):
            report = check(self.ws)
        self.assertEqual(report.exit_code(), 2, report.problems)

    def test_unchanged_workspace_still_passes(self):
        report = check(self.ws)
        self.assertEqual((report.exit_code(), report.problems), (0, []))


def run_main(workspace, command, fact_id, typed=""):
    printed = Terminal()
    with mock.patch("sys.stdin", Terminal(typed)), \
            contextlib.redirect_stdout(printed):
        code = claims["main"]([command, "--workspace", str(workspace), fact_id])
    return code, printed.getvalue()


class MissingFolderTests(WorkspaceTest):
    """R-13: a missing facts/ or drafts/ exited 1 instead of 2."""

    def run_main(self, command, fact_id, typed=""):
        return run_main(self.ws, command, fact_id, typed)

    def test_missing_required_folder_exits_2(self):
        for command, fact_id, folder in (("retire", "F-0001", "facts"),
                                         ("approve", "F-0050", "drafts")):
            with self.subTest(command=command, folder=folder):
                shutil.rmtree(self.ws)
                shutil.copytree(CASES / "valid", self.ws)
                self.write_draft()
                shutil.rmtree(self.ws / folder)

                code, printed = self.run_main(command, fact_id,
                                              fact_id + "\n")

                self.assertEqual(code, 2, printed)
                self.assertIn("could not run", printed)

    def test_missing_record_in_a_present_folder_is_still_a_refusal(self):
        self.assertEqual(self.run_main("approve", "F-0099")[0], 1)
        self.assertEqual(self.run_main("retire", "F-0099")[0], 1)


class DraftRecoveryTests(WorkspaceTest):
    """R-07: approval deleted a draft that changed after its last comparison."""

    CORRECTION = "A later correction.\n"

    def files_holding(self, text):
        return sorted(str(path.relative_to(self.ws))
                      for path in self.ws.rglob("*") if path.is_file()
                      and text in path.read_text(errors="replace"))

    def edit_before(self, operation, draft):
        """Patch os.<operation> to append to the draft just before it runs."""
        real = getattr(os, operation)

        def edited(source, *args, **kwargs):
            if source == draft.name and draft.exists():
                with open(draft, "a") as stream:
                    stream.write(self.CORRECTION)
            return real(source, *args, **kwargs)

        return mock.patch(f"os.{operation}", edited)

    def test_late_edit_is_kept_and_reported(self):
        draft = self.write_draft()
        with self.edit_before("unlink", draft), \
                self.edit_before("rename", draft):
            with self.assertRaisesRegex(OSError, "Compare"):
                self.run_approve()

        self.assertEqual(len(self.files_holding(self.CORRECTION)), 1)
        self.assertNotIn(self.CORRECTION,
                         (self.ws / "facts/F-0050.md").read_text())
        self.assertNotIn("Approved: facts/F-0050.md", self.output)

    def test_clean_approval_keeps_a_recovery_copy(self):
        original = self.write_draft().read_bytes()

        self.run_approve()

        self.assertFalse((self.ws / "drafts/F-0050.md").exists())
        self.assertEqual(
            (self.ws / "recovery/F-0050.draft.md").read_bytes(), original)
        self.assertIn("Approved: facts/F-0050.md", self.output)
        self.assertIn("recovery/F-0050.draft.md", " ".join(self.output))
        report = check(self.ws)
        self.assertEqual((report.exit_code(), report.findings), (0, []))

    def test_recovery_files_are_not_records(self):
        recovery = self.ws / "recovery"
        recovery.mkdir()
        shutil.copy(self.ws / "facts/F-0001.md", recovery / "F-0001.md")
        shutil.copy(self.ws / "drafts/F-0006.md", recovery / "F-0006.md")
        (recovery / "F-0099.md").write_text("not a record\n")
        before = check(self.ws)

        self.write_draft()
        self.run_approve()

        after = check(self.ws)
        self.assertEqual(before.findings, [])
        self.assertEqual((after.exit_code(), after.findings), (0, []))

    def test_recovery_collisions_never_overwrite(self):
        recovery = self.ws / "recovery"
        recovery.mkdir()
        for name in ("F-0050.draft.md", "F-0050.draft-2.md"):
            (recovery / name).write_text(f"kept {name}\n")
        original = self.write_draft().read_bytes()

        self.run_approve()

        for name in ("F-0050.draft.md", "F-0050.draft-2.md"):
            self.assertEqual((recovery / name).read_text(), f"kept {name}\n")
        self.assertEqual((recovery / "F-0050.draft-3.md").read_bytes(),
                         original)
        self.assertIn("recovery/F-0050.draft-3.md", " ".join(self.output))

    def test_unusable_recovery_folder_keeps_the_draft(self):
        outside = self.top / "outside"
        outside.mkdir()
        (self.ws / "recovery").symlink_to(outside)
        draft = self.write_draft()

        with self.assertRaisesRegex(OSError, "drafts/F-0050.md"):
            self.run_approve()

        self.assertTrue(draft.exists())
        self.assertTrue((self.ws / "facts/F-0050.md").exists())
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(check(self.ws).rules(), {"V-02"})

    def test_exit_code_and_message_say_approval_needs_attention(self):
        draft = self.write_draft()
        with self.edit_before("rename", draft), \
                self.edit_before("unlink", draft):
            code, printed = run_main(self.ws, "approve", "F-0050", "F-0050\n")
        self.assertEqual(code, 2, printed)
        self.assertIn("approved", printed.lower())
        self.assertIn("recovery/", printed)


class InterruptedRecoveryTests(WorkspaceTest):
    """R-07: a process killed while setting the draft aside loses nothing."""

    def killed(self, patch):
        code = textwrap.dedent("""\
            import os, runpy
            claims = runpy.run_path({script!r})
            {patch}
            claims["approve"]({ws!r}, "F-0050", lambda _: "F-0050",
                              lambda *_: None)
            """).format(script=str(SCRIPT), patch=patch, ws=str(self.ws))
        return subprocess.run([sys.executable, "-B", "-c", code]).returncode

    def test_killed_before_the_draft_is_moved(self):
        original = self.write_draft().read_bytes()

        self.assertEqual(self.killed(
            "os.rename = lambda *a, **k: os._exit(9)"), 9)

        self.assertEqual((self.ws / "drafts/F-0050.md").read_bytes(), original)
        self.assertEqual(check(self.ws).rules(), {"V-02"})

    def test_killed_after_the_draft_is_moved(self):
        original = self.write_draft().read_bytes()

        self.assertEqual(self.killed(
            "real = os.rename\n"
            "def rename(*a, **k):\n"
            "    real(*a, **k)\n"
            "    os._exit(9)\n"
            "os.rename = rename"), 9)

        self.assertFalse((self.ws / "drafts/F-0050.md").exists())
        self.assertEqual(
            (self.ws / "recovery/F-0050.draft.md").read_bytes(), original)
        report = check(self.ws)
        self.assertEqual((report.exit_code(), report.findings), (0, []))


class ShellStatusTests(unittest.TestCase):
    """R-10: a README block that failed still returned 0."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        stubs = self.home / "stub-bin"
        stubs.mkdir()
        (stubs / "date").write_text("#!/bin/sh\necho 2026-12-13-0900\n")
        (stubs / "date").chmod(0o755)
        # Git outside a repository: setup accepts only this exact answer.
        (stubs / "git").write_text(
            "#!/bin/sh\necho 'fatal: not a git repository (or any of the "
            "parent directories): .git' >&2\nexit 128\n")
        (stubs / "git").chmod(0o755)

    def status(self, block):
        return subprocess.run(
            ["bash", "-c", block], cwd=ROOT, capture_output=True,
            env={**os.environ, "HOME": str(self.home),
                 "PATH": f"{self.home / 'stub-bin'}:{os.environ['PATH']}"},
        ).returncode

    def section(self, title):
        # The complete block (F3-04); `git` is a stub reporting "outside".
        return bash_blocks(ROOT / "README.md", title)[0]

    def parts(self):
        text = "".join(bash_blocks(ROOT / "README.md",
                                   "Backup, restore and upgrade"))
        backup, rest = text.split("# Restore", 1)
        restore, upgrade = rest.split("# Upgrade", 1)
        return backup, restore.split("\n", 1)[1], upgrade

    def upgrade(self):
        return self.parts()[2]

    def test_setup_blocks_fail_on_a_second_run(self):
        for title in ("1. Create your workspace", "Try the synthetic example"):
            with self.subTest(title):
                block = self.section(title)
                self.assertEqual(self.status(block), 0)
                self.assertNotEqual(self.status(block), 0)

    def test_backup_fails_when_the_folder_exists(self):
        (self.home / "career-workspace").mkdir()
        (self.home / "career-workspace/file").write_text("x\n")
        backup = self.parts()[0]
        self.assertEqual(self.status(backup), 0)
        self.assertNotEqual(self.status(backup), 0)

    def test_restore_fails_without_a_backup(self):
        (self.home / "career-workspace").mkdir()
        (self.home / "career-workspace/file").write_text("x\n")
        backup, restore, _ = self.parts()
        self.assertNotEqual(self.status(restore.replace("<folder>", "none")), 0)
        self.assertEqual(self.status(backup), 0)
        saved, = (self.home / "career-backups").iterdir()
        self.assertEqual(self.status(restore.replace("<folder>", saved.name)),
                         0)

    def test_upgrade_fails_without_a_workspace(self):
        self.assertNotEqual(self.status(self.upgrade()), 0)
        self.assertEqual(self.status(self.section("1. Create your workspace")),
                         0)
        self.assertEqual(self.status(self.upgrade()), 0)
