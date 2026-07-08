# EU4 Modding Knowledge Base — Design

**Date:** 2026-07-08
**Status:** Approved
**Goal:** Convert the 71 locally saved EU4 wiki pages (`~/Downloads/eu4wiki/`) into a clean, offline Markdown knowledge base that the `eu4-modding` skill serves to every future modding session — replacing unreliable live wiki fetching/parsing.

## Background

The `eu4-modding` skill (`~/.claude/skills/eu4-modding/`) reads wiki pages via
`scripts/wiki-read.py`, which falls back through cache → direct fetch → Wayback.
Direct fetching is Cloudflare-blocked and the Wayback path uses crude regex
text extraction that destroys tables — and the big reference pages (Triggers,
Effects, Modifier list, Defines) are almost entirely tables. Mitchell saved all
71 modding-relevant pages as complete HTML, covering every "X modding" page,
all scripting references, and one Paradox forum thread.

**Decision (Mitchell):** build the KB in the `eu4-kb` project (source of
truth), publish the built output into the skill. Architecture: one clean
Markdown file per wiki page plus an index — no search database, no distilled
layer (may be added later as separate cards).

## 1. Project layout

```
eu4-kb/
  raw/               # the 71 saved .html files + Province_ID_map.png copied
                     #   from Downloads (~11MB; the browser "_files" asset
                     #   dirs are NOT copied)
  kb/
    INDEX.md         # every page: title — one-line description, grouped by category
    scripting/       # triggers, effects, scopes, modifier-list, variables,
                     #   on-actions, defines, customizable-localization, …
    mechanics/       # estate-modding, mission-modding, event-modding, …
    assets/          # model-modding, music-modding, graphical-asset-modding, …
    meta/            # mod-structure, mod-troubleshooting, checksum,
                     #   save-game-editing, console-commands, …
    images/
      province-id-map.png   # full-res 5632×2048 province ID map (saved
                            #   standalone in the dump); readable by Claude
                            #   to locate provinces visually
  tools/
    manifest.json    # title → {filename, category, description}; checked in,
                     #   hand-tunable; the build reads it as the page registry
    build_kb.py      # converter: raw/*.html → kb/**/*.md (+ QC report)
    publish.sh       # copies kb/ → ~/.claude/skills/eu4-modding/reference/wiki/
  docs/superpowers/specs/   # this document
```

The project gets `git init` so KB rebuilds are diffable and specs are
committed. `raw/` is committed too (~10MB of HTML) so the build is
reproducible without the Downloads folder.

## 2. Conversion pipeline (`tools/build_kb.py`)

- **Standard library only** (`html.parser`). No pip dependencies.
- Anchor on the MediaWiki content container (`mw-parser-output` /
  `mw-content-text`); everything outside it (nav, sidebar, footer, category
  links) is dropped.
- Conversions:
  - Headings → `##`/`###`… preserving hierarchy; `[edit]` links stripped.
  - `<pre>` / `<code>` blocks → fenced code blocks (the wiki's script examples).
  - Lists (`ul`/`ol`, nested) → Markdown lists.
  - **Tables → GitHub Markdown tables, every row preserved.** Cell-internal
    line breaks become `<br>`. Icon-only cells keep their `alt` text; pure
    decoration images are dropped.
  - Wiki links to one of our 71 pages → relative links to the sibling `.md`;
    all other links → plain text.
- Each output file starts with YAML frontmatter:
  `title`, `source` (canonical wiki URL), `category`, `description`.
- Special cases:
  - The Paradox forum thread ("List of Effects, Modifiers, Scopes, Triggers,
    and Localization Strings") is XenForo HTML, not MediaWiki — it gets a
    dedicated extractor that keeps **only the first post** (it holds the
    lists that matter; replies are discarded).
  - `Province_ID_map.png` (full-res 5632×2048, saved standalone in the dump)
    is copied as-is to `kb/images/province-id-map.png` and linked from the
    map-modding page and `INDEX.md`. It is the one image the KB keeps.
  - "Run files2" is a duplicate save of "Run files" (12-byte size delta);
    verified-then-dropped at build time.
- `kb/INDEX.md` is generated from `manifest.json`: one line per page
  (`- [Title](category/file.md) — description`), grouped by category.

## 3. Skill integration

- `tools/publish.sh` copies `kb/` into
  `~/.claude/skills/eu4-modding/reference/wiki/` (delete-and-replace so
  removals propagate).
- `wiki-read.py` gains **step 0 — local KB**: before cache/network, resolve
  the requested title against `reference/wiki/**` using normalized matching
  ("Estate modding" ≡ "Estate_modding" ≡ "estate-modding") and print the
  Markdown, reporting `source: kb` on stderr. The existing
  cache → direct → wayback chain remains the fallback for wiki pages that are
  not among the 71.
- `SKILL.md` and `reference/gotchas.md` get one-line updates: the local KB is
  the primary wiki source and works offline.

## 4. Verification

Build-time QC (any failure fails the build, per page):

- No leftover `<tag>` fragments in output Markdown.
- Markdown table row count == source `<tr>` count within the content div.
- Fenced code block count == source `<pre>` count.
- Output length ≥ 1,000 characters of body text (guards against silent
  extraction misses; every saved page is a substantive article).

Post-build spot checks:

- Known entries appear in the right pages/tables — e.g. `add_adm_power` in
  `scripting/effects.md`, `discipline` in `scripting/modifier-list.md`.
- End-to-end: `wiki-read.py "Estate modding"` returns the local KB copy with
  `source: kb`.

## Out of scope (possible follow-up cards)

- Distilled cheatsheets (cross-page scripting patterns, ID ranges).
- Full-text search tooling (unnecessary at 71 pages; Grep suffices).
- Fetching/converting wiki pages beyond the saved 71.
