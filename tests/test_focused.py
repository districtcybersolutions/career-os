"""Regression tests for the 2026-12-13 focused re-review (F3-01 to F3-06).

IDs refer to research/career-os/focused-rereview-reconciliation.md.
"""
import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_claims import ROOT, WorkspaceTest, check, claims
from test_remediation import DocumentTest, Terminal, bash_blocks

GLOBALS = check.__globals__
ZWNJ = "‌"
KNOWLEDGE = "talk-tracks/knowledge/T-0009.md"
SIMULATION = "talk-tracks/simulation/T-0008.md"
BANNER = "> PRACTICE SIMULATION: hypothetical, not actual experience."


class DiscardedTextTests(DocumentTest):
    """F3-01: deleting a `<…>` span hid a disguised ID from every scan."""

    def rules_of(self, relative, header, body):
        path = self.write_document(relative, header, body)
        report = check(self.ws, [str(self.ws / path)])
        return report.rules()

    def test_grounded_comparison_span_cannot_hide_an_id(self):
        for line, expected in (
                (f"I capped retries at <5 [F-{ZWNJ}0003] >2. [F-0001]",
                 {"V-07", "V-09"}),
                (f"I capped retries at <5 [F-{ZWNJ}0099] >2. [F-0001]",
                 {"V-07", "V-08"}),
                (f"I kept latency <5 F-{ZWNJ}0002 >2 ms. [F-0001]",
                 {"V-07"})):
            with self.subTest(ascii(line)):
                code, rules = self.result(line)
                self.assertEqual(code, 1)
                self.assertTrue(expected <= rules, rules)

    def test_analysis_and_knowledge_see_ids_in_removed_spans(self):
        hidden = (f"<5 F-{ZWNJ}0099 >2", f"<!-- F-{ZWNJ}0099 -->",
                  f'<a title="F-{ZWNJ}0099">x</a>', f"<5 F-0099 >2")
        for text in hidden:
            with self.subTest(ascii(text)):
                self.assertEqual(self.rules_of(
                    "notes.md", 'mode = "analysis"', f"Retries {text}."),
                    {"V-08"})
                self.assertEqual(self.rules_of(
                    KNOWLEDGE, 'mode = "knowledge"', f"I would cap {text}."),
                    {"V-10"})
                self.assertEqual(self.rules_of(
                    SIMULATION, 'mode = "simulation"',
                    f"{BANNER}\nI capped {text}."), {"V-10"})

    def test_comparisons_and_ordinary_text_stay_valid(self):
        for line in ("I capped retries at <5 and kept latency >2 s. [F-0001]",
                     "I kept error rates <1% and uptime >99%. [F-0001]",
                     "Queue depth stayed between <10 and >2 items. [F-0001]",
                     "I wrote a backup script in Python. [F-0001]",
                     # `<5>` is shown as text, so nothing here is an ID.
                     "Batch F-<5>0001 sizes stayed small. [F-0001]",
                     f"من اسکریپت پشتیبان{ZWNJ}گیری را نوشتم. [F-0001]"):
            with self.subTest(line):
                self.assertEqual(self.result(line), (0, set()))
        body = ("Keep retries <5 and timeouts >2 s. Use <span>tags</span>, "
                "<!-- a note -->, **bold** and `code`.")
        self.assertEqual(self.rules_of(KNOWLEDGE, 'mode = "knowledge"', body),
                         set())
        self.assertEqual(self.rules_of(
            "notes.md", 'mode = "analysis"', body + " See [F-0001]."), set())


    # F3-01, verification: a removed formatting character joined the letter
    # before it to the ID, so no form of the line contained a whole-word ID.
    JOINED = (f"A\\*F-{ZWNJ}0099", f"A_F-{ZWNJ}0099", f"A`F-{ZWNJ}0099",
              f"A~F-{ZWNJ}0099", f"A_**F**-{ZWNJ}0099")

    def test_formatting_beside_an_id_cannot_hide_it(self):
        for text in self.JOINED:
            with self.subTest(ascii(text)):
                self.assertEqual(self.rules_of(
                    "notes.md", 'mode = "analysis"', f"Note {text} here."),
                    {"V-08"})
                self.assertEqual(self.rules_of(
                    KNOWLEDGE, 'mode = "knowledge"', f"I would {text}."),
                    {"V-10"})
                self.assertEqual(self.rules_of(
                    SIMULATION, 'mode = "simulation"',
                    f"{BANNER}\nI capped {text}."), {"V-10"})

    def test_a_joined_id_fails_the_whole_workspace(self):
        self.write_document("notes.md", 'mode = "analysis"',
                            f"Note A\\*F-{ZWNJ}0099 here.")
        self.assertEqual(check(self.ws).exit_code(), 1)

    def test_a_joined_id_is_never_a_citation(self):
        for text in self.JOINED:
            for line in (f"I wrote the backup script. {text}",
                         f"I wrote the backup script {text}. [F-0001]"):
                with self.subTest(ascii(line)):
                    code, rules = self.result(line)
                    self.assertEqual(code, 1)
                    self.assertIn("V-07", rules)

    def test_formatting_inside_an_id_is_still_seen(self):
        for text in (f"**F**-{ZWNJ}0099", f"F\\-{ZWNJ}0099",
                     f"F-009*9*{ZWNJ}", f"<b>F</b>-{ZWNJ}0099"):
            with self.subTest(ascii(text)):
                self.assertEqual(self.rules_of(
                    "notes.md", 'mode = "analysis"', f"Note {text} here."),
                    {"V-08"})

    def test_text_that_is_not_an_id_stays_valid(self):
        body = ("Use `snake_case`, **bold**, _italic_ and ~~old~~ names. "
                "Part AF-0001 and batch F-<5>0001 are not IDs; F-00012 is "
                "not either. Keep retries <5 and timeouts >2 s. "
                f"من اسکریپت پشتیبان{ZWNJ}گیری را نوشتم. मैंने स्क्रिप्ट लिखी।")
        self.assertEqual(self.rules_of(KNOWLEDGE, 'mode = "knowledge"', body),
                         set())
        self.assertEqual(self.rules_of(
            "notes.md", 'mode = "analysis"',
            body + " See **F-0001**, `F-0001` and [F-0001]."), set())


    # F3-01, recheck: inside inline code a viewer shows `&zwnj;` literally,
    # but the scan decoded it and joined the `A` to the ID.
    def assert_disguised(self, text):
        self.assertEqual(self.rules_of(
            "notes.md", 'mode = "analysis"', f"Use {text} here."), {"V-08"})
        self.assertEqual(self.rules_of(
            KNOWLEDGE, 'mode = "knowledge"', f"I would use {text}."),
            {"V-10"})
        self.assertEqual(self.rules_of(
            SIMULATION, 'mode = "simulation"', f"{BANNER}\nI used {text}."),
            {"V-10"})

    def test_entities_in_inline_code_cannot_hide_an_id(self):
        for text in (f"`A&zwnj;F-{ZWNJ}0099`",          # the reported case
                     f"`A&#8204;F-{ZWNJ}0099`", f"`x&amp;F-{ZWNJ}0099`",
                     f"`A_F-{ZWNJ}0099`", f"`<b>A&zwnj;F-{ZWNJ}0099</b>`"):
            with self.subTest(ascii(text)):
                self.assert_disguised(text)

    def test_the_reported_case_fails_the_whole_workspace(self):
        self.write_document("notes.md", 'mode = "analysis"',
                            f"Use `A&zwnj;F-{ZWNJ}0099` here.")
        self.assertEqual(check(self.ws).exit_code(), 1)

    def test_literal_semicolon_control_is_still_found(self):
        self.assert_disguised(f"`A;F-{ZWNJ}0099`")

    def test_entities_outside_code_are_still_decoded(self):
        for text in (f"&#70;-{ZWNJ}0099", f"&#x46;&#45;0099", "F&#45;0099",
                     f"A&zwnj;F-{ZWNJ}0099", f"<b>&#70;</b>-0099",
                     # Only the decoded form sees this: `shown` drops tags.
                     '<a title="&#70;-0099">x</a>'):
            with self.subTest(ascii(text)):
                self.assert_disguised(text)

    def test_an_entity_disguised_id_is_never_a_citation(self):
        for line in (f"I wrote the backup script. A&zwnj;F-{ZWNJ}0001",
                     "I wrote the backup script. [&#70;-0001]",
                     f"I wrote the backup script `A&zwnj;F-{ZWNJ}0001`. [F-0001]"):
            with self.subTest(ascii(line)):
                code, rules = self.result(line)
                self.assertEqual(code, 1)
                self.assertIn("V-07", rules)

    # F3-01, final: a reference shown literally inside code and one decoded
    # outside it; neither the decoded nor the literal form held the ID.
    SPLIT = ("`A&zwnj;F`&#45;0099",                 # the reported case
             "`&#65;F`&#45;0099", "`A;F`&#45;0099", "`F`&#45;&#48;099",
             "&#x46;&#x2d;&#x30;&#x30;&#x39;&#x39;")

    def test_ids_split_between_code_and_text_are_found(self):
        for text in self.SPLIT:
            with self.subTest(ascii(text)):
                self.assert_disguised(text)

    def test_a_split_id_fails_the_whole_workspace(self):
        self.write_document("notes.md", 'mode = "analysis"',
                            "Use `A&zwnj;F`&#45;0099 here.")
        self.assertEqual(check(self.ws).exit_code(), 1)

    def test_a_split_id_is_never_grounded_evidence(self):
        for line in ("I wrote the backup script. `A&zwnj;F`&#45;0001",
                     "I wrote the backup script `A&zwnj;F`&#45;0003. [F-0001]",
                     "I wrote the backup script. [&#70;&#45;0001]"):
            with self.subTest(ascii(line)):
                code, rules = self.result(line)
                self.assertEqual(code, 1)
                self.assertIn("V-07", rules)

    def test_references_that_are_not_id_characters_stay_valid(self):
        body = ("Use `a &amp;&amp; b`, `&lt;div&gt;`, `x&#45;y`, R&amp;D "
                "F-style names, &#70;&#79;&#79; and `&#65;&#66;` in code. "
                # Not a known reference, so shown as written: not an ID.
                "Token F&x;-0099 stays text. "
                f"من اسکریپت پشتیبان&zwnj;گیری را نوشتم. Ünïcödé &eacute;")
        self.assertEqual(self.rules_of(KNOWLEDGE, 'mode = "knowledge"', body),
                         set())
        self.assertEqual(self.rules_of(
            "notes.md", 'mode = "analysis"', body + " See [F-0001]."), set())

    def test_technical_code_and_entities_without_ids_stay_valid(self):
        body = ("Run `a &amp;&amp; b`, `x->y`, `arr[i]`, `&lt;div&gt;`, "
                "`snake_case`, `F-00012`, `AF-0001` and `--dry-run`. "
                "Tom &amp; Jerry use &lt;5 and &gt;2. "
                f"من اسکریپت پشتیبان&zwnj;گیری را نوشتم. "
                f"من اسکریپت پشتیبان{ZWNJ}گیری را نوشتم. मैंने स्क्रिप्ट लिखी। "
                "我编写了备份脚本。")
        self.assertEqual(self.rules_of(KNOWLEDGE, 'mode = "knowledge"', body),
                         set())
        self.assertEqual(self.rules_of(
            "notes.md", 'mode = "analysis"',
            body + " See `F-0001` and [F-0001]."), set())


