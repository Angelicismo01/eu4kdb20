# Schemas

Generated formats use `schema_version: 1`. They are JSON for broad agent/tool compatibility; Python consumers receive dataclasses from `eu4kb.models`.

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

The index is local metadata. It is not a redistribution format for vanilla files.

## Diagnostics

Diagnostics contain severity, stable code, message, optional file/line, inferred scope path, supporting source, and suggested fix. Codes are grouped by `SYN`, `REF`, `LOC`, `SCOPE`, `MIS`, and `EVT`.

## Determinism

Committed generated JSON is key-sorted, list-sorted where order has no semantics, UTF-8, LF-terminated, and timestamp-free. `eu4kb verify` rebuilds payloads in memory and byte-compares them.
