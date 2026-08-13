# EU4-KB agent instructions

- Search this local KB before proposing EU4 syntax.
- Prefer exact structured entities and source-backed scope data over memory.
- Use local vanilla indexes for examples; never commit vanilla game files or indexes.
- Run `eu4kb references` and consult registered benchmark mods when vanilla alone does not demonstrate a large interconnected system.
- Preserve unknowns. `UNCERTAIN` means inspect vanilla/dependencies, not “engine error.”
- After modifying this repository, run both unittest suites and `python -m eu4kb verify`.
- After modifying an EU4 mod, run `validate`, `localization-check`, and `diagnose-mod`, then give exact in-game test steps.
- Keep the standard-library core functional; optional MCP features must remain isolated.

## External evidence intelligence

Before relying on remembered EU4 syntax:

1. Search EU4-KB and retrieve the exact entity and source metadata.
2. Use `eu4kb sources` / `source-info` to distinguish engine documentation, CWTools validation rules, local vanilla occurrences, public-mod patterns, tool workflows, and inference.
3. Inspect `EU4 Vanilla 1.37.5` for a version-matched occurrence. It proves that context, not a universal rule.
4. Use benchmark mods for architecture and composition, never to silently copy creative content.
5. If sources disagree, report `CONFLICTING` or `VERSION_DEPENDENT`, pin the patch, and verify in vanilla and game logs.

For custom GUI, maps, governments, religions, missions, and other cross-file systems, write the dependency graph before editing. Validate references across script, localisation, GUI/GFX, textures, history/map data, event targets, variables, and overrides. Read the external-evidence, custom-GUI, and large-mod architecture guides when relevant.

Review revision and license before `update-external`; inspect `source-diff`, `wiki-diff`, and `external-coverage`; rebuild and test. Commit only normalized facts and provenance, never external source trees, vanilla files, bulk mod content, or artwork.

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
