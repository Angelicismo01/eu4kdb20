# AI-agent usage

Use EU4-KB before guessing EU4 syntax or engine behavior.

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
eu4kb search "custom religion interface localisation" --json --max-results 8
eu4kb get article "Religion modding" --json
eu4kb get effect change_religion --json
eu4kb index-mod .
eu4kb examples coptic --index <local-vanilla-index>
eu4kb diagnose-mod . --json
```

Do not treat a missing local definition as automatically invalid: vanilla, DLC, or another dependency may own it. Do treat a documented scope mismatch with a fully inferred scope path as an error. Never invent version history when an entity's version fields are unknown.

## Debugging workflow

For raw localisation keys, check `localization-check` first. For a missing mission tree, inspect syntax, duplicate IDs/positions, dependencies, and localisation, then consult `Mission modding`. For effects that do nothing, retrieve the exact effect and inspect the scope path. For GUI or sprite failures, search both the interface and graphical-asset articles and index local `.gui`/`.gfx` usage.

