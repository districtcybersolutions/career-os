"""Regression and recovery tests for the 2026-12-13 implementation review.

IDs such as R-01 refer to
research/career-os/implementation-review-reconciliation.md.
"""
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from test_claims import (CASES, EXAMPLE, FIT, ROOT, SCRIPT, Refused, WorkspaceTest,
                         approve, check, claims, read_record, snapshot)

TEMPLATE = ROOT / "template"
WORKFLOWS = TEMPLATE / ".career-os/workflows"


class Terminal(io.StringIO):
    def isatty(self):
        return True


def bash_blocks(path, heading=None):
    """The fenced bash blocks of a Markdown file, or of one `##` section."""
    text = path.read_text()
    if heading:
        text = text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    return [textwrap.dedent(block) for block in
            re.findall(r"^[ \t]*```bash\n(.*?)^[ \t]*```", text, re.S | re.M)]


class DocumentTest(WorkspaceTest):
    def result(self, line):
        """(exit code, rules) with `line` added to the grounded fit document."""
        fit = self.ws / FIT
        original = fit.read_bytes()
        fit.write_bytes(original + line.encode() + b"\n")
        report = check(self.ws)
        fit.write_bytes(original)
        return report.exit_code(), report.rules()

    def write_document(self, relative, header, body):
        path = self.ws / "opportunities/O-0001/prep" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"+++\n{header}\n+++\n{body}\n")
        return f"opportunities/O-0001/prep/{relative}"


class HiddenTextTests(DocumentTest):
    """R-01: grounded validation passed lines a reader never sees."""

    def test_raw_html_is_not_a_grounded_line(self):
        for line in ("<!-- I wrote a backup script. [F-0001]",
                     "> TBD: <!--",
                     "<span hidden>I wrote it.</span> [F-0001]",
                     "I wrote <!-- and tested --> it. [F-0001]",
                     "<?hidden I wrote it [F-0001]",
                     "I wrote <technology>. [F-0001]"):
            with self.subTest(line):
                self.assertEqual(self.result(line), (1, {"V-07"}))

    def test_definition_lines_are_not_claims(self):
        for line in ("[I wrote a backup script]: [F-0001]",
                     "- [I wrote a backup script]: [F-0001]",
                     "[^note]: I wrote a backup script. [F-0001]"):
            with self.subTest(line):
                self.assertEqual(self.result(line), (1, {"V-07"}))

    def test_entities_that_show_nothing_are_not_words(self):
        self.assertEqual(self.result("&nbsp;&nbsp; [F-0001]"), (1, {"V-07"}))

    def test_ordinary_punctuation_stays_valid(self):
        # Before 2026-12-13 a link, a code span and `R&amp;D` passed here.
        # Grounded documents now allow none (MarkdownLinkTests and
        # test_rereview.GroundedFormatTests); the lines were rewritten.
        for line in ("I cut the run time to <5 minutes. [F-0001]",
                     "I kept retries < 3 and moved a -> b. [F-0001]",
                     "I wrote backup.py for the team (notes.md). [F-0001]",
                     "[Backups] I wrote the script. [F-0001]",
                     "Note [1]: I wrote the script. [F-0001]",
                     "- [x] I wrote a backup script. [F-0001]",
                     "I wrote R&D backup scripts. [F-0001]",
                     "> TBD: how often it ran, if more than > 1 a day"):
            with self.subTest(line):
                self.assertEqual(self.result(line), (0, set()))

    def test_filled_templates_pass_and_unfilled_placeholders_do_not(self):
        for name, target in (("fit.md", "fit.md"), ("star.md", "star.md"),
                             ("talk-track-grounded.md",
                              "talk-tracks/grounded/T-0009.md")):
            text = (TEMPLATE / ".career-os/templates" / name).read_text()
            path = self.ws / "opportunities/O-0001/prep" / target
            with self.subTest(name):
                path.write_text(re.sub(r"<[^>\n]+>", "detail", text))
                self.assertEqual(check(self.ws, [str(path)]).findings, [])
                if "> GAP: <" in text or "> QUESTION: <" in text:
                    path.write_text(text)
                    self.assertEqual(check(self.ws, [str(path)]).rules(),
                                     {"V-07"})


