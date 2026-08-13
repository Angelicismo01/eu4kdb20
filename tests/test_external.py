import json
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from eu4kb.cli import main
from eu4kb.diagnostics import diagnose_mod
from eu4kb.external import ingest_cwtools, wiki_delta
from eu4kb.knowledge import KnowledgeBase


ROOT = Path(__file__).resolve().parents[1]


class ExternalKnowledgeTests(unittest.TestCase):
    def test_committed_snapshot_exposes_priority_domains(self):
        kb = KnowledgeBase.open(ROOT)
        for name in ("custom_button", "golden_bull", "ai_army", "imperial_incident", "sprite_pack", "technology_group"):
            entity = kb.get("entity_schema", name)
            self.assertIsNotNone(entity, name)
            self.assertEqual(entity.sources[0].source_id, "cwtools-eu4-config")
            self.assertIn("fields", entity.metadata)

    def test_source_commands(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--root", str(ROOT), "get", "custom_button", "--json"]), 0)
            self.assertEqual(main(["--root", str(ROOT), "source-info", "cwtools-eu4-config", "--json"]), 0)
            self.assertEqual(main(["--root", str(ROOT), "wiki-diff", "--json"]), 0)
            self.assertEqual(main(["--root", str(ROOT), "external-coverage", "--json"]), 0)

    def test_wiki_delta_preserves_custom_pages(self):
        result = wiki_delta(ROOT)
        local = {item["title"] for item in result["locally_modified_page"]}
        self.assertIn("Mission tree design intelligence", local)
        self.assertEqual(result["baseline"]["oldid"], "111344")

    def test_custom_gui_required_field_diagnostic(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "common" / "custom_gui" / "bad.txt"
            target.parent.mkdir(parents=True)
            target.write_text("custom_button = { name = test_button }\n", encoding="utf-8")
            report = diagnose_mod(root, KnowledgeBase.open(ROOT))
            self.assertTrue(any(item.code == "SCH100" and "potential" in item.message for item in report.diagnostics))

    def test_snapshot_is_normalized_not_raw_cwt(self):
        payload = json.loads((ROOT / "external" / "cwtools-eu4-config.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["revision"], "a85622d368bbb7afca938ed70fdd5eda44aec769")
        self.assertGreater(len(payload["entity_schemas"]), 500)
        self.assertGreater(len(payload["content_types"]), 100)
        self.assertFalse(any(ROOT.joinpath("external").rglob("*.cwt")))


if __name__ == "__main__":
    unittest.main()
