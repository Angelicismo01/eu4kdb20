---
title: Large EU4 mod architecture and QA
source: https://gitlab.com/anbennar/anbennar-eu4-dev
category: meta
description: "Architecture guidance for namespaces, reusable script, overrides, compatibility, encoding, collision checks, and safe refactoring."
---

# Large EU4 mod architecture and QA

This guide distinguishes engine constraints from project convention.

- Reserve a short project prefix for namespaces, effects, triggers, missions, modifiers, decisions, GUI objects, sprites, variables, targets, and localisation.
- Keep event IDs namespaced and unique. Keep mission IDs globally unique.
- Split by feature or subsystem, not arbitrary line count.
- Extract repeated predicates and actions into scripted triggers and effects without hiding one-off logic.
- Treat GUI, maps, religions, governments, and missions as dependency graphs.
- Search the mod, dependencies, and indexed vanilla before renaming or deleting an identifier.
- Record intentional vanilla overrides. Understand replace_path, whole-file overrides, filename/load-order interaction, and checksum impact.
- Keep compatibility patches separate and declare the reconciled versions and files.
- Use the required localisation encoding and automate encoding scans.
- Detect duplicate definitions, IDs, localisation keys, and vanilla filename or hash collisions.
- Pin before and after versions during migration, then migrate and test one subsystem at a time.

Anbennar demonstrates subsystem-split reusable scripts, namespaced events, and encoding/hash-collision QA. Tales of Rathnir demonstrates the breadth of coordinated total-conversion map files. These are reference-only structural observations; creative content is not imported.

For safe refactoring, create an identifier and inbound-reference inventory, localisation and asset lists, an override list, and a save-compatibility note. Separate mechanical renames from behavior changes. Re-index, validate, diagnose, inspect the diff, load a new game, exercise console entry points, then test old saves only where compatibility is intended.