class MarkdownLinkTests(DocumentTest):
    """R-01b: a Markdown link or image can hide words in a grounded document.

    Found during the R-01 remediation. Grounded documents use a restricted
    format: no inline link, image or reference-style link, whether or not a
    given viewer would hide anything.
    """

    def assert_rejected(self, lines):
        for line in lines:
            with self.subTest(line):
                self.assertEqual(self.result(line), (1, {"V-07"}))

    def test_exact_bypass_found_during_remediation(self):
        self.assert_rejected(['- [](notes.md "I led it all.") [F-0001]'])

    def test_empty_label_links(self):
        self.assert_rejected([
            "- [](notes.md) I wrote a backup script. [F-0001]",
            "I wrote a backup script[](https://example.invalid/led-it). [F-0001]",
            "- [ ](notes.md) I wrote a backup script. [F-0001]",
        ])

    def test_text_hidden_in_link_titles(self):
        self.assert_rejected([
            'I wrote a backup script [.](x "and led the migration"). [F-0001]',
            "I wrote a backup script [.](x 'and led the migration'). [F-0001]",
            "I wrote a backup script [.](x (and led the migration)). [F-0001]",
            "I wrote a [backup script](x \"I led it all.\"). [F-0001]",
            # The title continues on the next line.
            '- [](notes.md "I led\nit all.") I wrote a backup script. [F-0001]',
            # The label starts on one line and the link closes on the next.
            '- [I wrote a backup\n](notes.md "and led it all.") [F-0001]',
        ])

    def test_images(self):
        self.assert_rejected([
            "![I led the migration](diagram.png) I wrote a script. [F-0001]",
            'I wrote a backup script ![](x.png "and led it"). [F-0001]',
            "I wrote a backup script ![I led it][logo]. [F-0001]",
            "I wrote a backup script ![I led it]. [F-0001]",
        ])

    def test_reference_style_links(self):
        self.assert_rejected([
            "I wrote a [backup script][led-it-all]. [F-0001]",
            "I wrote a [backup script][]. [F-0001]",
            "I wrote a backup script [and led it][F-0002]. [F-0001]",
            "I wrote a backup script [][F-0001]",
        ])

    def test_links_in_notes_are_rejected_too(self):
        self.assert_rejected([
            '> GAP: see [](notes.md "I led it all.")',
            "> TBD: [how often it ran](notes.md)",
        ])

    def test_reference_with_its_definition_is_rejected(self):
        self.assert_rejected([
            'I wrote a [backup script][r]. [F-0001]\n[r]: x "I led it all."',
        ])

    def test_legitimate_grounded_claims_still_pass(self):
        for line in ("I wrote a backup script in Python. [F-0001]",
                     "- I wrote a backup script and unit tests. [F-0001, F-0002]",
                     "- I wrote a backup script. [F-0001,F-0005]",
                     "[Backups] I wrote the script. [F-0001]",
                     "- [x] I wrote a backup script. [F-0001]",
                     "I indexed a[i] (sorted) in the script. [F-0001]",
                     "I wrote it! [F-0001]",
                     "I wrote the script (Python). [F-0001]",
                     "> GAP: Kubernetes (not in any fact)."):
            with self.subTest(line):
                self.assertEqual(self.result(line), (0, set()))
        report = check(self.ws)
        self.assertEqual(report.exit_code(), 0)
        self.assertEqual(report.statuses()[FIT], "passed")

    def test_links_stay_allowed_outside_grounded_documents(self):
        relative = self.write_document(
            "research-notes.md", 'mode = "analysis"',
            "See [the posting](https://example.invalid/job). [F-0001]")
        report = check(self.ws, [str(self.ws / relative)])
        self.assertEqual(report.findings, [])


