# Architecture

## Design goals

EU4-KB separates four concerns that the original Markdown-only system combined:

1. human-readable documentation in `kb/`;
2. typed, provenance-backed facts in `data/` and `index/entities.json`;
3. retrieval/index artifacts under `index/` and local `.eu4kb` indexes;
4. parsing and validation in the importable `eu4kb` package.

The normal path is dependency-free, local, deterministic, and serverless.

```text
saved source HTML (optional/private)
  -> tools/build_kb.py AST conversion + QC
  -> kb/**/*.md
  -> eu4kb.markdown semantic reader
  -> eu4kb.catalog typed extraction
  -> data/*.json + index/*.json
  -> KnowledgeBase API
       |-> CLI
       |-> diagnostics
       `-> optional MCP adapter

local mod or game installation
  -> Clausewitz lexer/parser
  -> symbol + occurrence + localisation index
  -> cross-file diagnostics / example retrieval
```

## KEEP / REFACTOR / REPLACE / ADD assessment

### KEEP

- Standard-library HTML parsing and deterministic Markdown.
- One readable file per source page and the curated registry.
- Table-row, fence, leftover-HTML, and minimum-content quality gates.
- Committed `kb/`, source attribution, province map, and compatibility scripts.

### REFACTOR

- Conversion writes through a staging directory and preflights all private inputs.
- Markdown parsing, structured extraction, retrieval, indexing, and diagnostics are reusable modules.
- Untyped registry data becomes immutable dataclass records at API boundaries.
- Tests cover both historical conversion behavior and the new runtime.

### REPLACE

- The old manifest is no longer the only retrieval mechanism.
- Linear page selection is supplemented by exact symbol lookup and weighted search.
- Destructive rebuild-before-validation behavior is removed.

### ADD

- Provenance checksums, heading/line citations, aliases, relationships, and structured catalogs.
- Clausewitz parsing, EU4 localisation parsing, mod/vanilla symbol indexes, bounded snippets.
- Scope inference and conservative cross-file diagnostics.
- Agent-sized JSON, version-aware filtering, Python API, and optional MCP.

## Modules

- `models.py`: stable dataclasses and serialization.
- `markdown.py`: frontmatter, heading, and GFM-table parsing.
- `catalog.py`: source-backed effect/trigger/scope/modifier extraction.
- `builder.py`: deterministic committed artifacts.
- `search.py`: dependency-free weighted lexical retrieval.
- `knowledge.py`: public facade and version filtering.
- `script.py`: tolerant lexer, AST, locations, and traversal.
- `localization.py`: EU4 YAML-like localisation and encoding rules.
- `indexer.py`: project symbols, occurrences, snippets, fingerprints.
- `diagnostics.py`: syntax/reference/localisation/mission/scope findings.
- `missions.py`: mission graph extraction, topology serialization, and conservative visual-design analysis.
- `cli.py` and `mcp_server.py`: thin adapters.

## Information preserved and lost

The historical converter preserves headings, paragraphs, inline emphasis/code, preformatted blocks, nested lists, definition lists, tables with colspan/rowspan expansion, known links, image alt text, captions, and page provenance. It intentionally drops navigation chrome, edit links, notices, most external links, most images, CSS classes, arbitrary data attributes, and the distinction between some rich table/list structures once flattened. Structured extraction therefore only claims facts supported by retained headings and tables.

## Failure model

Malformed documentation pages fail independently during legacy conversion. Generated catalogs only replace changed files. `verify` computes expected artifacts without mutating them. Mod parsing is tolerant: syntax issues are retained alongside symbols recovered from the rest of the file. Dependency-sensitive reference findings remain non-definitive.

Mission topology is derived from indexed mission symbols. Layout analysis is component-scoped so unrelated conditional trees that reuse coordinates are not automatically treated as one canvas. Direct-segment connector checks are approximations and are reported as review findings; the engine's final routed rendering still requires an in-game check.

## Performance

Committed entities load from JSON; exact lookup is a dictionary access. Search pre-normalizes fields once per `KnowledgeBase` instance. Project indexes cap occurrences per term and store relative paths. Source fingerprints hash relative paths and file contents for deterministic identity. A future cache can pair those hashes with mtimes for incremental reparsing; the current implementation favors correctness over a stale-cache risk.

## Boundaries

EU4-KB is not the EU4 engine parser. It cannot prove rules absent from documentation or local game data, fully resolve replace-path/load-order/DLC interactions, or infer every ROOT/FROM/PREV transition. Those gaps are explicit rather than filled with guessed knowledge.
