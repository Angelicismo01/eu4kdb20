# Local reference corpora

EU4-KB can register local indexes by friendly name. The registry lives under the user's local application-data directory and is never committed, because it contains machine-specific paths and fingerprints.

```powershell
eu4kb index-vanilla <game-root> --register "EU4 Vanilla"
eu4kb index-mod <mod-root> --no-diagnostics --register "Example total overhaul" --tag missions --tag events
eu4kb references --json
eu4kb examples add_stability --reference "EU4 Vanilla"
eu4kb find-symbol my_mission --reference "Example total overhaul"
```

Reference indexes preserve metadata and bounded snippets only. They do not copy source corpora into EU4-KB.

Use `--no-diagnostics` for a third-party corpus being indexed only as a source of examples. Omit it when indexing a mod you are actively validating.

## Enter the Desolate Ground benchmark

This workstation registers the installed two-part Workshop mod as a benchmark for large, interconnected content:

- `Enter the Desolate Ground - Original` — Workshop `3047072888`, descriptor version `1.254`, supported EU4 `1.37.5`; the full mission, decision, disaster, and event implementation.
- `Lotharingian - Enter the Desolate Ground (English)` — Workshop `3642470524`, supported EU4 `1.37.5`; the installed English translation/override, dependent on the original.

Use the English reference for readable translated overrides and the original reference for complete implementation coverage. Useful queries include:

```powershell
eu4kb examples required_missions --reference "Enter the Desolate Ground - Original"
eu4kb examples add_country_modifier --reference "Enter the Desolate Ground - Original"
eu4kb find-symbol EDG_AK2_A1_2_effect --reference "Enter the Desolate Ground - Original"
eu4kb find-symbol EDG_mission_BRI --reference "Lotharingian - Enter the Desolate Ground (English)"
```

Only local indexes and registry metadata are created; no Workshop source content is committed.
