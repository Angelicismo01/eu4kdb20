import tempfile
import unittest
from pathlib import Path

from eu4kb.localization import parse_localization, scan_localization


class LocalizationTest(unittest.TestCase):
    def test_bom_entries_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test_l_english.yml"
            path.write_bytes(b"\xef\xbb\xbf" + 'l_english:\n key:0 "Text"\n key:0 "Again"\n'.encode())
            result = parse_localization(path)
            self.assertEqual([item.key for item in result.entries], ["key", "key"])
            self.assertTrue(any(item.code == "LOC005" for item in result.diagnostics))
            self.assertFalse(any(item.code == "LOC001" for item in result.diagnostics))

    def test_missing_bom_and_malformed_line(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test_l_english.yml"
            path.write_text('l_english:\n broken line\n', encoding="utf-8")
            result = parse_localization(path)
            self.assertEqual({item.code for item in result.diagnostics}, {"LOC001", "LOC004"})

    def test_rejects_american_folder_spelling(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "localization").mkdir()
            result = scan_localization(root)
            self.assertTrue(any(item.code == "LOC007" for item in result.diagnostics))


if __name__ == "__main__":
    unittest.main()
