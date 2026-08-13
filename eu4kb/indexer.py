"""Local mod/vanilla symbol and example indexing without redistributing game files."""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .localization import scan_localization
from .models import Diagnostic, Symbol
from .script import Assignment, Block, Scalar, decode_script_bytes, parse_file, walk

INDEX_SCHEMA_VERSION = 2
MAX_MOD_OCCURRENCES_PER_TERM = 20
MAX_VANILLA_OCCURRENCES_PER_TERM = 5
INDEX_ROOTS = {"common", "events", "missions", "decisions", "interface", "gfx", "localisation", "map", "history"}

DEFINITION_PATHS: tuple[tuple[str, str], ...] = (
    ("common/scripted_effects", "scripted_effect"),
    ("common/scripted_triggers", "scripted_trigger"),
    ("common/scripted_modifiers", "scripted_modifier"),
    ("common/event_modifiers", "modifier"),
    ("common/government_reforms", "government_reform"),
    ("common/governments", "government"),
    ("common/religions", "religion_group"),
    ("common/buildings", "building"),
    ("common/great_projects", "great_project"),
    ("common/institutions", "institution"),
    ("common/ages", "age"),
    ("common/subject_types", "subject_type"),
    ("common/ideas", "idea_group"),
    ("common/policies", "policy"),
    ("common/estates", "estate"),
    ("common/disasters", "disaster"),
    ("common/on_actions", "on_action"),
    ("common/script_values", "script_value"),
)


@dataclass(frozen=True)
class Occurrence:
    term: str
    file: str
    line: int
    context: str
    snippet: str

    def to_dict(self) -> dict[str, object]:
        return {"term": self.term, "file": self.file, "line": self.line, "context": self.context, "snippet": self.snippet}


@dataclass(frozen=True)
class ProjectIndex:
    kind: str
    source_root: str
    source_fingerprint: str
    symbols: tuple[Symbol, ...]
    occurrences: tuple[Occurrence, ...]
    localization_keys: tuple[str, ...]
    diagnostics: tuple[Diagnostic, ...]
    files: int
    metadata: dict[str, object]

    def to_dict(self) -> dict[str, object]:
        result = {
            "schema_version": INDEX_SCHEMA_VERSION,
            "kind": self.kind,
            "source_root": self.source_root,
            "source_fingerprint": self.source_fingerprint,
            "files": self.files,
            "metadata": self.metadata,
            "symbols": [symbol.to_dict() for symbol in self.symbols],
            "occurrences": [item.to_dict() for item in self.occurrences],
            "localization_keys": list(self.localization_keys),
            "diagnostics": [item.to_dict() for item in self.diagnostics],
        }
        mission_symbols = tuple(symbol for symbol in self.symbols if symbol.kind == "mission")
        if mission_symbols:
            from .missions import analyze_mission_topology

            result["mission_topology"] = analyze_mission_topology(mission_symbols, source=self.source_root, review_disconnected=False).to_dict()
        return result


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _symbol(name: str, kind: str, path: Path, root: Path, assignment: Assignment, parent: str | None = None, metadata: dict[str, object] | None = None) -> Symbol:
    end_line = assignment.value.end_line if isinstance(assignment.value, Block) else assignment.line
    return Symbol(name, kind, _relative(path, root), assignment.line, end_line, parent, metadata or {})


def _definition_kind(relative: str) -> str | None:
    normalized = relative.casefold()
    for prefix, kind in DEFINITION_PATHS:
        if normalized.startswith(prefix + "/"):
            return kind
    return None


def _extract_standard(root_block: Block, kind: str, path: Path, root: Path) -> list[Symbol]:
    ignored = {"namespace", "replace_path"}
    output: list[Symbol] = []
    for item in root_block.assignments():
        if not isinstance(item.value, Block) or item.key.casefold() in ignored:
            continue
        metadata = {key: value for key in ("icon", "legacy_equivalent", "religion", "government") if (value := item.value.first_scalar(key)) is not None}
        output.append(_symbol(item.key, kind, path, root, item, metadata=metadata))
    return output