class HeaderReferenceTests(DocumentTest):
    """R-02: fact IDs in a document header were never checked."""

    def test_header_cannot_name_a_fact(self):
        cases = {
            "grounded topic": ("fit.md", 'mode = "grounded"\n'
                               'topic = "Notes [F-0999] [F-0003]"',
                               "I wrote a backup script. [F-0001]"),
            "knowledge topic": ("talk-tracks/knowledge/T-0009.md",
                                'mode = "knowledge"\ntopic = "[F-0001]"',
                                "I would check the logs."),
            "comment": ("fit.md", 'mode = "grounded" # F-0999',
                        "I wrote a backup script. [F-0001]"),
            "escaped": ("fit.md", 'mode = "grounded"\ntopic = "F\\u002d0999"',
                        "I wrote a backup script. [F-0001]"),
        }
        for name, (relative, header, body) in cases.items():
            with self.subTest(name):
                document = self.write_document(relative, header, body)
                report = check(self.ws, [document])
                self.assertEqual(report.rules(), {"V-06"})
                self.assertEqual(report.statuses(), {document: "failed"})

    def test_ordinary_topic_is_accepted(self):
        for topic in ("Terraform networks", "Replacing part QF-12345"):
            with self.subTest(topic):
                document = self.write_document(
                    "fit.md", f'mode = "grounded"\ntopic = "{topic}"',
                    "I wrote a backup script. [F-0001]")
                self.assertEqual(check(self.ws, [document]).exit_code(), 0)


class WholeIdTests(DocumentTest):
    """R-11: part of a longer word was read as a fact ID."""

    def test_longer_words_are_not_references(self):
        for word in ("QF-12345", "PDF-2024", "F-00012", "F-0001a"):
            with self.subTest(word):
                document = self.write_document(
                    "talk-tracks/knowledge/T-0009.md", 'mode = "knowledge"',
                    f"I would order part {word}.")
                self.assertEqual(check(self.ws, [document]).findings, [])
                self.assertEqual(
                    self.result(f"I replaced part {word}. [F-0001]"), (0, set()))

    def test_whole_ids_are_still_found_next_to_punctuation(self):
        for line in ("> GAP: (F-0999).", "> GAP: sim-F-0999",
                     "> GAP: F-0999, then"):
            with self.subTest(line):
                self.assertEqual(self.result(line), (1, {"V-08"}))
        # Emphasis is now V-07 in grounded documents too (RR-01).
        for line in ("> GAP: _F-0999_", "> GAP: **F-0999**"):
            with self.subTest(line):
                self.assertEqual(self.result(line), (1, {"V-07", "V-08"}))


class BlankTextTests(WorkspaceTest):
    """R-12: a statement or source that shows nothing was accepted."""

    BLANK = (" ", "　 ", "​", "﻿")

    def draft_with(self, statement):
        path = self.write_draft()
        path.write_text(path.read_text().replace(
            "I wrote unit tests.", statement), encoding="utf-8")
        return path

    def test_blank_looking_statement_is_invalid(self):
        for statement in self.BLANK:
            with self.subTest(ascii(statement)):
                self.draft_with(statement)
                self.assertEqual(check(self.ws).rules(), {"V-01"})
                with self.assertRaises(Refused):
                    self.run_approve()

    def test_blank_looking_source_is_refused(self):
        self.write_draft(source="profile/sources/S-0002.md")
        for text in self.BLANK:
            with self.subTest(ascii(text)):
                (self.ws / "profile/sources/S-0002.md").write_text(
                    text + "\n", encoding="utf-8")
                with self.assertRaisesRegex(Refused, "empty"):
                    self.run_approve()

    def test_short_and_non_latin_statements_are_accepted(self):
        for statement in ("R", "Я писал тесты.", "I wrote tests."):
            with self.subTest(ascii(statement)):
                self.draft_with(statement)
                self.assertEqual(check(self.ws).findings, [])