class MeaningfulTextTests(DocumentTest):
    """F3-02: numbers and modifier glyphs counted as words."""

    def test_claims_without_letters_are_rejected(self):
        for text in ("²³", "²³²³", "½½",
                     "①②", "ⅫⅫ", "ᵃᵇ",
                     "ªº", "ʰʰ", "23", "٣٤"):
            with self.subTest(ascii(text)):
                self.assertEqual(self.result(f"{text} [F-0001]"),
                                 (1, {"V-07"}))
                self.assertEqual(self.result(f"- {text} [F-0001]"),
                                 (1, {"V-07"}))

    def test_languages_and_earlier_fixes_still_pass(self):
        for line in ("Я написал скрипт резервного копирования. [F-0001]",
                     "我编写了备份脚本。 [F-0001]",
                     "バックアップのスクリプトを書いた。 [F-0001]",
                     "백업 스크립트를 작성했습니다. [F-0001]",
                     "ฉันเขียนสคริปต์สำรองข้อมูล [F-0001]",
                     "मैंने स्क्रिप्ट लिखी। [F-0001]",
                     "كتبت نص النسخ الاحتياطي. [F-0001]",
                     f"من اسکریپت پشتیبان{ZWNJ}گیری را نوشتم. [F-0001]",
                     "I wrote scripts for José and Zoë. [F-0001]",
                     "I cut costs 23% in Q2. [F-0001]",
                     "I wrote R2 backup scripts. [F-0001]",
                     # The long-vowel mark (Lm) sits between the two letters.
                     "データ [F-0001]"):
            with self.subTest(line):
                self.assertEqual(self.result(line), (0, set()))

    def test_fillers_and_joiners_are_still_not_letters(self):
        for text in ("ㅤㅤ", "ﾠﾠ", "ᅟᅠ",
                     f"ㅤ{ZWNJ}ㅤ"):
            with self.subTest(ascii(text)):
                code, rules = self.result(f"{text} [F-0001]")
                self.assertEqual((code, rules), (1, {"V-07"}))


