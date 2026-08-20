import json
import unittest
from pathlib import Path

from eu4kb import KnowledgeBase
from eu4kb.builder import generated_payloads, verify
from eu4kb.catalog import build_catalog

ROOT = Path(__file__).resolve().parents[1]


class CatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entities = build_catalog(ROOT / "kb")
        cls.kb = KnowledgeBase(ROOT, cls.entities)

    def test_expected_catalogs_and_exact_facts(self):
        counts = {}
        for entity in self.entities:
            counts[entity.kind] = counts.get(entity.kind, 0) + 1
        self.assertGreater(counts["effect"], 400)
        self.assertGreater(counts["trigger"], 700)
        self.assertGreater(counts["modifier"], 600)
        effect = self.kb.get("effect", "add_stability")
        self.assertEqual(effect.valid_scopes, ("country",))
        self.assertEqual(effect.sources[0].path, "kb/scripting/effects.md")
        source_line = (ROOT / effect.sources[0].path).read_text(encoding="utf-8").splitlines()[effect.sources[0].line - 1]
        self.assertTrue(source_line.startswith("| add_stability |"))

    def test_scope_transition_is_structured(self):
        scope = self.kb.get("scope", "every_owned_province")
        self.assertEqual(scope.valid_scopes, ("country",))
        self.assertEqual(scope.metadata["changes_scope_to"], "province")

    def test_search_exact_name_wins(self):
        result = self.kb.search("add_stability", limit=1)[0]
        self.assertEqual(result.entity.entity_id, "effect:add_stability")

    def test_search_typo_falls_back_to_fuzzy_names(self):
        result = self.kb.search("add_stabilty", limit=1)[0]
        self.assertEqual(result.entity.entity_id, "effect:add_stability")

    def test_generated_payloads_are_deterministic(self):
        first = json.dumps({str(key): value for key, value in generated_payloads(ROOT).items()}, sort_keys=True)
        second = json.dumps({str(key): value for key, value in generated_payloads(ROOT).items()}, sort_keys=True)
        self.assertEqual(first, second)
        self.assertTrue(verify(ROOT)["ok"])


if __name__ == "__main__":
    unittest.main()