def _extract_religions(root_block: Block, path: Path, root: Path) -> list[Symbol]:
    symbols: list[Symbol] = []
    for group in root_block.assignments():
        if not isinstance(group.value, Block):
            continue
        symbols.append(_symbol(group.key, "religion_group", path, root, group))
        for candidate in group.value.assignments():
            if not isinstance(candidate.value, Block):
                continue
            child_keys = {item.key.casefold() for item in candidate.value.assignments()}
            if child_keys & {"icon", "color", "country", "province", "heretic", "allowed_conversion", "on_convert"}:
                metadata = {key: value for key in ("icon",) if (value := candidate.value.first_scalar(key)) is not None}
                symbols.append(_symbol(candidate.key, "religion", path, root, candidate, group.key, metadata))
    return symbols


def _extract_events(root_block: Block, path: Path, root: Path) -> list[Symbol]:
    symbols: list[Symbol] = []
    namespace = root_block.first_scalar("namespace")
    if namespace:
        first = next(root_block.assignments("namespace"))
        symbols.append(_symbol(namespace, "event_namespace", path, root, first))
    for event in root_block.assignments():
        if event.key.casefold() not in {"country_event", "province_event"} or not isinstance(event.value, Block):
            continue
        event_id = event.value.first_scalar("id")
        if event_id:
            symbols.append(_symbol(event_id, "event", path, root, event, namespace))
    return symbols


MISSION_SERIES_FIELDS = {"slot", "generic", "ai", "has_country_shield", "potential", "potential_on_load"}
MISSION_FIELDS = {"icon", "position", "completed_by", "required_missions", "provinces_to_highlight", "trigger", "effect", "ai_weight"}


def _script_shape(value: Scalar | Block) -> str:
    if isinstance(value, Scalar):
        return f"scalar:{value.value}"
    parts: list[str] = []
    for item in value.items:
        if isinstance(item, Scalar):
            parts.append(f"value:{item.value}")
        elif isinstance(item, Assignment):
            parts.append(f"{item.key.casefold()}{item.operator}{_script_shape(item.value)}")
        else:
            # The tolerant parser retains an anonymous nested block after an
            # unexpected opening brace so indexing can continue.
            parts.append(_script_shape(item))
    return "{" + ";".join(parts) + "}"


def _block_signature(block: Block, key: str) -> str | None:
    assignment = next(block.assignments(key), None)
    if not assignment or not isinstance(assignment.value, Block):
        return None
    return hashlib.sha256(_script_shape(assignment.value).encode("utf-8")).hexdigest()


def _extract_missions(root_block: Block, path: Path, root: Path) -> list[Symbol]:
    symbols: list[Symbol] = []
    for series in root_block.assignments():
        if not isinstance(series.value, Block):
            continue
        slot = series.value.first_scalar("slot")
        series_metadata = {
            key: value
            for key in ("slot", "generic", "ai", "has_country_shield")
            if (value := series.value.first_scalar(key)) is not None
        }
        series_metadata["has_potential"] = next(series.value.assignments("potential"), None) is not None
        series_metadata["has_potential_on_load"] = next(series.value.assignments("potential_on_load"), None) is not None
        symbols.append(_symbol(series.key, "mission_series", path, root, series, metadata=series_metadata))
        mission_order = 0
        for item in series.value.assignments():
            if isinstance(item.value, Block) and item.key.casefold() not in MISSION_SERIES_FIELDS:
                mission_order += 1
                metadata: dict[str, object] = {
                    "series": series.key,
                    "series_order": mission_order,
                    "has_trigger": next(item.value.assignments("trigger"), None) is not None,
                    "has_effect": next(item.value.assignments("effect"), None) is not None,
                }
                if slot is not None:
                    metadata["slot"] = slot
                for field in ("position", "icon", "completed_by"):
                    value = item.value.first_scalar(field)
                    if value is not None:
                        metadata[field] = value
                required = next(item.value.assignments("required_missions"), None)
                if required and isinstance(required.value, Block):
                    metadata["required_missions"] = [value.value for value in required.value.items if isinstance(value, Scalar)]
                for field in ("trigger", "effect"):
                    signature = _block_signature(item.value, field)
                    if signature:
                        metadata[f"{field}_signature"] = signature
                symbols.append(_symbol(item.key, "mission", path, root, item, series.key, metadata))
    return symbols


