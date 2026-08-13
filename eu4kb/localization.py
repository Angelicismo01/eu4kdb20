"""EU4 localisation parser and encoding/format diagnostics."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .models import Diagnostic

HEADER = re.compile(r"^l_([a-z_]+):\s*$")
ENTRY = re.compile(r'^\s*([A-Za-z0-9_.-]+):(\d*)\s+"((?:\\.|[^"\\])*)"\s*(?:#.*)?$')


@dataclass(frozen=True)
class LocalizationEntry:
    key: str
    text: str
    language: str
    file: str
    line: int
    version: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "text": self.text,
            "language": self.language,
            "file": self.file,
            "line": self.line,
            "version": self.version,
        }


@dataclass(frozen=True)
class LocalizationResult:
    entries: tuple[LocalizationEntry, ...]
    diagnostics: tuple[Diagnostic, ...]


def parse_localization(path: Path, *, root: Path | None = None) -> LocalizationResult:
    relative = path.relative_to(root).as_posix() if root else path.as_posix()
    raw = path.read_bytes()
    diagnostics: list[Diagnostic] = []
    if not raw.startswith(b"\xef\xbb\xbf"):
        diagnostics.append(Diagnostic("WARNING", "LOC001", "EU4 localisation file is not UTF-8 with BOM", relative, 1, suggestion="Save the file as UTF-8 with BOM."))
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        diagnostics.append(Diagnostic("ERROR", "LOC002", f"localisation file is not valid UTF-8: {exc}", relative, exc.start + 1))
        text = raw.decode("utf-8-sig", errors="replace")
    lines = text.splitlines()
    language = ""
    entries: list[LocalizationEntry] = []
    seen: dict[str, int] = {}
    first_content = next(((number, value) for number, value in enumerate(lines, 1) if value.strip() and not value.lstrip().startswith("#")), None)
    if first_content:
        match = HEADER.fullmatch(first_content[1].strip())
        if match:
            language = match.group(1)
        else:
            diagnostics.append(Diagnostic("ERROR", "LOC003", "first content line must be an l_<language>: header", relative, first_content[0]))
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or HEADER.fullmatch(stripped):
            continue
        match = ENTRY.fullmatch(line)
        if not match:
            diagnostics.append(Diagnostic("ERROR", "LOC004", "malformed localisation entry", relative, number))
            continue
        key, version, value = match.groups()
        if key in seen:
            diagnostics.append(Diagnostic("WARNING", "LOC005", f"duplicate localisation key {key!r}; first defined on line {seen[key]}", relative, number))
        else:
            seen[key] = number
        invalid_escape = re.search(r"\\(?![\\\"n])", value)
        if invalid_escape:
            diagnostics.append(Diagnostic("WARNING", "LOC006", f"suspicious escape sequence {invalid_escape.group(0)!r}", relative, number))
        entries.append(LocalizationEntry(key, value, language, relative, number, int(version) if version else None))
    return LocalizationResult(tuple(entries), tuple(diagnostics))


def scan_localization(root: Path) -> LocalizationResult:
    entries: list[LocalizationEntry] = []
    diagnostics: list[Diagnostic] = []
    for folder_name in ("localisation", "localization"):
        folder = root / folder_name
        if not folder.exists():
            continue
        if folder_name == "localization":
            diagnostics.append(Diagnostic("ERROR", "LOC007", "EU4 uses the folder name 'localisation', not 'localization'", folder_name, 1))
        for path in sorted(folder.rglob("*.yml")):
            result = parse_localization(path, root=root)
            entries.extend(result.entries)
            diagnostics.extend(result.diagnostics)
    return LocalizationResult(tuple(entries), tuple(diagnostics))
