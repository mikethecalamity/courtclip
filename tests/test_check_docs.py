import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from check_docs import missing

KNOWN = {"SPEC.md", "docs", "docs/spec", "docs/spec/detection.md", "tools/check_docs.py"}


class MissingPaths(unittest.TestCase):
    def test_reports_a_path_that_does_not_exist(self):
        self.assertEqual(missing("SPEC.md", "ok\nsee `docs/spec/gone.md` here", KNOWN), [(2, "docs/spec/gone.md")])

    def test_finds_docs_by_name_folders_and_line_numbers(self):
        text = "`detection.md` `docs/spec/` `tools/check_docs.py:12` `SPEC.md`"
        self.assertEqual(missing("docs/spec/review.md", text, KNOWN), [])

    def test_leaves_commands_and_patterns_alone(self):
        self.assertEqual(missing("SPEC.md", "`python` `docs/spec/<topic>.md` `model: sonnet`", KNOWN), [])


if __name__ == "__main__":
    unittest.main()
