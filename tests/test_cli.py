import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from eu4kb.cli import main

ROOT = Path(__file__).resolve().parents[1]


class CliAcceptanceTest(unittest.TestCase):
    def invoke(self, *arguments: str):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["--root", str(ROOT), *arguments])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_search_get_scope_and_json(self):
        code, output, _ = self.invoke("search", "add_stability", "--json", "--max-results", "1")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["answer_context"][0]["id"], "effect:add_stability")
        code, output, _ = self.invoke("get", "trigger", "has_reform", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["kind"], "trigger")
        code, output, _ = self.invoke("scope", "every_owned_province", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["entities"][0]["metadata"]["changes_scope_to"], "province")

    def test_search_budget_is_valid_and_deduplicates_provenance(self):
        code, output, _ = self.invoke(
            "search", "government reform gui", "--json", "--max-results", "20", "--max-chars", "2000"
        )
        self.assertEqual(code, 0)
        payload = json.loads(output)
        self.assertLessEqual(len(output.rstrip()), 2000)
        self.assertTrue(payload["truncated"])
        self.assertGreaterEqual(payload["returned_results"], 1)
        self.assertNotIn("sources", payload["answer_context"][0])
        self.assertTrue(payload["answer_context"][0]["citations"])
        self.assertEqual(len({item["id"] for item in payload["citations"]}), len(payload["citations"]))

    def test_related_json_uses_bounded_agent_contract(self):
        code, output, _ = self.invoke("related", "imperial_authority", "--json", "--max-results", "2")
        self.assertEqual(code, 0)
        payload = json.loads(output)
        self.assertLessEqual(payload["returned_results"], 2)
        self.assertEqual(payload["context"], "short")

    def test_index_find_examples_and_diagnose(self):
        with tempfile.TemporaryDirectory() as folder:
            mod = Path(folder) / "mod"
            script = mod / "common/scripted_effects/test.txt"
            script.parent.mkdir(parents=True)
            script.write_text("test_effect = { add_stability = 1 }\nbroken_effect = { missing_effect = yes }\n", encoding="utf-8")
            index_path = Path(folder) / "index.json"
            code, output, _ = self.invoke("index-mod", str(mod), "--output", str(index_path), "--json")
            self.assertEqual(code, 0)
            self.assertTrue(index_path.exists())
            self.assertEqual(json.loads(output)["symbols"], 2)
            code, output, _ = self.invoke("find-symbol", "test_effect", "--index", str(index_path), "--json")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output)[0]["name"], "test_effect")
            code, output, _ = self.invoke("examples", "add_stability", "--index", str(index_path), "--json")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output)[0]["term"], "add_stability")
            code, output, _ = self.invoke("diagnose-mod", str(mod), "--json")
            self.assertEqual(code, 0)  # unresolved dependency-sensitive calls are UNCERTAIN
            self.assertIn("REF100", {item["code"] for item in json.loads(output)["diagnostics"]})
            code, output, _ = self.invoke("validate", str(script), "--json")
            self.assertEqual(code, 0)
            self.assertIn("REF100", {item["code"] for item in json.loads(output)})

    def test_analyze_missions_json(self):
        with tempfile.TemporaryDirectory() as folder:
            mod = Path(folder) / "mod"
            mission_file = mod / "missions/test.txt"
            mission_file.parent.mkdir(parents=True)
            mission_file.write_text("""test_series = {
 slot = 1
 start = { icon = start position = 1 trigger = { always = yes } effect = { add_prestige = 1 } }
 finish = { icon = finish position = 3 required_missions = { start } trigger = { always = yes } effect = { add_prestige = 2 } }
}
""", encoding="utf-8")
            code, output, error = self.invoke("analyze-missions", str(mission_file), "--mission", "finish", "--json")
            self.assertEqual((code, error), (0, ""))
            payload = json.loads(output)
            self.assertEqual(payload["metrics"]["mission_count"], 2)
            missions = {item["mission"]: item for item in payload["missions"]}
            self.assertEqual(missions["finish"]["prerequisites"], ["start"])


if __name__ == "__main__":
    unittest.main()
