# Schemas

Committed generated formats use `schema_version: 1`. Local project indexes use schema version 2 after mission topology was added. They are JSON for broad agent/tool compatibility; Python consumers receive dataclasses from `eu4kb.models` and `eu4kb.missions`.

## Entity

Required fields are `id`, `name`, `kind`, `description`, `category`, `confidence`, `valid_scopes`, `examples`, `aliases`, `related`, and `sources`. Optional fields include parameters, introduced/deprecated versions, and kind-specific metadata.

`id` is `<kind>:<name>`. Source records can include local path, upstream title/URL, heading, line, EU4 version, saved date, and SHA-256 checksum. Unknown facts are omitted or null; they are not synthesized.

## Project index

A local mod/vanilla index contains:

- `kind` and `source_root`;
- descriptor or launcher version/build metadata when locally available;
- deterministic `source_fingerprint` based on relative paths and content hashes;
- file count;
- symbols (`name`, `kind`, relative `file`, `line`, optional end/parent/metadata);
- bounded occurrences (`term`, relative file, line, context, snippet);
- localisation keys;
- parse/index diagnostics.
- `mission_topology` when missions are present.

The index is local metadata. It is not a redistribution format for vanilla files.

## Mission topology

Mission topology uses its own `schema_version: 1` and contains:

- `source`, graph `metrics`, and prerequisite-connected `components`;
- directed edges from prerequisite to child, including known endpoint coordinates;
- mission nodes with `mission`, `position`, `slot`, `series`, `prerequisites`, `children`, `depth`, `branch`, `convergence`, `divergence`, `visual_neighbors`, `component`, file, and line;
- technical and design diagnostics.

`branch` is the sorted set of local roots that reach the node. `depth` is the longest local prerequisite path and is null for cyclic nodes. `visual_neighbors` records nearest same-row/same-column nodes plus coordinate collisions. Missing coordinates remain null; the analyzer does not fabricate implicit positions.

## Diagnostics

Diagnostics contain severity, stable code, message, optional file/line, inferred scope path, supporting source, and suggested fix. Codes are grouped by `SYN`, `REF`, `LOC`, `SCOPE`, `MIS`, and `EVT`. Mission codes include graph validity, coordinates, dimensions, spacing, direct-model connector crossings/collisions, linearity, branch balance, weak convergence, repeated trigger/effect structure, and missing mission content.

## Determinism

Committed generated JSON is key-sorted, list-sorted where order has no semantics, UTF-8, LF-terminated, and timestamp-free. `eu4kb verify` rebuilds payloads in memory and byte-compares them.
