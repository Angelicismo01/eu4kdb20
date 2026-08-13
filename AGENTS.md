# EU4-KB agent instructions

- Search this local KB before proposing EU4 syntax.
- Prefer exact structured entities and source-backed scope data over memory.
- Use local vanilla indexes for examples; never commit vanilla game files or indexes.
- Run `eu4kb references` and consult registered benchmark mods when vanilla alone does not demonstrate a large interconnected system.
- Preserve unknowns. `UNCERTAIN` means inspect vanilla/dependencies, not “engine error.”
- After modifying this repository, run both unittest suites and `python -m eu4kb verify`.
- After modifying an EU4 mod, run `validate`, `localization-check`, and `diagnose-mod`, then give exact in-game test steps.
- Keep the standard-library core functional; optional MCP features must remain isolated.