class RecoveryReadbackTests(WorkspaceTest):
    """F3-03: a moved draft that could not be read back was said to be in
    drafts/."""

    def failing_readback(self):
        real = GLOBALS["read_from"]

        def read_from(folder, name):
            if name.startswith("F-0050.draft"):
                raise OSError(5, "Input/output error")
            return real(folder, name)

        return mock.patch.dict(GLOBALS, {"read_from": read_from})

    def test_unverified_move_names_the_recovery_copy(self):
        original = self.write_draft().read_bytes()
        with self.failing_readback():
            with self.assertRaises(OSError) as raised:
                self.run_approve()
        message = str(raised.exception)

        self.assertIn("recovery/F-0050.draft.md", message)
        self.assertIn("approved", message)
        self.assertNotIn("still there", message)
        self.assertNotIn("drafts/F-0050.md", message)
        self.assertFalse((self.ws / "drafts/F-0050.md").exists())
        self.assertEqual((self.ws / "recovery/F-0050.draft.md").read_bytes(),
                         original)

    def test_unverified_move_exits_2_with_the_approval_state(self):
        self.write_draft()
        printed = Terminal()
        with self.failing_readback(), \
                mock.patch("sys.stdin", Terminal("F-0050\n")), \
                contextlib.redirect_stdout(printed):
            code = claims["main"](["approve", "--workspace", str(self.ws),
                                   "F-0050"])
        self.assertEqual(code, 2)
        self.assertIn("APPROVED, NEEDS YOUR ATTENTION", printed.getvalue())
        self.assertIn("recovery/F-0050.draft.md", printed.getvalue())

    def test_unverified_move_never_overwrites_existing_copies(self):
        recovery = self.ws / "recovery"
        recovery.mkdir()
        (recovery / "F-0050.draft.md").write_text("older copy\n")
        original = self.write_draft().read_bytes()
        with self.failing_readback():
            with self.assertRaisesRegex(OSError, "recovery/F-0050.draft-2.md"):
                self.run_approve()
        self.assertEqual((recovery / "F-0050.draft.md").read_text(),
                         "older copy\n")
        self.assertEqual((recovery / "F-0050.draft-2.md").read_bytes(),
                         original)

    # F3-03, verification: Ctrl-C after approval gave only the generic
    # "Look in facts/ and drafts/".
    def approve_interrupted(self, **patches):
        printed = Terminal()
        with mock.patch.dict(GLOBALS, patches), \
                mock.patch("sys.stdin", Terminal("F-0050\n")), \
                contextlib.redirect_stdout(printed):
            code = claims["main"](["approve", "--workspace", str(self.ws),
                                   "F-0050"])
        return code, printed.getvalue()

    def interrupt_on(self, name_prefix):
        real = GLOBALS["read_from"]

        def read_from(folder, name):
            if name.startswith(name_prefix):
                raise KeyboardInterrupt
            return real(folder, name)
        return read_from

    def test_interrupted_readback_names_the_recovery_copy(self):
        original = self.write_draft().read_bytes()
        code, output = self.approve_interrupted(
            read_from=self.interrupt_on("F-0050.draft"))
        self.assertEqual(code, 2)
        self.assertIn("APPROVED, NEEDS YOUR ATTENTION", output)
        self.assertIn("recovery/F-0050.draft.md", output)
        self.assertNotIn("Look in facts/ and drafts/", output)
        self.assertTrue((self.ws / "facts/F-0050.md").is_file())
        self.assertEqual((self.ws / "recovery/F-0050.draft.md").read_bytes(),
                         original)

    def test_interrupted_readback_keeps_existing_copies(self):
        recovery = self.ws / "recovery"
        recovery.mkdir()
        (recovery / "F-0050.draft.md").write_text("older copy\n")
        original = self.write_draft().read_bytes()
        code, output = self.approve_interrupted(
            read_from=self.interrupt_on("F-0050.draft"))
        self.assertEqual(code, 2)
        self.assertIn("recovery/F-0050.draft-2.md", output)
        self.assertEqual((recovery / "F-0050.draft.md").read_text(),
                         "older copy\n")
        self.assertEqual((recovery / "F-0050.draft-2.md").read_bytes(),
                         original)

    def test_interrupted_move_reports_the_approval(self):
        draft = self.write_draft()

        def set_aside(*args):
            raise KeyboardInterrupt

        code, output = self.approve_interrupted(set_aside=set_aside)
        self.assertEqual(code, 2)
        self.assertIn("APPROVED, NEEDS YOUR ATTENTION", output)
        self.assertIn("facts/F-0050.md was approved", output)
        self.assertIn("drafts/F-0050.md", output)
        self.assertIn("recovery/", output)
        self.assertTrue(draft.exists())
        self.assertTrue((self.ws / "facts/F-0050.md").is_file())

    def test_interrupt_before_publishing_mentions_recovery(self):
        def publish(*args):
            raise KeyboardInterrupt

        self.write_draft()
        code, output = self.approve_interrupted(publish=publish)
        self.assertEqual(code, 2)
        self.assertIn("may have been made", output)
        self.assertIn("recovery/", output)

    def test_failed_move_still_points_to_drafts(self):
        draft = self.write_draft()
        real = os.rename

        def rename(source, *args, **kwargs):
            if source == "F-0050.md":
                raise PermissionError("denied")
            return real(source, *args, **kwargs)

        with mock.patch("os.rename", rename):
            with self.assertRaisesRegex(OSError, "delete drafts/F-0050.md"):
                self.run_approve()
        self.assertTrue(draft.exists())