class OwnerCommandExitTests(WorkspaceTest):
    """R-13: a bad managed folder exited 1 (refused), not 2 (could not run)."""

    def run_main(self, command, fact_id, typed=""):
        printed = Terminal()
        with mock.patch("sys.stdin", Terminal(typed)), \
                contextlib.redirect_stdout(printed):
            code = claims["main"]([command, "--workspace", str(self.ws), fact_id])
        return code, printed.getvalue()

    def test_bad_managed_folder_exits_2_and_changes_nothing(self):
        for command, fact_id, folder, kind in (
                ("approve", "F-0050", "facts", "link"),
                ("approve", "F-0050", "drafts", "link"),
                ("approve", "F-0050", "facts", "file"),
                ("approve", "F-0050", "facts", "absent"),
                ("retire", "F-0001", "facts", "link"),
                ("retire", "F-0001", "profile", "link")):
            with self.subTest(command=command, folder=folder, kind=kind):
                shutil.rmtree(self.ws)
                shutil.rmtree(self.top / "outside", ignore_errors=True)
                shutil.copytree(CASES / "valid", self.ws)
                self.write_draft()
                (self.ws / folder).rename(self.top / "outside")
                if kind == "link":
                    (self.ws / folder).symlink_to(self.top / "outside")
                elif kind == "file":
                    (self.ws / folder).write_text("not a folder\n")
                before = snapshot(self.top / "outside")

                code, printed = self.run_main(command, fact_id,
                                              fact_id + "\n")

                self.assertEqual(code, 2, printed)
                self.assertIn("could not run", printed)
                self.assertEqual(snapshot(self.top / "outside"), before)

    def test_refusal_cancel_and_success_keep_their_codes(self):
        self.write_draft()
        self.assertEqual(self.run_main("approve", "F-0050", "no\n")[0], 1)
        self.assertEqual(self.run_main("approve", "F-0099")[0], 1)
        self.assertEqual(self.run_main("approve", "F-0050", "F-0050\n")[0], 0)


class ListingTests(WorkspaceTest):
    """R-06: documents could drop out of a check without a sound."""

    def setUp(self):
        super().setUp()
        self.prep = self.ws / "opportunities/O-0002/prep"
        self.prep.mkdir(parents=True)
        (self.prep / "fit.md").write_text(
            '+++\nmode = "grounded"\n+++\nUnsupported claim.\n')
        self.assertEqual(check(self.ws).exit_code(), 1)

    def check_while(self, change):
        """Run `check`, calling `change` when O-0002/prep is first listed."""
        target = os.stat(self.prep).st_ino
        real, done = os.listdir, []

        def listdir(folder="."):
            if not done and os.stat(folder).st_ino == target:
                done.append(True)
                return change(real, folder)
            return real(folder)

        with mock.patch("os.listdir", listdir):
            report = check(self.ws)
        self.assertTrue(done, "the folder was never listed")
        return report

    def test_folder_swapped_for_a_link_while_listed(self):
        empty = self.top / "empty"
        empty.mkdir()

        def swap(real, folder):
            self.prep.rename(self.top / "moved")
            self.prep.symlink_to(empty)
            return real(folder)

        self.assertEqual(self.check_while(swap).exit_code(), 2)

    def test_listing_that_comes_back_short_is_noticed(self):
        report = self.check_while(lambda real, folder: [])

        self.assertEqual(report.exit_code(), 2, report.statuses())
        self.assertIn("changed during the check", " ".join(report.problems))

    def test_stray_entries_and_opportunities_without_prep_are_fine(self):
        shutil.rmtree(self.ws / "opportunities/O-0002")
        (self.ws / "opportunities/O-0003").mkdir()
        (self.ws / "opportunities/notes.txt").write_text("x\n")

        report = check(self.ws)

        self.assertEqual((report.exit_code(), report.problems), (0, []))


