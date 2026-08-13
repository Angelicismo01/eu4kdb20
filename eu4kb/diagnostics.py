"""Conservative cross-file EU4 diagnostics built on documented KB facts."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .indexer import ProjectIndex, index_project
from .knowledge import KnowledgeBase
from .models import Diagnostic, Entity, SourceRef
from .script import Assignment, Block, Scalar, parse_file, walk

TRIGGER_BLOCKS = {
    "trigger", "potential", "potential_on_load", "allow", "visible", "available",
    "limit", "can_use", "can_select", "can_start", "can_stop", "modifier",
}
EFFECT_BLOCKS = {"effect", "immediate", "hidden_effect", "on_accept", "on_decline", "on_start", "on_end", "option"}


@dataclass(frozen=True)
class DiagnosticReport:
    root: str
    diagnostics: tuple[Diagnostic, ...]
    symbols: int
    files: int

    @property
    def counts(self) -> dict[str, int]:
        values = Counter(item.severity for item in self.diagnostics)
        return {name: values.get(name, 0) for name in ("ERROR", "WARNING", "UNCERTAIN", "INFO")}

    def to_dict(self) -> dict[str, object]:
        return {
            "root": self.root,
            "summary": {"files": self.files, "symbols": self.symbols, **self.counts},
            "diagnostics": [item.to_dict() for item in self.diagnostics],
        }


def _source(entity: Entity) -> SourceRef | None:
    return entity.sources[0] if entity.sources else None


def _compatible(current: str, documented: tuple[str, ...]) -> bool:
    return current == "unknown" or not documented or "any" in documented or current in documented


def _known_maps(kb: KnowledgeBase) -> tuple[dict[str, Entity], dict[str, Entity], dict[str, Entity]]:
    effects = {entity.name.casefold(): entity for entity in kb.entities if entity.kind == "effect"}
    triggers = {entity.name.casefold(): entity for entity in kb.entities if entity.kind == "trigger"}
    scopes = {entity.name.casefold(): entity for entity in kb.entities if entity.kind == "scope"}
    return effects, triggers, scopes


def _scope_diagnostics(
    block: Block,
    *,
    file: str,
    current_scope: str,
    mode: str | None,
    path: tuple[str, ...],
    effects: dict[str, Entity],
    triggers: dict[str, Entity],
    scopes: dict[str, Entity],
) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    for item in block.assignments():
        key = item.key.casefold()
        next_mode = mode
        if key in TRIGGER_BLOCKS:
            next_mode = "trigger"
        elif key in EFFECT_BLOCKS:
            next_mode = "effect"
        entity: Entity | None = None
        if next_mode == "effect":
            entity = effects.get(key)
        elif next_mode == "trigger":
            entity = triggers.get(key)
        if entity and not _compatible(current_scope, entity.valid_scopes):
            diagnostics.append(Diagnostic(
                "ERROR",
                "SCOPE001",
                f"{item.key} is documented for {', '.join(entity.valid_scopes)} scope, but the inferred current scope is {current_scope}",
                file,
                item.line,
                path + (f"{item.key}({current_scope})",),
                _source(entity),
            ))
        next_scope = current_scope
        scope_entity = scopes.get(key) if isinstance(item.value, Block) else None
        next_path = path
        if scope_entity:
            if not _compatible(current_scope, scope_entity.valid_scopes):
                diagnostics.append(Diagnostic(
                    "ERROR",
                    "SCOPE002",
                    f"scope transition {item.key} is documented for {', '.join(scope_entity.valid_scopes)} scope, not {current_scope}",
                    file,
                    item.line,
                    path + (item.key,),
                    _source(scope_entity),
                ))
            target = str(scope_entity.metadata.get("changes_scope_to", "unknown")).casefold()
            next_scope = target if target in {"country", "province", "unit", "tradenode"} else "unknown"
            next_path = path + (f"{item.key}({next_scope})",)
        if isinstance(item.value, Block):
            diagnostics.extend(_scope_diagnostics(
                item.value,
                file=file,
                current_scope=next_scope,
                mode=next_mode,
                path=next_path,
                effects=effects,
                triggers=triggers,
                scopes=scopes,
            ))
    return diagnostics


def _root_scope(relative: str, top: Assignment) -> str:
    lowered = relative.casefold().replace("\\", "/")
    if lowered.startswith("missions/") or "/missions/" in lowered or lowered.startswith("decisions/") or "/decisions/" in lowered or lowered.startswith("common/decisions/"):
        return "country"
    if lowered.startswith("events/"):
        if top.key.casefold() == "province_event":
            return "province"
        if top.key.casefold() == "country_event":
            return "country"
    return "unknown"


def _mode_for_file(relative: str) -> str | None:
    lowered = relative.casefold()
    if lowered.startswith("common/scripted_effects/"):
        return "effect"
    if lowered.startswith("common/scripted_triggers/"):
        return "trigger"
    return None


def _required_missions(block: Block) -> Iterable[tuple[str, int]]:
    for item, _ in walk(block):
        if item.key.casefold() != "required_missions" or not isinstance(item.value, Block):
            continue
        for value in item.value.items:
            if isinstance(value, Scalar):
                yield value.value, value.line


def _missing_localization(index: ProjectIndex) -> list[Diagnostic]:
    keys = set(index.localization_keys)
    diagnostics: list[Diagnostic] = []
    for symbol in index.symbols:
        expected: tuple[str, ...] = ()
        severity = "ERROR"
        if symbol.kind == "mission":
            expected = (f"{symbol.name}_title", f"{symbol.name}_desc")
        elif symbol.kind == "decision":
            expected = (f"{symbol.name}_title", f"{symbol.name}_desc")
        elif symbol.kind == "government_reform":
            expected = (symbol.name, f"{symbol.name}_desc")
            severity = "WARNING"
        elif symbol.kind == "religion_group":
            expected = (symbol.name,)
            severity = "WARNING"
        elif symbol.kind == "religion":
            expected = (symbol.name, f"{symbol.name}_religion_desc")
            severity = "WARNING"
        for key in expected:
            if key not in keys:
                diagnostics.append(Diagnostic(
                    severity, "LOC100", f"localisation key {key!r} for {symbol.kind} {symbol.name!r} is missing from the indexed mod" + ("; it may exist in vanilla or a dependency" if severity == "WARNING" else ""),
                    symbol.file, symbol.line,
                    suggestion=f"Add {key}:0 \"...\" to a UTF-8-BOM file under localisation/.",
                ))
    return diagnostics


def diagnose_mod(root: Path, kb: KnowledgeBase, *, project_index: ProjectIndex | None = None) -> DiagnosticReport:
    root = root.resolve()
    index = project_index or index_project(root, kind="mod")
    diagnostics = list(index.diagnostics)
    effects, triggers, scopes = _known_maps(kb)
    definitions = defaultdict(set)
    for symbol in index.symbols:
        definitions[symbol.kind].add(symbol.name)
    namespaces = definitions["event_namespace"]
    event_ids = definitions["event"]
    missions = definitions["mission"]
    for symbol in (item for item in index.symbols if item.kind == "event" and "." in item.name):
        namespace = symbol.name.split(".", 1)[0]
        if namespace not in namespaces:
            diagnostics.append(Diagnostic("ERROR", "EVT001", f"event {symbol.name!r} uses undeclared namespace {namespace!r}", symbol.file, symbol.line))
    script_paths = [path for path in root.rglob("*.txt") if ".eu4kb" not in path.parts]
    location_keys = set(index.localization_keys)
    # Mission layout checks use explicit positions only; implicit positions are
    # intentionally not guessed because load/override order can affect them.
    occupied: dict[tuple[str, str], object] = {}
    mission_graph: dict[str, list[str]] = {}
    for symbol in (item for item in index.symbols if item.kind == "mission"):
        slot = symbol.metadata.get("slot")
        position = symbol.metadata.get("position")
        if slot is not None and position is not None:
            key = (str(slot), str(position))
            previous = occupied.get(key)
            if previous is not None:
                diagnostics.append(Diagnostic("WARNING", "MIS002", f"mission slot {slot}, position {position} is also occupied by {previous.name!r}", symbol.file, symbol.line))
            else:
                occupied[key] = symbol
        mission_graph[symbol.name] = [str(value) for value in symbol.metadata.get("required_missions", [])]
    visiting: set[str] = set()
    visited: set[str] = set()
    def visit_mission(name: str, chain: tuple[str, ...]) -> None:
        if name in visiting:
            diagnostics.append(Diagnostic("ERROR", "MIS003", f"cyclic mission dependency: {' -> '.join(chain + (name,))}"))
            return
        if name in visited:
            return
        visiting.add(name)
        for dependency in mission_graph.get(name, []):
            if dependency in mission_graph:
                visit_mission(dependency, chain + (name,))
        visiting.remove(name)
        visited.add(name)
    for mission in sorted(mission_graph):
        visit_mission(mission, ())
    for path in sorted(script_paths):
        relative = path.relative_to(root).as_posix()
        parsed = parse_file(path)
        default_mode = _mode_for_file(relative)
        for top in parsed.root.assignments():
            if not isinstance(top.value, Block):
                continue
            root_scope = _root_scope(relative, top)
            diagnostics.extend(_scope_diagnostics(
                top.value,
                file=relative,
                current_scope=root_scope,
                mode=default_mode,
                path=(f"ROOT({root_scope})", top.key),
                effects=effects,
                triggers=triggers,
                scopes=scopes,
            ))
        for item, _ in walk(parsed.root):
            key = item.key
            lowered = key.casefold()
            if lowered.endswith("_effect") and lowered not in effects and key not in definitions["scripted_effect"]:
                diagnostics.append(Diagnostic("UNCERTAIN", "REF100", f"scripted effect {key!r} is not defined in this mod or documented as a built-in effect; it may come from vanilla or a dependency", relative, item.line))
            if lowered.endswith("_trigger") and lowered not in triggers and key not in definitions["scripted_trigger"]:
                diagnostics.append(Diagnostic("UNCERTAIN", "REF101", f"scripted trigger {key!r} is not defined in this mod or documented as a built-in trigger; it may come from vanilla or a dependency", relative, item.line))
            if lowered in {"country_event", "province_event"} and isinstance(item.value, Block):
                event_id = item.value.first_scalar("id")
                if event_id and "." in event_id and event_id.split(".", 1)[0] in namespaces and event_id not in event_ids:
                    diagnostics.append(Diagnostic("ERROR", "REF102", f"event {event_id!r} is referenced but not defined in this mod namespace", relative, item.line))
        if relative.casefold().startswith("events/"):
            for item, ancestors in walk(parsed.root):
                if not isinstance(item.value, Scalar):
                    continue
                ancestor_names = {ancestor.key.casefold() for ancestor in ancestors}
                is_event_text = item.key.casefold() in {"title", "desc"} and bool(ancestor_names & {"country_event", "province_event"})
                is_option_text = item.key.casefold() == "name" and "option" in ancestor_names
                if (is_event_text or is_option_text) and item.value.value not in location_keys:
                    diagnostics.append(Diagnostic("ERROR", "LOC101", f"event localisation key {item.value.value!r} is missing", relative, item.line))
        for required, line in _required_missions(parsed.root):
            if required not in missions:
                diagnostics.append(Diagnostic("WARNING", "MIS001", f"required mission {required!r} is not defined in the indexed mod; it may come from vanilla or a dependency", relative, line))
    diagnostics.extend(_missing_localization(index))
    unique: dict[tuple[object, ...], Diagnostic] = {}
    for item in diagnostics:
        key = (item.severity, item.code, item.file, item.line, item.message)
        unique[key] = item
    ordered = tuple(sorted(unique.values(), key=lambda item: ({"ERROR": 0, "WARNING": 1, "UNCERTAIN": 2, "INFO": 3}[item.severity], item.file or "", item.line or 0, item.code)))
    return DiagnosticReport(root.as_posix(), ordered, len(index.symbols), index.files)


def explain_scope(path: Path, line: int, kb: KnowledgeBase) -> dict[str, object]:
    parsed = parse_file(path)
    _, _, scopes = _known_maps(kb)
    best: tuple[int, tuple[str, ...], str] = (0, ("ROOT(unknown)",), "unknown")

    def visit(block: Block, current: str, stack: tuple[str, ...]) -> None:
        nonlocal best
        for item in block.assignments():
            end = item.value.end_line if isinstance(item.value, Block) and item.value.end_line else item.line
            if not (item.line <= line <= end):
                continue
            next_scope = current
            next_stack = stack
            scope_entity = scopes.get(item.key.casefold())
            if scope_entity and isinstance(item.value, Block):
                target = str(scope_entity.metadata.get("changes_scope_to", "unknown")).casefold()
                next_scope = target if target in {"country", "province", "unit", "tradenode"} else "unknown"
                next_stack = stack + (f"{item.key}({next_scope})",)
            elif isinstance(item.value, Block):
                next_stack = stack + (item.key,)
            if item.line >= best[0]:
                best = (item.line, next_stack, next_scope)
            if isinstance(item.value, Block):
                visit(item.value, next_scope, next_stack)

    relative = path.as_posix()
    for top in parsed.root.assignments():
        if isinstance(top.value, Block):
            scope = _root_scope(relative, top)
            visit(top.value, scope, (f"ROOT({scope})", top.key))
    return {"file": path.as_posix(), "line": line, "inferred_scope": best[2], "scope_path": list(best[1]), "parse_issues": [issue.__dict__ for issue in parsed.issues]}
