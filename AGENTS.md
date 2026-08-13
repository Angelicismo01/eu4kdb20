# EU4-KB agent instructions

- Search this local KB before proposing EU4 syntax.
- Prefer exact structured entities and source-backed scope data over memory.
- Use local vanilla indexes for examples; never commit vanilla game files or indexes.
- Run `eu4kb references` and consult registered benchmark mods when vanilla alone does not demonstrate a large interconnected system.
- Preserve unknowns. `UNCERTAIN` means inspect vanilla/dependencies, not “engine error.”
- After modifying this repository, run both unittest suites and `python -m eu4kb verify`.
- After modifying an EU4 mod, run `validate`, `localization-check`, and `diagnose-mod`, then give exact in-game test steps.
- Keep the standard-library core functional; optional MCP features must remain isolated.

## Mission-tree design intelligence

When asked to create or substantially revise an EU4 mission tree, do not begin by writing mission script. Treat the tree as a designed narrative graph and complete this workflow first:

```text
National narrative
↓
Major campaign arcs
↓
Mission branches
↓
Major milestones
↓
Branch convergence/divergence
↓
Visual topology
↓
Mission requirements/rewards
↓
EU4 implementation
↓
Topology validation
↓
Visual/layout refinement
```

Before implementation:

1. Read `kb/mechanics/mission-modding.md` and `kb/mechanics/mission-tree-design.md`.
2. Identify the target EU4 patch and inspect `eu4kb references`.
3. Inspect compatible vanilla trees for exact syntax and structural precedent. For ambitious interconnected systems, also inspect `Enter the Desolate Ground - Original` and `Lotharingian - Enter the Desolate Ground (English)`; learn from topology, pacing, and integration without copying content blindly.
4. Write a short national narrative and list the major political, military, economic, religious, diplomatic, colonial, cultural, and alternative-history arcs that genuinely belong.
5. Draft a node/edge plan or ASCII sketch with mission IDs, narrative roles, branches, major milestones, convergence/divergence, slots, and positions.
6. Explain intentional symmetry/asymmetry, whitespace, section boundaries, and capstone placement. Geometry must reflect the nation's story; do not force one universal shape.
7. Define meaningful requirements and rewards only after the graph works. Reject filler, repeated objectives/rewards, and missions without a distinct purpose.

Implementation rules:

- Know how each series `slot`, mission `position`, and `required_missions` edge will render before committing coordinates.
- Prefer explicit positions for deliberately designed layouts. Account for generic/specific overrides and potential-gated series.
- Avoid crossing or upward connectors, line/node collisions, unexplained gaps, isolated missions, excessive scrolling, monotonous columns, chaotic width, and transitively redundant edges.
- Use expansion, convergence, splitting, and reconnection only when they express campaign progression. Make major milestones visual anchors and earn capstones through substantial convergence where appropriate.
- Make early missions address the starting situation, middle missions develop the state, and late missions deliver earned transformations.
- Do not invent a mutual-exclusion mission field. Verify target-version mechanics and enforce alternative paths with documented script patterns; visual separation alone is not mechanical exclusivity.
- Give every visible mission its `_title` and `_desc`, a suitable icon, a readable trigger, a worthwhile effect, and useful province highlighting where appropriate.

After implementation, run:

```text
eu4kb validate <mod-or-mission-file>
eu4kb localization-check <mod>
eu4kb diagnose-mod <mod>
eu4kb analyze-missions <mod> --mission <representative-root-or-capstone> --json
```

Review topology fields (`mission`, `position`, `slot`, `prerequisites`, `children`, `depth`, `branch`, `convergence`, `divergence`, and `visual_neighbors`) and every `MIS` finding. `INFO` and `UNCERTAIN` design findings require judgment; they are not automatic engine failures. Finally open the tree in game and refine it at the target resolution/UI scale. Static coordinates cannot prove the rendered tree is beautiful.