class ConcurrentChangeTests(WorkspaceTest):
    def test_record_added_during_check_is_noticed(self):
        real = os.listdir
        added = []

        def listdir(folder="."):
            names = real(folder)
            if not added and "fit.md" in names:
                added.append(True)
                shutil.copy(self.ws / "facts/F-0001.md",
                            self.ws / "drafts/F-0001.md")
            return names

        with mock.patch("os.listdir", listdir):
            report = check(self.ws)

        self.assertTrue(added)
        self.assertEqual(report.exit_code(), 2)

    def test_fact_edited_as_it_is_retired_is_reported_and_kept(self):
        fact = self.ws / "facts/F-0001.md"
        real = os.replace

        def edit_then_replace(*args, **kwargs):
            with open(fact, "a") as stream:
                stream.write("Edited by someone else.\n")
            return real(*args, **kwargs)

        with mock.patch("os.replace", edit_then_replace):
            with self.assertRaisesRegex(OSError, "changed while it was being"):
                self.run_retire()

        kept = list((self.ws / "facts").glob(".F-0001.md.*.previous"))
        self.assertEqual(len(kept), 1)
        self.assertIn("Edited by someone else.", kept[0].read_text())

    def test_substituted_retirement_keeps_the_record_and_blocks_approval(self):
        original = (self.ws / "facts/F-0001.md").read_bytes()
        real = os.replace

        def substitute(source, target, *args, **kwargs):
            folder = kwargs["src_dir_fd"]
            os.unlink(source, dir_fd=folder)
            handle = os.open(source, os.O_WRONLY | os.O_CREAT, dir_fd=folder)
            os.write(handle, b"substituted")
            os.close(handle)
            return real(source, target, *args, **kwargs)

        with mock.patch("os.replace", substitute):
            with self.assertRaisesRegex(OSError, "kept at facts/"):
                self.run_retire()

        kept, = (self.ws / "facts").glob(".F-0001.md.*.previous")
        self.assertEqual(kept.read_bytes(), original)
        self.assertEqual(check(self.ws).exit_code(), 1)
        self.write_draft(extra='supersedes = "F-0001"\n')
        with self.assertRaises(Refused):
            self.run_approve()

    def test_retiring_leaves_no_extra_files(self):
        self.run_retire()

        self.assertEqual([p.name for p in (self.ws / "facts").glob(".*")], [])

    def test_draft_edited_as_it_is_approved_is_not_called_disposable(self):
        draft = self.write_draft()
        real = os.link

        def link_then_edit(*args, **kwargs):
            real(*args, **kwargs)
            with open(draft, "a") as stream:
                stream.write("A later correction.\n")

        with mock.patch("os.link", link_then_edit):
            with self.assertRaisesRegex(OSError, "Compare"):
                self.run_approve()

        # Since the re-review (R-07) the changed draft is moved to recovery/,
        # not left in drafts/, so check no longer reports a duplicate.
        kept = self.ws / "recovery/F-0050.draft.md"
        self.assertFalse(draft.exists())
        self.assertIn("A later correction.", kept.read_text())
        self.assertEqual(check(self.ws).findings, [])

    def test_fact_edited_during_the_retire_prompt_is_refused(self):
        fact = self.ws / "facts/F-0001.md"

        def ask(_):
            with open(fact, "a") as stream:
                stream.write("Edited.\n")
            return "F-0001"

        with self.assertRaises(Refused):
            claims["retire"](self.ws, "F-0001", ask, self.output.append)

        self.assertIn("Edited.", fact.read_text())
        self.assertNotIn("retired", fact.read_text())

    def test_occupied_destination_is_left_alone(self):
        target = self.ws / "facts/F-0050.md"
        for kind in ("file", "folder", "link"):
            with self.subTest(kind):
                draft = self.write_draft()
                if kind == "file":
                    target.write_text("someone else's\n")
                elif kind == "folder":
                    target.mkdir()
                else:
                    target.symlink_to(self.top / "nowhere")
                before = draft.read_bytes()

                with self.assertRaises((Refused, claims["PathViolation"])):
                    self.run_approve()

                self.assertEqual(draft.read_bytes(), before)
                self.assertFalse((self.top / "nowhere").exists())
                if kind == "folder":
                    target.rmdir()
                else:
                    target.unlink()


class KilledProcessTests(WorkspaceTest):
    """The process ends at once, so no cleanup code runs."""

    def killed(self, command, fact_id, patch):
        code = textwrap.dedent("""\
            import os, runpy
            claims = runpy.run_path({script!r})
            {patch}
            claims[{command!r}]({ws!r}, {fact!r}, lambda _: {fact!r},
                                lambda *_: None)
            """).format(script=str(SCRIPT), patch=patch, command=command,
                        ws=str(self.ws), fact=fact_id)
        return subprocess.run([sys.executable, "-B", "-c", code]).returncode

    def test_approve_killed_before_publishing(self):
        draft = self.write_draft()

        self.assertEqual(self.killed(
            "approve", "F-0050", "os.link = lambda *a, **k: os._exit(9)"), 9)

        self.assertTrue(draft.exists())
        self.assertFalse((self.ws / "facts/F-0050.md").exists())
        self.assertEqual(check(self.ws).exit_code(), 0)
        self.run_approve()
        self.assertEqual(check(self.ws).findings, [])

    def test_approve_killed_before_removing_the_draft(self):
        draft = self.write_draft()

        # The draft is now moved with os.rename, not removed (R-07).
        self.assertEqual(self.killed(
            "approve", "F-0050", "os.rename = lambda *a, **k: os._exit(9)"), 9)

        self.assertEqual(check(self.ws).rules(), {"V-02"})
        draft.unlink()
        self.assertEqual(check(self.ws).findings, [])

    def test_retire_killed_before_replacing(self):
        original = (self.ws / "facts/F-0001.md").read_bytes()

        self.assertEqual(self.killed(
            "retire", "F-0001", "os.replace = lambda *a, **k: os._exit(9)"), 9)

        self.assertEqual((self.ws / "facts/F-0001.md").read_bytes(), original)
        self.assertEqual(check(self.ws).exit_code(), 0)
        self.run_retire()

    def test_cancelled_replacement_after_retiring_stays_visible(self):
        self.run_retire()
        self.write_draft(extra='supersedes = "F-0001"\n')
        with self.assertRaises(Refused):
            self.run_approve(answer="no")

        self.assertEqual(check(self.ws).rules(), {"V-08"})
        self.run_approve()


