import json
import unittest
from pathlib import Path

from eu4kb.context import entity_context, exact_payload, search_payload
from eu4kb.knowledge import KnowledgeBase

ROOT = Path(__file__).resolve().parents[1]


class AgentContextTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = KnowledgeBase.open(ROOT)

    def test_normal_context_summarizes_oversized_schema(self):
        entity = self.kb.get("entity_schema", "on_action")
        payload = entity_context(entity, "normal")
        self.assertTrue(payload["metadata"]["fields_truncated"])
        self.assertGreater(payload["metadata"]["field_count"], 100)
        self.assertNotIn("checksum", payload["sources"][0])
        self.assertLess(len(json.dumps(payload)), 12_000)

    def test_exact_payload_downgrades_instead_of_overflowing(self):
        entity = self.kb.get("entity_schema", "on_action")
        payload = exact_payload(entity, context="full", max_chars=4_000)
        self.assertTrue(payload["found"])
        self.assertTrue(payload["truncated"])
        self.assertNotEqual(payload["context"], "full")
        self.assertLessEqual(len(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)), 4_000)

    def test_search_payload_preserves_best_match_under_budget(self):
        results = self.kb.search("on_action", limit=5)
        payload = search_payload("on_action", results, context="full", max_chars=2_000)
        self.assertEqual(payload["returned_results"], 1)
        self.assertEqual(payload["answer_context"][0]["id"], results[0].entity.entity_id)
        self.assertTrue(payload["truncated"])

        tiny = search_payload("on_action", results, context="short", max_chars=512)
        self.assertEqual(tiny["returned_results"], 1)
        self.assertLessEqual(len(json.dumps(tiny, ensure_ascii=False, indent=2, sort_keys=True)), 512)


if __name__ == "__main__":
    unittest.main()
