# EU4-KB agent contract

Use this repository as the first source for EU4 syntax. Prefer exact structured records and source-backed scope data over memory; preserve `UNCERTAIN`, `CONFLICTING`, and `VERSION_DEPENDENT` rather than converting unknowns into errors.

## Efficient evidence workflow

1. Start with one bounded query: `eu4kb get <kind> <name> --context normal --json` for a known symbol, otherwise `eu4kb search "<question>" --context short --max-results 5 --json`.
2. Expand to `full` context only for a specific record whose omitted nested data is necessary.
3. Use `sources` / `source-info` to distinguish engine documentation, CWTools validator rules, vanilla occurrences, public-mod patterns, workflow guidance, and inference.
4. Run `eu4kb references`; inspect version-matched vanilla examples when implementation evidence is needed. Use benchmark mods for architecture, never as universal engine proof or silently copied content.
5. If evidence disagrees, report the conflict and pin conclusions to the demonstrated version/context.
6. Stop retrieving once an exact record plus relevant project/vanilla precedent establishes the answer. Do not repeat the same lookup through CLI, MCP, Markdown, and web without a specific unresolved risk.

Never commit vanilla files, local indexes, external source trees, bulk mod content, or artwork. Before `update-external`, review revision/license plus `source-diff`, `wiki-diff`, and `external-coverage`.

For custom GUI, maps, governments, religions, missions, and other cross-file systems, map dependencies before editing and validate references across script, localisation, GUI/GFX, textures, history/map data, variables, event targets, and overrides.

For change requests, move from sufficient evidence to the smallest high-confidence patch and validation. Reserve broad cross-checking for conflicting, uncertain, version-sensitive, or cross-file behavior.

## Required validation

- Repository changes: run `python -m unittest discover -s tools -p "test_*.py"`, `python -m unittest discover -s tests -p "test_*.py"`, and `python -m eu4kb verify`.
- EU4 mod changes: run `validate`, `localization-check`, and `diagnose-mod`; then give exact in-game tests.
- Keep the standard-library core working and optional MCP support isolated.

## Mission trees

Before substantial mission-tree scripting, read `kb/mechanics/mission-modding.md` and `kb/mechanics/mission-tree-design.md`. Identify the target patch, inspect compatible vanilla/registered references, then design the national narrative, arcs, milestones, branch convergence/divergence, and visual topology. Produce a compact node/edge or ASCII plan with IDs, prerequisites, slots, and positions before implementation.

Geometry must express progression. Avoid filler, upward/crossing connectors, collisions, unexplained gaps, redundant edges, isolated missions, and forced symmetry. Do not invent a mutual-exclusion field. Every visible mission needs localisation, an icon, a readable trigger, and a useful reward.

After implementation run:

```text
eu4kb validate <mod-or-mission-file>
eu4kb localization-check <mod>
eu4kb diagnose-mod <mod>
eu4kb analyze-missions <mod> --mission <representative-root-or-capstone> --json
```

Review every `MIS` finding with judgment, then inspect the rendered tree in game at the target UI scale.
