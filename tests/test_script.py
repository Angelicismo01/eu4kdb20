import unittest
import tempfile
from pathlib import Path

from eu4kb.script import Assignment, Block, Scalar, parse, parse_file, walk


class ScriptParserTest(unittest.TestCase):
    def test_nested_assignments_comments_and_lists(self):
        result = parse('root = { # comment\n values = { one two } quoted = "a \\"b\\"" }')
        self.assertEqual(result.issues, ())
        root = next(result.root.assignments("root"))
        self.assertIsInstance(root.value, Block)
        self.assertEqual(root.value.first_scalar("quoted"), 'a \\"b\\"')
        values = next(root.value.assignments("values"))
        self.assertEqual([item.value for item in values.value.items if isinstance(item, Scalar)], ["one", "two"])

    def test_reports_unbalanced_braces_and_quotes(self):
        result = parse('x = { y = "broken')
        messages = [issue.message for issue in result.issues]
        self.assertIn("unterminated quoted string", messages)
        self.assertIn("unclosed block", messages)

    def test_reports_extra_closing_brace(self):
        result = parse("x = yes }")
        self.assertTrue(any("unexpected closing" in issue.message for issue in result.issues))

    def test_walk_preserves_ancestors(self):
        result = parse("a = { b = { c = yes } }")
        entries = [(item.key, [ancestor.key for ancestor in ancestors]) for item, ancestors in walk(result.root)]
        self.assertIn(("c", ["a", "b"]), entries)

    def test_cp1252_script_files_are_supported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.txt"
            path.write_bytes('name = "España"\n'.encode("cp1252"))
            self.assertEqual(parse_file(path).root.first_scalar("name"), "España")


if __name__ == "__main__":
    unittest.main()
