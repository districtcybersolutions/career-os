import contextlib
import hashlib
import io
import os
import pty
import runpy
import select
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "template/.career-os/tools/claims.py"
claims = runpy.run_path(str(SCRIPT))
read_record = claims["read_record"]
check = claims["check"]
approve = claims["approve"]
retire = claims["retire"]
digest = claims["digest"]
Refused = claims["Refused"]
CASES = ROOT / "tests/fixtures/cases"
EXAMPLE = ROOT / "examples/avery-quill"
FIT = "opportunities/O-0001/prep/fit.md"


def snapshot(folder):
    """Every path below `folder` with its bytes."""
    return {
        p.relative_to(folder).as_posix(): None if p.is_dir() else p.read_bytes()
        for p in sorted(Path(folder).rglob("*"))
    }


class ReadRecordTests(unittest.TestCase):
    def test_reads_header_and_statement(self):
        header, statement = read_record(CASES / "valid/facts/F-0001.md")

        self.assertEqual(header["id"], "F-0001")
        self.assertEqual(statement, "I implemented a backup script in Python.\n")

    def test_rejects_unclosed_header(self):
        with self.assertRaises(ValueError):
            read_record(CASES / "record-malformed/facts/F-0001.md")

    def test_invalid_inputs_raise_value_error(self):
        good = b'+++\nid = "F-0001"\n+++\nStatement.\n'
        inputs = {
            "bad TOML": b"+++\nid =\n+++\nStatement.\n",
            "no opening": b'id = "F-0001"\n+++\nStatement.\n',
            "spaced delimiter": good.replace(b"+++\nid", b"+++ \nid"),
            "not UTF-8": good.replace(b"Statement", b"\xff"),
            "byte-order mark": b"\xef\xbb\xbf" + good,
            "lone CR": good.replace(b"Statement.", b"State\rment."),
        }
        with tempfile.TemporaryDirectory() as folder:
            for name, data in inputs.items():
                with self.subTest(name):
                    path = Path(folder, "F-0001.md")
                    path.write_bytes(data)
                    with self.assertRaises(ValueError):
                        read_record(path)

    def test_mixed_line_endings_give_lf_and_keep_spaces(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "F-0001.md")
            path.write_bytes(b'+++\r\nid = "F-0001"\n+++\r\n  two  \r\nlines\n')

            self.assertEqual(read_record(path)[1], "  two  \nlines\n")


class FixtureCaseTests(unittest.TestCase):
    def test_every_case(self):
        with open(ROOT / "tests/fixtures/cases.toml", "rb") as stream:
            cases = tomllib.load(stream)["case"]
        for case in cases:
            with self.subTest(case["name"]):
                folder = CASES / case["name"]
                before = snapshot(folder)

                report = check(folder)

                self.assertEqual(
                    (report.exit_code(), report.rules(), report.statuses()),
                    (case["exit"], set(case["rules"]), case["documents"]),
                    report.findings + report.problems)
                self.assertEqual(snapshot(folder), before, "check wrote files")

    def test_synthetic_example_passes(self):
        report = check(EXAMPLE)

        self.assertEqual(report.findings + report.problems, [])
        self.assertEqual(report.exit_code(), 0)

    def test_worked_example_digest(self):
        header, statement = read_record(EXAMPLE / "facts/F-0004.md")

        self.assertEqual(
            digest(header, statement),
            "2e31c5d9af14c7f8bf4bae9a3f8ddac39a4b10e7f6a795d8ca6db4d5dde83c09")