def _extract_decisions(root_block: Block, path: Path, root: Path) -> list[Symbol]:
    symbols: list[Symbol] = []
    for wrapper in root_block.assignments("country_decisions"):
        if isinstance(wrapper.value, Block):
            symbols.extend(_symbol(item.key, "decision", path, root, item) for item in wrapper.value.assignments() if isinstance(item.value, Block))
    return symbols


def _extract_sprite_symbols(root_block: Block, path: Path, root: Path) -> list[Symbol]:
    symbols: list[Symbol] = []
    for item, ancestors in walk(root_block):
        if item.key.casefold() in {"spritetype", "cornerspritetype", "progressbartype"} and isinstance(item.value, Block):
            name = item.value.first_scalar("name")
            if name:
                symbols.append(_symbol(name, "sprite", path, root, item, ancestors[-1].key if ancestors else None))
    return symbols


def _extract_occurrences(path: Path, root: Path, block: Block) -> list[Occurrence]:
    relative = _relative(path, root)
    lines = decode_script_bytes(path.read_bytes()).splitlines()
    output: list[Occurrence] = []
    for assignment, ancestors in walk(block):
        start = max(0, assignment.line - 2)
        end = min(len(lines), assignment.line + 2)
        snippet = "\n".join(f"{number + 1}: {lines[number]}" for number in range(start, end))[:800]
        output.append(Occurrence(assignment.key, relative, assignment.line, " > ".join(item.key for item in ancestors[-4:]), snippet))
        if isinstance(assignment.value, Scalar) and assignment.key.casefold() in {"id", "name", "icon", "religion", "required_missions"}:
            output.append(Occurrence(assignment.value.value, relative, assignment.line, assignment.key, snippet))
    return output