# Git 2.53 outside a repository: status 128 and one line. The exact line
# needs LC_ALL=C (else translated) and GIT_DISCOVERY_ACROSS_FILESYSTEM=1
# (else a two-line "mount point" message).
NOT_A_REPOSITORY = ("fatal: not a git repository (or any of the parent "
                    "directories): .git")
OUTSIDE_GIT = (
    'if [ "$LC_ALL" != C ]; then\n'
    '  echo "fatal: kein Git-Repository" >&2\n'
    'elif [ "$GIT_DISCOVERY_ACROSS_FILESYSTEM" != 1 ]; then\n'
    '  echo "fatal: not a git repository (or any parent up to mount point /)"'
    ' >&2\n'
    '  echo "Stopping at filesystem boundary '
    '(GIT_DISCOVERY_ACROSS_FILESYSTEM not set)." >&2\n'
    f'else\n  echo "{NOT_A_REPOSITORY}" >&2\nfi\nexit 128\n')
# The diagnostic Codex reported: an unrelated error whose path holds the
# phrase that the previous check looked for.
DUBIOUS = ("echo \"fatal: detected dubious ownership in repository at "
           "'/srv/not a git repository'\" >&2\nexit 128\n")


class SetupBlockTests(unittest.TestCase):
    """F3-04: the complete setup block lost or inverted its status."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.block = bash_blocks(ROOT / "README.md",
                                 "1. Create your workspace")[0]

    def run_block(self, without_git=False, home=None, errexit=False,
                  environment=(), **stubs):
        """Run the whole block; `git` is always a stub, never the real one.

        The default stub answers like Git outside a repository, in English
        only when LC_ALL=C. `without_git` leaves `git` off PATH entirely.
        """
        stubs.setdefault("git", OUTSIDE_GIT)
        folder = self.home / "stub-bin"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        if without_git:
            stubs.pop("git")
            for name in ("cp", "mv", "env"):
                stubs.setdefault(name, f'exec {shutil.which(name)} "$@"\n')
        for name, body in stubs.items():
            (folder / name).write_text("#!/bin/sh\n" + body)
            (folder / name).chmod(0o755)
        path = str(folder) if without_git else f"{folder}:{os.environ['PATH']}"
        done = subprocess.run(
            ["/bin/bash", *(["-e"] if errexit else []), "-c", self.block],
            cwd=ROOT, capture_output=True, text=True,
            env={**os.environ, "HOME": str(home or self.home),
                 "LANG": "de_DE.UTF-8", "LC_ALL": "", "PATH": path,
                 **dict(environment)})
        return done.returncode, done.stdout + done.stderr

    def test_git_that_cannot_check_stops_the_block(self):
        cases = {
            "git is missing": {"without_git": True},
            "git cannot run": {"git": "echo 'git: not found' >&2\nexit 127\n"},
            "git fails silently": {"git": "exit 1\n"},
            "git fails with 128 and no message": {"git": "exit 128\n"},
            "git refuses the repository": {"git": (
                "echo \"fatal: detected dubious ownership in repository "
                "at '/x'\" >&2\nexit 128\n")},
            # F3-04, recheck: only the complete expected answer means outside.
            "dubious ownership at a path naming the phrase": {"git": DUBIOUS},
            "the phrase inside another fatal error": {"git": (
                f'echo "fatal: cannot read \'/x/{NOT_A_REPOSITORY}\'" >&2\n'
                "exit 128\n")},
            "the expected line with another status": {"git": (
                f'echo "{NOT_A_REPOSITORY}" >&2\nexit 1\n')},
            "the expected line and another line": {"git": (
                f'echo "{NOT_A_REPOSITORY}" >&2\n'
                'echo "fatal: something else" >&2\nexit 128\n')},
            "the mount-point message": {"git": (
                'echo "fatal: not a git repository (or any parent up to '
                'mount point /)" >&2\nexit 128\n')},
        }
        for name, case in cases.items():
            with self.subTest(name):
                shutil.rmtree(self.home / "career-workspace",
                              ignore_errors=True)
                code, output = self.run_block(**case)
                self.assertNotEqual(code, 0, output)
                self.assertIn("could not check", output)
                self.assertNotIn("outside Git)", output)

    def test_success_outside_git_returns_0(self):
        code, output = self.run_block()
        self.assertEqual(code, 0, output)
        self.assertIn("(outside Git)", output)
        self.assertTrue((self.home / "career-workspace/.gitignore").is_file())

    def test_each_failure_returns_non_zero(self):
        cases = {
            "the copy fails": {"cp": "exit 1\n", "git": "exit 0\n"},
            "the rename fails": {"mv": "exit 1\n"},
            "it is inside Git": {"git": "echo true\nexit 0\n"},
        }
        for name, stubs in cases.items():
            with self.subTest(name):
                shutil.rmtree(self.home / "career-workspace",
                              ignore_errors=True)
                code, output = self.run_block(**stubs)
                self.assertNotEqual(code, 0, output)
                self.assertIn("STOPPED", output)

    def test_a_home_path_naming_the_phrase(self):
        home = self.home / "not a git repository"
        home.mkdir()
        code, output = self.run_block(home=home)
        self.assertEqual(code, 0, output)
        self.assertIn("(outside Git)", output)
        shutil.rmtree(home / "career-workspace")
        code, output = self.run_block(home=home, git=DUBIOUS)
        self.assertNotEqual(code, 0, output)
        self.assertIn("could not check", output)

    # F3-04, final: inherited variables could hide a working tree, and
    # under `set -e` the expected status 128 ended the block.
    def test_inherited_discovery_variables_cannot_hide_a_working_tree(self):
        # A working tree at the home folder that Git would miss if any of
        # these variables reached it.
        hidden = ('for v in "$GIT_DIR" "$GIT_WORK_TREE" "$GIT_COMMON_DIR" '
                  '"$GIT_CEILING_DIRECTORIES" "$GIT_CONFIG_PARAMETERS"; do\n'
                  f'  [ -n "$v" ] && {{ echo "{NOT_A_REPOSITORY}" >&2; '
                  'exit 128; }\ndone\necho true\nexit 0\n')
        for name, value in (("GIT_CEILING_DIRECTORIES", str(self.home)),
                            ("GIT_DIR", "/nowhere"),
                            ("GIT_WORK_TREE", "/elsewhere"),
                            ("GIT_COMMON_DIR", "/nowhere"),
                            ("GIT_CONFIG_PARAMETERS", "'core.bare=true'")):
            with self.subTest(name):
                shutil.rmtree(self.home / "career-workspace",
                              ignore_errors=True)
                code, output = self.run_block(git=hidden,
                                              environment={name: value})
                self.assertNotEqual(code, 0, output)
                self.assertIn("is inside a Git working tree", output)

    def test_status_is_read_safely_under_set_e(self):
        for name, stub, expected in (
                ("outside", OUTSIDE_GIT, "(outside Git)"),
                ("inside", "echo true\nexit 0\n", "inside a Git working tree"),
                ("dubious", DUBIOUS, "could not check"),
                ("unexpected 1", "exit 1\n", "could not check")):
            with self.subTest(name):
                shutil.rmtree(self.home / "career-workspace",
                              ignore_errors=True)
                code, output = self.run_block(errexit=True, git=stub)
                self.assertIn(expected, output)
                self.assertEqual(code == 0, name == "outside", output)

    def test_inside_a_working_tree_stops_as_inside(self):
        code, output = self.run_block(git="echo true\nexit 0\n")
        self.assertNotEqual(code, 0, output)
        self.assertIn("is inside a Git working tree", output)

    def test_existing_workspace_returns_non_zero(self):
        self.assertEqual(self.run_block()[0], 0)
        code, output = self.run_block(git="exit 0\n")
        self.assertNotEqual(code, 0, output)
        self.assertIn("already exists", output)


@unittest.skipIf(os.geteuid() == 0, "root can read anything")
class ExitContractTests(WorkspaceTest):
    """F3-06: which unreadable inputs give exit 2 and which a finding."""

    def unreadable(self, relative):
        path = self.ws / relative
        path.chmod(0)
        self.addCleanup(path.chmod, 0o644)

    def test_unreadable_source_is_a_finding(self):
        self.unreadable("profile/sources/S-0001.md")
        report = check(self.ws)
        self.assertEqual(report.exit_code(), 1)
        self.assertIn("V-04", report.rules())
        self.assertEqual(report.problems, [])

    # F3-06, verification: looking up opportunities/ raised PermissionError.
    def main_check(self):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = claims["main"](["check", "--workspace", str(self.ws)])
        return code, printed.getvalue()

    def test_unsearchable_workspace_exits_2_without_a_traceback(self):
        self.ws.chmod(0o600)
        self.addCleanup(self.ws.chmod, 0o755)
        code, output = self.main_check()
        self.assertEqual(code, 2)
        self.assertIn("opportunities: cannot be listed", output)

    def test_failed_opportunities_lookup_exits_2(self):
        real = os.lstat

        def lstat(path, *args, **kwargs):
            if str(path).endswith("/opportunities"):
                raise PermissionError(13, "Permission denied", str(path))
            return real(path, *args, **kwargs)

        self.unreadable("profile/sources/S-0001.md")
        with mock.patch("os.lstat", lstat):
            code, output = self.main_check()
            report = check(self.ws)
        self.assertEqual(code, 2)
        self.assertIn("opportunities: cannot be listed", output)
        # The unreadable source is still a finding, not a check failure.
        self.assertIn("V-04", report.rules())
        self.assertNotIn("S-0001", " ".join(report.problems))

    def test_unreadable_record_or_document_could_not_be_checked(self):
        for relative in ("facts/F-0001.md",
                         "opportunities/O-0001/prep/fit.md"):
            with self.subTest(relative):
                self.unreadable(relative)
                self.assertEqual(check(self.ws).exit_code(), 2)
                (self.ws / relative).chmod(0o644)
