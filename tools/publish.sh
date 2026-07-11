#!/usr/bin/env bash
# Publish the built KB into the eu4-modding skill.
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)/kb"
DEST="${EU4_SKILL_DIR:-$HOME/.claude/skills/eu4-modding}/reference/wiki"
[ -f "$SRC/INDEX.md" ] || { echo "error: kb/ not built (run tools/build_kb.py)" >&2; exit 1; }
rm -rf "$DEST"
mkdir -p "$DEST"
cp -r "$SRC/." "$DEST/"
echo "published $(find "$DEST" -name '*.md' | wc -l) md files -> $DEST"