def _fingerprint(root: Path, paths: Iterable[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(_relative(path, root).encode("utf-8"))
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _source_metadata(root: Path, kind: str) -> dict[str, object]:
    if kind == "vanilla":
        settings = root / "launcher-settings.json"
        if settings.exists():
            try:
                payload = json.loads(settings.read_text(encoding="utf-8-sig"))
                return {key: payload[key] for key in ("gameId", "displayName", "version", "rawVersion", "distPlatform") if key in payload}
            except (OSError, json.JSONDecodeError):
                return {}
        return {}
    descriptor = root / "descriptor.mod"
    if not descriptor.exists():
        return {}
    parsed = parse_file(descriptor)
    metadata: dict[str, object] = {}
    for key in ("name", "version", "supported_version", "remote_file_id"):
        value = parsed.root.first_scalar(key)
        if value is not None:
            metadata[key] = value
    dependencies = next(parsed.root.assignments("dependencies"), None)
    if dependencies and isinstance(dependencies.value, Block):
        metadata["dependencies"] = [value.value for value in dependencies.value.items if isinstance(value, Scalar)]
    return metadata


def index_project(root: Path, *, kind: str = "mod", include_occurrences: bool = True, diagnostics_enabled: bool | None = None) -> ProjectIndex:
    root = root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"EU4 {kind} directory does not exist: {root}")
    if diagnostics_enabled is None:
        diagnostics_enabled = kind == "mod"
    reference_mode = kind == "vanilla" or not diagnostics_enabled
    extensions = {".txt", ".gui", ".gfx"}
    paths = [
        path for path in root.rglob("*")
        if path.is_file()
        and path.suffix.casefold() in extensions
        and ".eu4kb" not in path.parts
        and path.relative_to(root).parts[0].casefold() in INDEX_ROOTS
    ]
    symbols: list[Symbol] = []
    occurrences: list[Occurrence] = []
    occurrence_counts: Counter[str] = Counter()
    first_vanilla_occurrence: dict[str, Occurrence] = {}
    diagnostics: list[Diagnostic] = []
    for path in sorted(paths):
        relative = _relative(path, root)
        result = parse_file(path)
        if diagnostics_enabled:
            diagnostics.extend(Diagnostic("ERROR", "SYN001", issue.message, relative, issue.line) for issue in result.issues)
        lowered = relative.casefold()
        if lowered.startswith("events/"):
            symbols.extend(_extract_events(result.root, path, root))
        elif lowered.startswith("missions/"):
            symbols.extend(_extract_missions(result.root, path, root))
        elif lowered.startswith("decisions/") or lowered.startswith("common/decisions/"):
            symbols.extend(_extract_decisions(result.root, path, root))
        else:
            definition_kind = _definition_kind(relative)
            if lowered.startswith("common/religions/"):
                symbols.extend(_extract_religions(result.root, path, root))
            elif definition_kind:
                symbols.extend(_extract_standard(result.root, definition_kind, path, root))
        if path.suffix.casefold() in {".gfx", ".gui"}:
            symbols.extend(_extract_sprite_symbols(result.root, path, root))
        if include_occurrences:
            for occurrence in _extract_occurrences(path, root, result.root):
                key = occurrence.term.casefold()
                seen = occurrence_counts[key]
                occurrence_counts[key] += 1
                maximum = MAX_VANILLA_OCCURRENCES_PER_TERM if reference_mode else MAX_MOD_OCCURRENCES_PER_TERM
                if reference_mode and seen == 0:
                    first_vanilla_occurrence[key] = occurrence
                elif reference_mode and seen == 1:
                    occurrences.extend((first_vanilla_occurrence.pop(key), occurrence))
                elif seen < maximum:
                    occurrences.append(occurrence)
    localization = scan_localization(root)
    if diagnostics_enabled:
        diagnostics.extend(localization.diagnostics)
    duplicates: dict[tuple[str, str], list[Symbol]] = {}
    for symbol in symbols:
        duplicates.setdefault((symbol.kind, symbol.name), []).append(symbol)
    for (symbol_kind, name), values in duplicates.items():
        if diagnostics_enabled and len(values) > 1 and symbol_kind not in {"event_namespace"}:
            for symbol in values[1:]:
                diagnostics.append(Diagnostic("ERROR", "REF001", f"duplicate {symbol_kind} identifier {name!r}; first defined at {values[0].file}:{values[0].line}", symbol.file, symbol.line))
    return ProjectIndex(
        kind=kind,
        source_root=root.as_posix(),
        source_fingerprint=_fingerprint(root, paths),
        symbols=tuple(sorted(symbols, key=lambda item: (item.kind, item.name, item.file, item.line))),
        occurrences=tuple(sorted(occurrences, key=lambda item: (item.term.casefold(), item.file, item.line))),
        localization_keys=tuple(sorted({entry.key for entry in localization.entries})),
        diagnostics=tuple(diagnostics),
        files=len(paths),
        metadata=_source_metadata(root, kind),
    )


def write_project_index(index: ProjectIndex, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(index.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def default_index_path(source: Path, kind: str) -> Path:
    if kind == "mod":
        return source.resolve() / ".eu4kb" / "index.json"
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache")) / "eu4kb" / "indexes"
    digest = hashlib.sha256(source.resolve().as_posix().encode("utf-8")).hexdigest()[:12]
    return base / f"vanilla-{digest}.json"


def reference_registry_path() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache")) / "eu4kb" / "references.json"


def load_reference_registry() -> dict[str, dict[str, object]]:
    path = reference_registry_path()
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return dict(payload.get("references", {}))


def register_reference(name: str, index_path: Path, *, description: str = "", tags: Iterable[str] = ()) -> Path:
    path = reference_registry_path()
    references = load_reference_registry()
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    references[name] = {
        "index": index_path.resolve().as_posix(),
        "kind": payload.get("kind"),
        "source_root": payload.get("source_root"),
        "source_fingerprint": payload.get("source_fingerprint"),
        "metadata": payload.get("metadata", {}),
        "description": description,
        "tags": sorted(set(tags)),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema_version": 1, "references": dict(sorted(references.items()))}, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return path


def resolve_reference(name: str) -> Path:
    references = load_reference_registry()
    if name not in references:
        raise KeyError(f"unknown local reference {name!r}")
    path = Path(str(references[name]["index"]))
    if not path.exists():
        raise FileNotFoundError(f"index for local reference {name!r} does not exist: {path}")
    return path
