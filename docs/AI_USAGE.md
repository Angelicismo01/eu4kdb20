# AI-agent usage

Use EU4-KB before guessing EU4 syntax or engine behavior.

## Evidence-first retrieval

Use `eu4kb get <name>` for a unique structured entity, or the explicit kind/name form. Start searches with `--context short --max-results 5`; retrieve only the winning exact entity at `normal`, and request `full` only when a specific omitted nested schema is necessary. Inspect `sources`, `source-info`, `wiki-diff`, and `external-coverage` before treating external material as current. A CWTools schema is a validation rule, a vanilla occurrence is an observed implementation, and a public mod is a pattern example; none automatically substitutes for an engine rule.

For custom GUI and other cross-file systems, plan the dependency graph before generation. Search local vanilla for exact usage, preserve uncertainty and version metadata, then validate and check the game logs.

## Implementation workflow

1. Identify the target EU4 version. If unknown, say so.
2. Search the KB for the mechanic and required file types.
3. Retrieve exact effects, triggers, modifiers, and scope transitions.
4. Index the user's mod and, when locally available, their vanilla installation.
5. Inspect real local examples rather than copying game files into a project.
6. Make the smallest project-consistent change.
7. Run `validate`, `localization-check`, and `diagnose-mod`.
8. Report citations, remaining `UNCERTAIN` findings, and an in-game test checklist.

Example:

```powershell
eu4kb search "custom religion interface localisation" --json --context short --max-results 5
eu4kb get article "Religion modding" --json
eu4kb get effect change_religion --json
eu4kb index-mod .
eu4kb examples coptic --index <local-vanilla-index>
eu4kb diagnose-mod . --json
```

Do not treat a missing local definition as automatically invalid: vanilla, DLC, or another dependency may own it. Do treat a documented scope mismatch with a fully inferred scope path as an error. Never invent version history when an entity's version fields are unknown.

## Debugging workflow

For raw localisation keys, check `localization-check` first. For a missing mission tree, inspect syntax, duplicate IDs/positions, dependencies, and localisation, then consult `Mission modding`. For effects that do nothing, retrieve the exact effect and inspect the scope path. For GUI or sprite failures, search both the interface and graphical-asset articles and index local `.gui`/`.gfx` usage.

## Mission-tree creation workflow

Mission trees must be planned as designed graphs before EU4 script is written. Read `Mission modding` for established syntax and `Mission tree design intelligence` for graph, narrative, geometry, progression, and quality guidance.

```text
National narrative
  -> major campaign arcs
  -> mission branches
  -> major milestones
  -> convergence/divergence
  -> visual topology
  -> requirements/rewards
  -> EU4 implementation
  -> topology validation
  -> rendered-layout refinement
```

The planning artifact should include mission IDs, branch/arc, narrative role, prerequisites, slot, position, milestone status, requirement concept, and reward concept. Include an ASCII sketch for a large tree. Do not reduce this to one vertical list per category: use intentional expansion, parallelism, convergence, splitting, and reconnection where the campaign narrative supports them.

Ask these questions before scripting:

- Does the geometry express the nation's starting problem and campaign fantasy?
- Are political, military, economic, religious, diplomatic, colonial, cultural, and alternative-history sections visually distinct without becoming isolated spreadsheets?
- Are asymmetry, empty space, long branches, and offsets intentional?
- Do major milestones anchor the layout and do capstones synthesize substantial prior arcs?
- Does progression move believably from early through middle to late game?
- Does every mission have a distinct purpose, interesting requirement, worthwhile reward, suitable icon, and localisation?
- Are alternative paths mechanically enforced with verified target-version patterns rather than implied by geometry alone?

Use local examples as evidence, not templates:

```powershell
eu4kb references
eu4kb examples required_missions --reference "EU4 Vanilla 1.37.5" --json
eu4kb examples required_missions --reference "Enter the Desolate Ground - Original" --json
eu4kb find-symbol <mission> --reference "Lotharingian - Enter the Desolate Ground (English)" --json
```

After scripting, analyze the exact connected graph or mission file:

```powershell
eu4kb analyze-missions <mod> --mission <mission-id> --json
eu4kb analyze-missions <mod> --series <series-id> --json
eu4kb analyze-missions <mod>\missions\<file>.txt --json
```

The JSON topology exposes each mission's coordinate, prerequisites, children, longest-path depth, root-derived branch, convergence/divergence, component, and nearest visual neighbors. Review warnings for crossing connectors, excessive dimensions, gaps, collisions, upward/long edges, redundant chains, linearity, branch imbalance, weak convergence, isolation, and repeated requirements/rewards. Because actual connector routing and UI scale remain engine concerns, finish with an in-game visual pass.
