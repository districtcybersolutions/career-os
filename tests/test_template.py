import os
import re
import runpy
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "template"
SKILLS = ("career-setup", "career-prepare", "career-capture")
KIT_FOLDERS = (".career-os", ".agents", ".claude")
USER_FOLDERS = ("profile", "facts", "drafts", "opportunities")


class TemplateTests(unittest.TestCase):
    def test_adapters_match_and_name_existing_workflows(self):
        for name in SKILLS:
            with self.subTest(name):
                claude = (TEMPLATE / ".claude/skills" / name / "SKILL.md").read_text()
                codex = (TEMPLATE / ".agents/skills" / name / "SKILL.md").read_text()
                wanted = set(re.findall(r"\.career-os/workflows/[a-z-]+\.md", claude))

                self.assertTrue(wanted)
                self.assertEqual(
                    wanted,
                    set(re.findall(r"\.career-os/workflows/[a-z-]+\.md", codex)))
                for path in wanted:
                    self.assertTrue((TEMPLATE / path).is_file(), path)
                self.assertIn("disable-model-invocation: true", claude)
                policy = TEMPLATE / ".agents/skills" / name / "agents/openai.yaml"
                self.assertIn("allow_implicit_invocation: false", policy.read_text())

    def test_workflows_are_written_and_name_existing_templates(self):
        for path in (TEMPLATE / ".career-os/workflows").glob("*.md"):
            with self.subTest(path.name):
                text = path.read_text()

                self.assertNotIn("outline only", text)
                for name in re.findall(r"`([a-z-]+\.md)`", text):
                    if name in ("AGENTS.md", "prepare.md", "setup.md",
                                "capture.md", "talk-track.md", "profile.md",
                                "research.md", "opportunity.md",
                                "job-description.md"):
                        continue
                    self.assertTrue(
                        (TEMPLATE / ".career-os/templates" / name).is_file(), name)

    def test_prepare_lists_every_allowed_heading(self):
        claims = runpy.run_path(str(TEMPLATE / ".career-os/tools/claims.py"))
        text = (TEMPLATE / ".career-os/workflows/prepare.md").read_text()
        section = text.split("## Headings in grounded documents")[1].split("##")
        listed = set(re.findall(r"`([^`#]+)`", section[0]))

        self.assertIn("Story", listed)
        self.assertEqual(listed - {"Story"}, claims["TITLES"])

    def test_upgrade_leaves_user_files_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder, "workspace")
            shutil.copytree(TEMPLATE, workspace)
            for name in USER_FOLDERS:
                shutil.copytree(ROOT / "examples/avery-quill" / name,
                                workspace / name, dirs_exist_ok=True)

            def user_files():
                return {p: p.read_bytes() for name in USER_FOLDERS
                        for p in (workspace / name).rglob("*") if p.is_file()}

            before = user_files()
            # The steps in README.md, "Upgrade".
            for name in KIT_FOLDERS:
                shutil.copytree(TEMPLATE / name, workspace / name,
                                dirs_exist_ok=True)
            for name in ("AGENTS.md", "CLAUDE.md"):
                shutil.copy(TEMPLATE / name, workspace / name)

            self.assertEqual(user_files(), before)

    def test_capture_commands_stop_at_a_source_collision(self):
        text = (TEMPLATE / ".career-os/workflows/capture.md").read_text()
        block = textwrap.dedent(
            re.search(r"```bash\n(.*?)```", text, re.S).group(1))
        block = (block.replace("S-NNNN", "S-0007")
                 .replace("F-OLD", "F-0001").replace("F-NEW", "F-0002"))
        for collides in (True, False):
            with self.subTest(collides=collides), \
                    tempfile.TemporaryDirectory() as folder:
                workspace = Path(folder)
                for name in ("drafts", "profile/sources", "bin"):
                    (workspace / name).mkdir(parents=True)
                (workspace / "drafts/S-0007.md").write_text("new\n")
                old = workspace / "profile/sources/S-0007.md"
                if collides:
                    old.write_text("old\n")
                stub = workspace / "bin/python3"
                stub.write_text('#!/bin/sh\necho "$@" >> calls\n')
                stub.chmod(0o755)
                path = f"{workspace / 'bin'}:{os.environ['PATH']}"

                subprocess.run(["bash", "-c", block], cwd=workspace,
                               env={**os.environ, "PATH": path},
                               capture_output=True)

                self.assertEqual(old.read_text(), "old\n" if collides else "new\n")
                self.assertEqual((workspace / "calls").exists(), not collides)


if __name__ == "__main__":
    unittest.main()