class CaptureAndSetupCommandTests(unittest.TestCase):
    """R-05: the commands went on after `mv -n` skipped the move."""

    def run_block(self, block, appear=False, failing=""):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            for name in ("drafts", "profile/sources", "bin"):
                (workspace / name).mkdir(parents=True)
            (workspace / "drafts/S-0007.md").write_text("new\n")
            if failing != "":
                stub = (f'echo "$@" >> calls\ncase "$*" in *{failing}*) '
                        "exit 1;; esac\n")
            else:
                stub = 'echo "$@" >> calls\n'
            self.script(workspace / "bin/python3", stub)
            if appear:
                # Another file arrives between the existence check and the move.
                self.script(workspace / "bin/mv",
                            "echo other > profile/sources/S-0007.md\n"
                            f'exec {shutil.which("mv")} "$@"\n')
            path = f"{workspace / 'bin'}:{os.environ['PATH']}"
            done = subprocess.run(
                ["bash", "-c", block], cwd=workspace, capture_output=True,
                text=True, env={**os.environ, "PATH": path})
            calls = workspace / "calls"
            return (done.stdout + done.stderr,
                    calls.read_text() if calls.exists() else "",
                    (workspace / "drafts/S-0007.md").exists())

    def script(self, path, body):
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)

    def block(self, workflow):
        for block in bash_blocks(WORKFLOWS / workflow):
            if "mv -n" in block:
                return (block.replace("S-NNNN", "S-0007")
                        .replace("F-OLD", "F-0001").replace("F-NEW", "F-0002"))
        self.fail(f"{workflow} has no move command block")

    def test_capture_stops_when_the_move_is_skipped(self):
        output, calls, draft_left = self.run_block(self.block("capture.md"),
                                                   appear=True)

        self.assertEqual(calls, "")
        self.assertTrue(draft_left)
        self.assertIn("STOPPED", output)

    def test_capture_does_not_approve_after_a_failed_retire(self):
        output, calls, _ = self.run_block(self.block("capture.md"),
                                          failing="retire")

        self.assertIn("retire", calls)
        self.assertNotIn("approve", calls)
        self.assertIn("STOPPED", output)

    def test_capture_runs_both_commands_when_the_move_works(self):
        output, calls, draft_left = self.run_block(self.block("capture.md"))

        self.assertIn("retire", calls)
        self.assertIn("approve", calls)
        self.assertFalse(draft_left)
        self.assertNotIn("STOPPED", output)

    def test_setup_says_when_a_note_was_not_moved(self):
        block = self.block("setup.md")

        self.assertIn("NOT moved", self.run_block(block, appear=True)[0])
        self.assertNotIn("NOT moved", self.run_block(block)[0])


