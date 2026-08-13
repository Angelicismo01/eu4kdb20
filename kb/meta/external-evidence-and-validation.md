---
title: External evidence and CWTools validation
source: https://github.com/cwtools/cwtools-eu4-config
category: meta
description: "Explains evidence classes, pinned sources, CWTools semantics, disagreement, staleness, and conservative validation."
---

# External evidence and CWTools validation

EU4-KB separates engine rules, documented syntax, validator rules, observed implementations, project patterns, community advice, and inference. They are related but not interchangeable.

## Evidence model

- **EU4 engine rule**: established by current documentation or repeatable behavior, preferably corroborated by current vanilla.
- **Documented syntax**: stated by the current EU4 Wiki or another dated technical reference.
- **CWTools validation rule**: a machine-readable validator expectation. It is strong evidence about accepted authoring practice, not engine source code.
- **Vanilla implementation**: proof that a construct occurs in the indexed game version, not proof that every similar context accepts it.
- **Common modding pattern**: demonstrated engineering that may be reusable.
- **Public-mod example**: evidence that a composition works in that mod's dependency/version context.
- **EU4-KB inference**: a conclusion that still needs verification.

Confidence values are VERIFIED, STRONGLY_SUPPORTED, SECONDARY, VERSION_DEPENDENT, UNCERTAIN, and CONFLICTING. Preserve conflict instead of silently choosing a convenient source.

## Normalized CWTools semantics

The importer reads every CWT file from a reviewed local checkout and normalizes content roots, scopes, enums, localisation commands, modifiers, and entity/effect/trigger schemas. It records required and optional fields, cardinality, scalar or block types, numeric ranges, references, nested fields, scope annotations, documentation, exact file and line, Git revision, and URL.

Absent CWT cardinality is interpreted by CWTools as 1..1; explicit bounds override it. Double-hash comments carry validator options and triple-hash comments carry documentation. Alias rules and symbolic types remain explicit.

SCH100–SCH102 implement only unambiguous checks: required direct fields, maximum cardinality, and primitive boolean or integer types, restricted to the matching content root. More complex unions, aliases, scopes, and cross-references remain reported gaps.

The update-external command performs no network access. Review revision and license first, normalize, inspect source-diff and external-coverage, rebuild, and run all tests. The snapshot contains normalized facts and checksums, not source trees.

The Wiki inventory is metadata-only. wiki-diff compares the live baseline to local articles. Its first audit establishes a revision baseline; later audits can classify changed and unchanged pages.