class WorkspaceTest(unittest.TestCase):
    """Each test works on a temporary copy of the valid case."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        self.ws = self.top / "workspace"
        shutil.copytree(CASES / "valid", self.ws)
        self.output = []

    def write_draft(self, fact_id="F-0050", extra="", newline="\n",
                    source="profile/sources/S-0001.md"):
        text = (f'+++\nschema = 1\nid = "{fact_id}"\nkind = "skill"\n'
                f'status = "draft"\nsensitivity = "shareable"\n'
                f'source = "{source}"\n{extra}+++\nI wrote unit tests.\n')
        path = self.ws / "drafts" / f"{fact_id}.md"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(text.replace("\n", newline).encode())
        return path

    def run_approve(self, fact_id="F-0050", answer=None):
        approve(self.ws, fact_id, lambda _: answer or fact_id,
                self.output.append)

    def run_retire(self, fact_id="F-0001", answer=None):
        retire(self.ws, fact_id, lambda _: answer or fact_id,
               self.output.append)


class ApproveTests(WorkspaceTest):
    def test_approve_then_reference_passes(self):
        draft = self.write_draft()

        self.run_approve()

        self.assertFalse(draft.exists())
        with open(self.ws / FIT, "a") as stream:
            stream.write("- I wrote unit tests. [F-0050]\n")
        self.assertEqual(check(self.ws).exit_code(), 0)

    def test_crlf_is_preserved_and_digest_matches_lf(self):
        self.write_draft(newline="\r\n")

        self.run_approve()

        data = (self.ws / "facts/F-0050.md").read_bytes()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        lf = self.top / "lf.md"
        lf.write_bytes(data.replace(b"\r\n", b"\n"))
        self.assertEqual(digest(*read_record(lf)),
                         read_record(lf)[0]["approval_sha256"])
        self.assertEqual(check(self.ws).findings, [])

    def test_cancel_changes_nothing(self):
        self.write_draft()
        before = snapshot(self.ws)

        with self.assertRaises(Refused):
            self.run_approve(answer="no")

        self.assertEqual(snapshot(self.ws), before)

    def test_change_after_preview_is_refused(self):
        for target in ("drafts/F-0050.md", "profile/sources/S-0001.md"):
            with self.subTest(target):
                self.write_draft()

                def ask(_):
                    with open(self.ws / target, "a") as stream:
                        stream.write("changed\n")
                    return "F-0050"

                with self.assertRaises(Refused):
                    approve(self.ws, "F-0050", ask, self.output.append)
                self.assertFalse((self.ws / "facts/F-0050.md").exists())

    def test_interrupted_write_leaves_everything(self):
        self.write_draft()
        before = snapshot(self.ws)

        with mock.patch("os.link", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.run_approve()

        self.assertEqual(snapshot(self.ws), before)

    def test_refusals(self):
        drafts = {
            "bad source": {"source": "opportunities/O-0001/job-description.md"},
            "traversal": {"source": "profile/sources/../../x.md"},
            "absolute": {"source": "/etc/hostname"},
            "missing source": {"source": "profile/sources/S-9999.md"},
            "unknown superseded": {"extra": 'supersedes = "F-9999"\n'},
            "superseded still approved": {"extra": 'supersedes = "F-0001"\n'},
            "unknown field": {"extra": 'colour = "red"\n'},
            "ID already used": {"fact_id": "F-0001"},
        }
        for name, options in drafts.items():
            with self.subTest(name):
                path = self.write_draft(**options)
                before = snapshot(self.ws)
                with self.assertRaises(Refused):
                    self.run_approve(path.stem)
                self.assertEqual(snapshot(self.ws), before)
                path.unlink()

    def test_control_characters_are_escaped_in_the_preview(self):
        source = self.ws / "profile/sources/S-0002.md"
        source.write_text("visible \x1b[2Jhidden\n")
        self.write_draft(source="profile/sources/S-0002.md")

        self.run_approve()

        shown = "\n".join(self.output)
        self.assertNotIn("\x1b", shown)
        self.assertIn("\\x1b", shown)


class RetireTests(WorkspaceTest):
    def test_retire_then_replace(self):
        self.run_retire()
        report = check(self.ws)
        self.assertEqual(report.rules(), {"V-08"})

        self.write_draft(extra='supersedes = "F-0001"\n')
        self.run_approve()
        fit = self.ws / FIT
        fit.write_text(fit.read_text().replace("F-0001", "F-0050"))

        self.assertEqual(check(self.ws).findings, [])

    def test_damaged_record_keeps_its_hashes(self):
        for target, rules in (("facts/F-0001.md", {"V-03"}),
                              ("profile/sources/S-0001.md", {"V-03", "V-04"})):
            with self.subTest(target):
                shutil.rmtree(self.ws)
                shutil.copytree(CASES / "valid", self.ws)
                with open(self.ws / target, "a") as stream:
                    stream.write("changed\n")
                before = read_record(self.ws / "facts/F-0001.md")[0]

                self.run_retire()

                after = read_record(self.ws / "facts/F-0001.md")[0]
                self.assertEqual(after["status"], "retired")
                for key in ("approval_sha256", "source_sha256"):
                    self.assertEqual(after[key], before[key])
                found = {rule for path, rule, _ in check(self.ws).findings
                         if path == "facts/F-0001.md"}
                self.assertEqual(found, rules)
                self.assertIn("WARNING", "\n".join(self.output))

    def test_cancel_and_interruption_change_nothing(self):
        before = snapshot(self.ws)

        with self.assertRaises(Refused):
            self.run_retire(answer="f-0001")
        with mock.patch("os.replace", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.run_retire()

        self.assertEqual(snapshot(self.ws), before)

    def test_retired_fact_cannot_be_retired_again(self):
        self.run_retire()

        with self.assertRaises(Refused):
            self.run_retire()


class PathTests(WorkspaceTest):
    def assert_violation(self, report):
        self.assertEqual(report.exit_code(), 2, report.findings)
        self.assertTrue(report.problems)

    def replace_with_link(self, relative):
        path = self.ws / relative
        outside = self.top / "outside"
        path.rename(outside)
        path.symlink_to(outside)

    def test_links_are_violations(self):
        for relative in ("facts/F-0001.md", "facts", "profile", "opportunities", FIT,
                         "opportunities/O-0001", "opportunities/O-0001/prep"):
            with self.subTest(relative):
                shutil.rmtree(self.ws)
                shutil.rmtree(self.top / "outside", ignore_errors=True)
                (self.top / "outside").unlink(missing_ok=True)
                shutil.copytree(CASES / "valid", self.ws)
                self.replace_with_link(relative)

                self.assert_violation(check(self.ws))

    def test_linked_source_is_not_read(self):
        self.replace_with_link("profile/sources/S-0001.md")

        report = check(self.ws)

        self.assertIn("V-04", report.rules())
        self.assertNotEqual(report.exit_code(), 0)

    def test_fifo_record_and_document(self):
        for relative in ("facts/F-0099.md", "opportunities/O-0001/prep/x.md"):
            with self.subTest(relative):
                os.mkfifo(self.ws / relative)

                self.assert_violation(check(self.ws))

                (self.ws / relative).unlink()

    @unittest.skipIf(os.geteuid() == 0, "root can read anything")
    def test_unreadable_document(self):
        os.chmod(self.ws / FIT, 0)

        report = check(self.ws)

        self.assert_violation(report)
        self.assertEqual(report.statuses()[FIT], "could-not-check")

    def test_named_files(self):
        self.assertEqual(check(self.ws, [FIT]).statuses(), {FIT: "passed"})
        self.assertEqual(check(self.ws, [str(self.ws / FIT)]).exit_code(), 0)
        for argument in ("facts/F-0001.md", "../outside.md", "/etc/hostname",
                         "opportunities/O-0001/prep/missing.md"):
            with self.subTest(argument):
                self.assert_violation(check(self.ws, [argument]))

    def test_no_workspace(self):
        self.assert_violation(check(self.top / "missing"))


class NothingToCheckTests(WorkspaceTest):
    def test_empty_workspace_is_not_a_pass(self):
        empty = self.top / "empty"
        empty.mkdir()

        self.assertEqual(check(empty).exit_code(), 2)

    def test_badly_formed_reference_is_still_validated(self):
        with open(self.ws / FIT, "a") as stream:
            stream.write("> GAP: see [F-0999; maybe]\n")

        self.assertEqual(check(self.ws).rules(), {"V-08"})


class ReviewRegressionTests(WorkspaceTest):
    """Failures found by independent review on 2026-12-13."""

    def rules_after(self, line):
        fit = self.ws / FIT
        original = fit.read_bytes()
        fit.write_bytes(original + line.encode() + b"\n")
        rules = check(self.ws).rules()
        fit.write_bytes(original)
        return rules

    def test_references_cannot_hide_in_nested_or_open_brackets(self):
        for line, rule in (("> GAP: See [notes [detail] F-0999]", "V-08"),
                           ("> GAP: See [notes [detail] F-0003]", "V-09"),
                           ("> GAP: See [F-0999", "V-08"),
                           ("> GAP: See F-0999", "V-08")):
            with self.subTest(line):
                self.assertEqual(self.rules_after(line), {rule})

    def test_a_checkbox_is_not_a_claim(self):
        for line in ("- [x] [F-0001]", "- [ ] [F-0001]", "1. (a) [F-0001]"):
            with self.subTest(line):
                self.assertIn("V-07", self.rules_after(line))

    def test_header_must_be_one_assignment_per_line(self):
        fact = self.ws / "facts/F-0001.md"
        fact.write_text(fact.read_text().replace(
            'status = "approved"', 'status = """\\\napproved"""'))

        self.assertIn("V-01", check(self.ws).rules())

    def test_named_file_is_not_rewritten_before_it_is_checked(self):
        for argument in ("opportunities/O-0001/prep/nowhere/../fit.md",
                         str(self.ws / "opportunities/O-0001/prep/nowhere/../fit.md"),
                         FIT + "/"):
            with self.subTest(argument):
                report = check(self.ws, [argument])
                self.assertEqual(report.exit_code(), 2)
                self.assertEqual(report.documents, [])

    def test_blank_line_with_spaces_ends_the_id_scan(self):
        (self.ws / "drafts/F-0050.md").write_text(
            '+++\nid = "F-0001"\n  \nid = "F-0002"\n')

        self.assertIn("V-02", check(self.ws).rules())

    def test_huge_integer_is_a_finding(self):
        huge = "9" * 5000
        fact = self.ws / "facts/F-0001.md"
        fact.write_text(fact.read_text().replace("schema = 1", f"schema = {huge}"))
        fit = self.ws / FIT
        fit.write_text(fit.read_text().replace("mode =", f"topic = {huge}\nmode ="))

        self.assertLessEqual({"V-01", "V-06"}, check(self.ws).rules())

    def test_draft_that_becomes_ineligible_during_the_prompt(self):
        def duplicate():
            self.write_draft("F-0051").rename(self.ws / "drafts/F-9999.md")
            path = self.ws / "drafts/F-9999.md"
            path.write_text(path.read_text().replace("F-0051", "F-0050"))

        def unretire():
            old = self.ws / "facts/F-0004.md"
            old.write_text(old.read_text().replace('"retired"', '"approved"'))

        for name, change, extra in (
                ("duplicate ID", duplicate, ""),
                ("superseded fact reactivated", unretire,
                 'supersedes = "F-0004"\n')):
            with self.subTest(name):
                shutil.rmtree(self.ws)
                shutil.copytree(CASES / "valid", self.ws)
                if extra:
                    (self.ws / "facts/F-0005.md").unlink()
                self.write_draft(extra=extra)

                def ask(_):
                    change()
                    return "F-0050"

                with self.assertRaises(Refused):
                    approve(self.ws, "F-0050", ask, self.output.append)
                self.assertFalse((self.ws / "facts/F-0050.md").exists())

    def test_approval_never_overwrites_a_fact(self):
        draft = self.write_draft()
        target = self.ws / "facts/F-0050.md"
        real = os.link

        def competing(*args, **kwargs):
            target.write_text("someone else's\n")
            return real(*args, **kwargs)

        with mock.patch("os.link", competing):
            with self.assertRaises(Refused):
                self.run_approve()

        self.assertEqual(target.read_text(), "someone else's\n")
        self.assertTrue(draft.exists())
        self.assertEqual(list((self.ws / "facts").glob("*.tmp")), [])

    def test_draft_that_cannot_be_removed_is_reported(self):
        draft = self.write_draft()
        real = os.rename

        # Since the re-review (R-07) the draft is moved with os.rename.
        def unlink(path, *args, **kwargs):
            if path == "F-0050.md":
                raise PermissionError("denied")
            return real(path, *args, **kwargs)

        with mock.patch("os.rename", unlink):
            with self.assertRaisesRegex(OSError, "delete drafts/F-0050.md"):
                self.run_approve()

        self.assertTrue(draft.exists())
        self.assertEqual(check(self.ws).rules(), {"V-02"})

    def test_linked_source_content_is_never_read(self):
        outside = self.top / "secret.txt"
        outside.write_text("OUTSIDE-MARKER\n")
        source = self.ws / "profile/sources/S-0001.md"
        source.unlink()
        source.symlink_to(outside)
        seen, real = [], os.read

        def spy(*args):
            seen.append(real(*args))
            return seen[-1]

        with mock.patch("os.read", spy):
            report = check(self.ws)

        self.assertIn("V-04", report.rules())
        self.assertTrue(seen, "reads are not being observed")
        self.assertNotIn(b"OUTSIDE-MARKER", b"".join(seen))

    def test_folder_swapped_for_a_link_is_not_followed(self):
        """The folder changes between the earlier checks and the read."""
        real_listdir = os.listdir
        elsewhere = self.top / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / "F-0001.md").write_text("OUTSIDE-MARKER")
        swapped = []

        def listdir(path="."):
            names = real_listdir(path)
            if not swapped and "F-0001.md" in names:
                swapped.append(True)
                (self.ws / "facts").rename(self.top / "moved")
                (self.ws / "facts").symlink_to(elsewhere)
            return names

        with mock.patch("os.listdir", listdir):
            report = check(self.ws)

        self.assertTrue(swapped)
        self.assertNotIn("V-01", report.rules(), "read the replaced file")

class ReReviewRegressionTests(WorkspaceTest):
    """Failures still present at the second independent review."""

    def test_workspace_swapped_for_a_link_is_not_followed(self):
        shutil.rmtree(self.ws)
        shutil.copytree(CASES / "claim-without-reference", self.ws)
        other = self.top / "other"
        shutil.copytree(CASES / "valid", other)
        real_listdir = os.listdir
        swapped = []

        def listdir(path="."):
            names = real_listdir(path)
            if not swapped and "fit.md" in names:
                swapped.append(True)
                self.ws.rename(self.top / "moved")
                self.ws.symlink_to(other)
            return names

        with mock.patch("os.listdir", listdir):
            report = check(self.ws)

        self.assertTrue(swapped)
        self.assertEqual(report.exit_code(), 2, report.statuses())
        self.assertNotIn("passed", report.statuses().values())

    def test_substituted_temporary_file_is_reported(self):
        def substituting(real):
            def publish(source, target, *args, **kwargs):
                folder = kwargs["src_dir_fd"]
                os.unlink(source, dir_fd=folder)
                handle = os.open(source, os.O_WRONLY | os.O_CREAT, dir_fd=folder)
                os.write(handle, b"substituted")
                os.close(handle)
                return real(source, target, *args, **kwargs)
            return publish

        draft = self.write_draft()
        with mock.patch("os.link", substituting(os.link)):
            with self.assertRaisesRegex(OSError, "changed while it was being"):
                self.run_approve()
        self.assertTrue(draft.exists())

        with mock.patch("os.replace", substituting(os.replace)):
            with self.assertRaisesRegex(OSError, "changed while it was being"):
                self.run_retire()

    def test_invalid_retired_predecessor_is_refused(self):
        (self.ws / "facts/F-0005.md").unlink()
        old = self.ws / "facts/F-0004.md"
        old.write_text(old.read_text().replace("schema = 1", "schema = 2"))
        self.write_draft(extra='supersedes = "F-0004"\n')
        before = snapshot(self.ws)

        with self.assertRaises(Refused):
            self.run_approve()

        self.assertEqual(snapshot(self.ws), before)

    def test_helpers_accept_single_names_only(self):
        violation = claims["PathViolation"]
        read_inside = claims["read_inside"]

        for name in ("profile/sources/S-0001.md", "/etc/hostname", "..", "."):
            with self.subTest(name):
                with claims["open_folder"](self.ws) as folder:
                    with self.assertRaises(violation):
                        claims["read_from"](folder, name)
                with self.assertRaises(violation):
                    read_inside(self.ws, (name, "S-0001.md"))

    def test_quoted_key_is_accepted_and_rewritten(self):
        fact = self.ws / "facts/F-0001.md"
        fact.write_text(fact.read_text()
                        .replace('id = "F-0001"', '"id" = "F-0001"')
                        .replace('status = "approved"', "'status' = \"approved\""))
        self.assertEqual(check(self.ws).findings, [])

        self.run_retire()

        text = fact.read_text()
        self.assertIn('"id" = "F-0001"', text)
        self.assertIn('\nstatus = "retired"\n', text)
        self.assertEqual({r for p, r, _ in check(self.ws).findings
                          if p == "facts/F-0001.md"}, set())

    def test_temporary_file_that_cannot_be_removed_is_only_a_warning(self):
        draft = self.write_draft()
        real = os.unlink

        def unlink(path, *args, **kwargs):
            if str(path).endswith(".tmp"):
                raise PermissionError("denied")
            return real(path, *args, **kwargs)

        with mock.patch("os.unlink", unlink):
            self.run_approve()

        self.assertTrue((self.ws / "facts/F-0050.md").is_file())
        self.assertFalse(draft.exists())
        self.assertIn("Warning", "\n".join(self.output))

    def test_interrupting_the_prompt_changes_nothing(self):
        self.write_draft()
        before = snapshot(self.ws)

        for interruption in (KeyboardInterrupt, EOFError):
            def ask(_):
                raise interruption

            with self.assertRaisesRegex(Refused, "nothing changed"):
                approve(self.ws, "F-0050", ask, self.output.append)

        self.assertEqual(snapshot(self.ws), before)

    def test_interrupt_after_publishing_does_not_claim_nothing_changed(self):
        def interrupted(root, fact_id):
            raise KeyboardInterrupt

        printed = io.StringIO()
        main = claims["main"]
        with mock.patch.dict(main.__globals__, {"approve": interrupted}), \
                mock.patch("sys.stdin.isatty", return_value=True), \
                mock.patch.object(printed, "isatty", return_value=True), \
                contextlib.redirect_stdout(printed):
            code = main(["approve", "--workspace", str(self.ws), "F-0050"])

        self.assertEqual(code, 2)
        self.assertNotIn("nothing changed", printed.getvalue())
        self.assertIn("may have been made", printed.getvalue())


class CommandLineTests(WorkspaceTest):
    def cli(self, *arguments):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *arguments],
            capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def test_check_prints_hash_and_disclaimer_but_no_private_text(self):
        with open(self.ws / FIT, "a") as stream:
            stream.write("- Something. [F-0003]\n")
        secret = read_record(self.ws / "facts/F-0003.md")[1].strip()

        result = self.cli("check", "--workspace", str(self.ws))

        self.assertEqual(result.returncode, 1)
        self.assertIn("V-09", result.stdout)
        self.assertNotIn(secret, result.stdout)
        sha256 = hashlib.sha256((self.ws / FIT).read_bytes()).hexdigest()
        self.assertIn(sha256, result.stdout)
        self.assertIn("Structural check only.", result.stdout)

    def test_owner_commands_need_a_terminal(self):
        before = snapshot(self.ws)

        for command in ("approve", "retire"):
            result = self.cli(command, "--workspace", str(self.ws), "F-0001")
            self.assertEqual(result.returncode, 2)
            self.assertIn("interactive terminal", result.stdout)

        self.assertEqual(snapshot(self.ws), before)

    def test_bad_usage(self):
        self.assertEqual(self.cli("check").returncode, 2)

    def test_retire_in_a_terminal(self):
        child, terminal = pty.fork()
        if child == 0:
            os.execv(sys.executable, [
                sys.executable, "-B", str(SCRIPT), "retire",
                "--workspace", str(self.ws), "F-0001"])
        seen = b""
        answered = False
        while select.select([terminal], [], [], 20)[0]:
            try:
                chunk = os.read(terminal, 4096)
            except OSError:
                break
            if not chunk:
                break
            seen += chunk
            if not answered and b"cancels: " in seen:
                os.write(terminal, b"F-0001\n")
                answered = True
        os.close(terminal)
        status = os.waitpid(child, 0)[1]

        self.assertEqual(os.waitstatus_to_exitcode(status), 0, seen)
        header = read_record(self.ws / "facts/F-0001.md")[0]
        self.assertEqual(header["status"], "retired")


if __name__ == "__main__":
    unittest.main()
