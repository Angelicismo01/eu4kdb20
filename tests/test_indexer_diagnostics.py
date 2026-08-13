import json
import tempfile
import unittest
import os
from unittest.mock import patch
from pathlib import Path

from eu4kb import KnowledgeBase
from eu4kb.diagnostics import diagnose_mod, explain_scope
from eu4kb.indexer import index_project, load_reference_registry, register_reference, resolve_reference, write_project_index

ROOT = Path(__file__).resolve().parents[1]


def write(path: Path, text: str, bom: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + data)


class IndexerDiagnosticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = KnowledgeBase.open(ROOT)

    def make_mod(self, root: Path) -> None:
        write(root / "common/scripted_effects/test.txt", "test_effect = { add_stability = 1 }\n")
        write(root / "common/scripted_triggers/test.txt", "test_trigger = { always = yes }\n")
        write(root / "common/religions/test.txt", "test_group = { test_faith = { icon = 1 color = { 1 0 0 } } }\n")
        write(root / "common/government_reforms/test.txt", "test_reform = { icon = test }\n")
        write(root / "events/test.txt", 'namespace = test\ncountry_event = { id = test.1 title = test.1.t desc = test.1.d option = { name = test.1.a missing_effect = yes } }\n')
        write(root / "missions/test.txt", """test_series = {
 slot = 1
 first_mission = { position = 1 required_missions = { missing_mission } trigger = { always = yes } effect = { every_owned_province = { add_stability = 1 } } }
 second_mission = { position = 1 required_missions = { first_mission } trigger = { test_trigger = yes } effect = { test_effect = yes } }
}
""")
        write(root / "decisions/test.txt", "country_decisions = { test_decision = { potential = { always = yes } effect = { test_effect = yes } } }\n")
        write(root / "localisation/test_l_english.yml", 'l_english:\n test.1.t:0 "Title"\n', bom=True)

    def test_indexes_symbols_religions_and_occurrences(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.make_mod(root)
            index = index_project(root)
            kinds = {(item.kind, item.name) for item in index.symbols}
            self.assertIn(("scripted_effect", "test_effect"), kinds)
            self.assertIn(("religion", "test_faith"), kinds)
            self.assertIn(("mission", "first_mission"), kinds)
            self.assertTrue(any(item.term == "add_stability" for item in index.occurrences))
            output = root / "result.json"
            write_project_index(index, output)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["kind"], "mod")
            self.assertEqual(payload["schema_version"], 2)
            self.assertEqual(payload["mission_topology"]["metrics"]["mission_count"], 2)

    def test_diagnoses_scope_layout_references_and_localization(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.make_mod(root)
            report = diagnose_mod(root, self.kb)
            codes = {item.code for item in report.diagnostics}
            self.assertIn("SCOPE001", codes)
            self.assertIn("MIS001", codes)
            self.assertIn("MIS002", codes)
            self.assertIn("REF100", codes)
            self.assertIn("LOC100", codes)
            self.assertIn("LOC101", codes)
            explained = explain_scope(root / "missions/test.txt", 3, self.kb)
            self.assertEqual(explained["inferred_scope"], "province")

    def test_vanilla_mode_is_local_metadata_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root / "common/scripted_effects/vanilla.txt", "vanilla_effect = { add_stability = 1 }\n")
            index = index_project(root, kind="vanilla")
            self.assertEqual(index.kind, "vanilla")
            self.assertTrue(any(item.name == "vanilla_effect" for item in index.symbols))
            self.assertTrue(all(not Path(item.file).is_absolute() for item in index.symbols))

    def test_mission_signature_tolerates_recovered_anonymous_block(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root / "missions/test.txt", "test_series = { slot = 1 test_mission = { position = 1 trigger = { { always = yes } } effect = { add_prestige = 1 } } }")
            index = index_project(root, diagnostics_enabled=False)
            mission = next(item for item in index.symbols if item.kind == "mission")
            self.assertIn("trigger_signature", mission.metadata)

    def test_user_local_reference_registry(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"LOCALAPPDATA": folder}):
            root = Path(folder) / "source"
            write(root / "common/scripted_effects/test.txt", "reference_effect = { add_stability = 1 }\n")
            index = index_project(root, diagnostics_enabled=False)
            output = Path(folder) / "reference.json"
            write_project_index(index, output)
            register_reference("示例 reference", output, description="test", tags=("missions",))
            self.assertEqual(resolve_reference("示例 reference"), output)
            self.assertEqual(load_reference_registry()["示例 reference"]["tags"], ["missions"])


if __name__ == "__main__":
    unittest.main()
