"""E1: cases.toml and the fixture folders must agree."""
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_cases(fixtures):
    with open(fixtures / "cases.toml", "rb") as file:
        return tomllib.load(file).get("case", [])


def find_problems(fixtures):
    """Return a list of problems. An empty list means all is well."""
    cases = load_cases(fixtures)
    if not cases:
        return ["no cases were loaded"]

    problems = []
    names = set()
    for case in cases:
        name = case.get("name", "")
        if not name:
            problems.append("a case has no name")
            continue
        if name in names:
            problems.append(f"{name}: duplicate name")
        names.add(name)

        exit_code = case.get("exit")
        if type(exit_code) is not int or exit_code not in (0, 1, 2):
            problems.append(f"{name}: exit must be 0, 1 or 2")

        folder = fixtures / "cases" / name
        if not folder.is_dir():
            problems.append(f"{name}: folder is missing")
            continue
        for document in case.get("documents", {}):
            if not (folder / document).is_file():
                problems.append(f"{name}: {document} is missing")

    folders = {entry.name for entry in (fixtures / "cases").iterdir() if entry.is_dir()}
    for name in sorted(folders - names):
        problems.append(f"{name}: folder is not listed in cases.toml")
    return problems


class FixtureTests(unittest.TestCase):
    def test_real_fixtures_are_consistent(self):
        self.assertEqual(find_problems(FIXTURES), [])

    def test_broken_copy_is_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "fixtures"
            shutil.copytree(FIXTURES, copy)
            shutil.rmtree(copy / "cases" / "valid")
            (copy / "cases" / "extra").mkdir()

            problems = find_problems(copy)

            self.assertIn("valid: folder is missing", problems)
            self.assertIn("extra: folder is not listed in cases.toml", problems)

    def test_zero_cases_is_a_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "cases.toml").write_text("")
            self.assertEqual(find_problems(Path(tmp)), ["no cases were loaded"])

    def test_boolean_exit_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "fixtures"
            shutil.copytree(FIXTURES, copy)
            toml_file = copy / "cases.toml"
            text = toml_file.read_text()
            toml_file.write_text(text.replace("exit = 0", "exit = true", 1))

            self.assertIn("valid: exit must be 0, 1 or 2", find_problems(copy))


if __name__ == "__main__":
    unittest.main()