class ReadmeCommandTests(unittest.TestCase):
    """R-10: repeating a documented copy nested one folder in another."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def run_readme(self, block, stubs=None):
        path = os.environ["PATH"]
        if stubs:
            bin_folder = self.home / "stub-bin"
            bin_folder.mkdir(exist_ok=True)
            for name, body in stubs.items():
                (bin_folder / name).write_text("#!/bin/sh\n" + body)
                (bin_folder / name).chmod(0o755)
            path = f"{bin_folder}:{path}"
        done = subprocess.run(
            ["bash", "-c", block], cwd=ROOT, capture_output=True, text=True,
            env={**os.environ, "HOME": str(self.home), "PATH": path})
        return done.stdout + done.stderr

    def section(self, title):
        return bash_blocks(ROOT / "README.md", title)[0]

    def parts(self):
        """The backup and restore commands of the README."""
        text = "".join(bash_blocks(ROOT / "README.md",
                                   "Backup, restore and upgrade"))
        backup, rest = text.split("# Restore", 1)
        restore = rest.split("# Upgrade", 1)[0]
        return backup, restore.split("\n", 1)[1]

    def test_setup_does_not_nest_into_an_existing_workspace(self):
        for title, name in (("1. Create your workspace", "career-workspace"),
                            ("Try the synthetic example",
                             "career-os-synthetic")):
            with self.subTest(title):
                block = self.section(title)
                self.run_readme(block)
                workspace = self.home / name
                self.assertTrue((workspace / ".gitignore").is_file())
                before = snapshot(workspace)

                output = self.run_readme(block)

                self.assertEqual(snapshot(workspace), before)
                self.assertIn("STOPPED", output)

    def test_backup_and_restore_are_byte_identical_and_check_alike(self):
        workspace = self.home / "career-workspace"
        shutil.copytree(TEMPLATE, workspace)
        for name in ("profile", "facts", "drafts", "opportunities"):
            shutil.copytree(EXAMPLE / name, workspace / name,
                            dirs_exist_ok=True)
        backup, restore = self.parts()
        self.assertIn("Backup verified", self.run_readme(backup))
        saved, = (self.home / "career-backups").iterdir()

        output = self.run_readme(restore.replace("<folder>", saved.name))

        restored = self.home / "career-workspace-restored"
        self.assertIn("Restore matches", output)
        self.assertEqual(snapshot(restored), snapshot(workspace))
        results = [check(w) for w in (workspace, restored)]
        self.assertEqual(results[0].documents, results[1].documents)
        self.assertEqual([r.exit_code() for r in results], [0, 0])

        again = self.run_readme(restore.replace("<folder>", saved.name))
        self.assertIn("RESTORE FAILED", again)
        self.assertEqual(snapshot(restored), snapshot(workspace))

    def test_a_second_backup_never_nests_in_the_first(self):
        (self.home / "career-workspace").mkdir()
        (self.home / "career-workspace/file").write_text("x\n")
        backup, _ = self.parts()
        clock = {"date": "echo 2026-12-13-0900\n"}
        self.run_readme(backup, clock)

        output = self.run_readme(backup, clock)

        saved, = (self.home / "career-backups").iterdir()
        self.assertEqual(sorted(p.name for p in saved.iterdir()), ["file"])
        self.assertIn("BACKUP FAILED", output)

    def test_a_copy_that_differs_is_reported(self):
        (self.home / "career-workspace").mkdir()
        (self.home / "career-workspace/file").write_text("x\n")
        backup, _ = self.parts()
        damaged = {"cp": f'{shutil.which("cp")} "$@"\n'
                         'for last; do :; done\nrm -f "$last/file"\n'}

        self.assertIn("BACKUP FAILED", self.run_readme(backup, damaged))


class ExampleAndHeadingTests(DocumentTest):
    def test_example_dns_claims_add_nothing_from_the_retired_fact(self):
        """R-03: "to a managed provider" comes only from retired F-0007."""
        for path in (EXAMPLE / "opportunities").rglob("prep/**/*.md"):
            with self.subTest(path.name):
                for line in path.read_text().splitlines():
                    if "[F-0008]" in line:
                        self.assertNotIn("managed provider", line)

    def test_heading_formats(self):
        for heading in ("# Talk track", "###### Matches", "## Story 1",
                        "## Story 12", "##  Matches  "):
            with self.subTest(heading):
                self.assertEqual(self.result(heading), (0, set()))
        for heading in ("## Story", "## Story one", "## Story 1: Key rotation",
                        "## matches", "##Matches", "####### Matches",
                        "## Matches ##", "## Security incident response",
                        "Matches\n======="):
            with self.subTest(heading):
                self.assertEqual(self.result(heading), (1, {"V-07"}))


if __name__ == "__main__":
    unittest.main()
