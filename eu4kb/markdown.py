"""Small deterministic Markdown reader for generated EU4 wiki pages."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MarkdownTable:
    heading: tuple[str, ...]
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    line: int


@dataclass(frozen=True)
class MarkdownDocument:
    path: Path
    metadata: dict[str, str]
    body: str
    headings: tuple[tuple[int, str, int], ...]
    tables: tuple[MarkdownTable, ...]
    body_line_offset: int = 0


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1].replace("\\\"", "\"")
    return value


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---\n", 4)
    if end < 0:
        return {}, text
    metadata: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = _unquote(value)
    return metadata, text[end + 5 :]


def split_table_row(line: str) -> list[str]:
    """Split a generated GFM row, preserving escaped pipes."""
    content = line.strip()
    if content.startswith("|"):
        content = content[1:]
    if content.endswith("|") and not content.endswith("\\|"):
        content = content[:-1]
    cells: list[str] = []
    current: list[str] = []
    escaped = False
    for char in content:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "|":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    if escaped:
        current.append("\\")
    cells.append("".join(current).strip())
    return cells


def _is_separator(line: str) -> bool:
    cells = split_table_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells)


def read_document(path: Path) -> MarkdownDocument:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    metadata, body = parse_frontmatter(text)
    body_line_offset = text[: len(text) - len(body)].count("\n")
    headings: list[tuple[int, str, int]] = []
    tables: list[MarkdownTable] = []
    heading_stack: list[tuple[int, str]] = []
    lines = body.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if match:
            level, title = len(match.group(1)), match.group(2)
            headings.append((level, title, index + 1))
            heading_stack = [entry for entry in heading_stack if entry[0] < level]
            heading_stack.append((level, title))
        if line.lstrip().startswith("|") and index + 1 < len(lines) and _is_separator(lines[index + 1]):
            headers = tuple(split_table_row(line))
            rows: list[tuple[str, ...]] = []
            cursor = index + 2
            while cursor < len(lines) and lines[cursor].lstrip().startswith("|"):
                cells = split_table_row(lines[cursor])
                cells += [""] * max(0, len(headers) - len(cells))
                rows.append(tuple(cells[: len(headers)]))
                cursor += 1
            tables.append(MarkdownTable(tuple(title for _, title in heading_stack), headers, tuple(rows), index + 1))
            index = cursor
            continue
        index += 1
    return MarkdownDocument(path, metadata, body, tuple(headings), tuple(tables), body_line_offset)


def plain_text(value: str) -> str:
    value = value.replace("<br>", "\n").replace("&lt;", "<").replace("&gt;", ">")
    value = re.sub(r"!\[([^]]*)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"(`+|\*\*|__|(?<!\w)[*_](?!\w))", "", value)
    return re.sub(r"[ \t]+", " ", value).strip()


def code_examples(value: str) -> tuple[str, ...]:
    found = [plain_text(item) for item in re.findall(r"`([^`]+)`", value)]
    if not found and "=" in value:
        found = [plain_text(value)]
    return tuple(dict.fromkeys(item for item in found if item))
