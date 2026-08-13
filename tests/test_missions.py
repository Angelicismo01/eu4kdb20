import unittest

from eu4kb.missions import analyze_mission_topology, select_connected_missions
from eu4kb.models import Symbol


def mission(name, slot, position, prerequisites=(), *, series="test_series", line=1, trigger="trigger", effect="effect"):
    return Symbol(
        name,
        "mission",
        "missions/test.txt",
        line,
        parent=series,
        metadata={
            "series": series,
            "slot": str(slot),
            "position": str(position),
            "required_missions": list(prerequisites),
            "icon": f"icon_{name}",
            "has_trigger": True,
            "has_effect": True,
            "trigger_signature": trigger,
            "effect_signature": effect,
        },
    )


class MissionTopologyTest(unittest.TestCase):
    def test_serializes_graph_depth_branches_and_neighbors(self):
        symbols = (
            mission("a", 1, 1),
            mission("b", 5, 1),
            mission("c", 5, 5, ("a",)),
            mission("d", 1, 5, ("b",)),
            mission("capstone", 3, 7, ("c", "d", "a")),
        )
        topology = analyze_mission_topology(symbols)
        nodes = {item.mission: item for item in topology.missions}
        self.assertEqual(nodes["capstone"].depth, 2)
        self.assertEqual(nodes["capstone"].branch, ("a", "b"))
        self.assertTrue(nodes["capstone"].convergence)
        self.assertEqual(nodes["a"].children, ("c", "capstone"))
        self.assertEqual(nodes["a"].visual_neighbors["right"], ("b",))
        codes = {item.code for item in topology.diagnostics}
        self.assertIn("MIS110", codes)  # direct-model crossing
        self.assertIn("MIS118", codes)  # a -> capstone is transitive
        payload = topology.to_dict()
        self.assertEqual(payload["schema_version"], 1)
        self.assertIn("visual_neighbors", payload["missions"][0])

    def test_cycle_and_disconnected_selection_are_explicit(self):
        symbols = (
            mission("a", 1, 1, ("b",)),
            mission("b", 1, 2, ("a",)),
            mission("isolated", 3, 1),
        )
        topology = analyze_mission_topology(symbols)
        codes = {item.code for item in topology.diagnostics}
        self.assertIn("MIS003", codes)
        self.assertIn("MIS121", codes)
        self.assertIn("MIS122", codes)
        self.assertIsNone(next(item for item in topology.missions if item.mission == "a").depth)
        selected = select_connected_missions(symbols, {"a"})
        self.assertEqual({item.name for item in selected}, {"a", "b"})

    def test_detects_repeated_content_and_missing_fields(self):
        symbols = (
            mission("a", 1, 1, trigger="same", effect="same"),
            mission("b", 1, 2, ("a",), trigger="same", effect="same"),
            mission("c", 1, 3, ("b",), trigger="same", effect="same"),
            Symbol("empty", "mission", "missions/test.txt", 10, parent="test_series", metadata={"series": "test_series", "slot": "2", "position": "1"}),
        )
        codes = {item.code for item in analyze_mission_topology(symbols).diagnostics}
        self.assertTrue({"MIS123", "MIS124", "MIS125", "MIS126", "MIS127"}.issubset(codes))


if __name__ == "__main__":
    unittest.main()
