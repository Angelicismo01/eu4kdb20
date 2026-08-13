"""Command-line interface optimized for humans and coding agents."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable

from .builder import build as build_indexes
from .builder import verify as verify_indexes
from .external import external_coverage, load_source_registry, source_by_id, source_diff, wiki_delta, write_cwtools_snapshot
from .diagnostics import DiagnosticReport, diagnose_mod, explain_scope
from .indexer import (
    default_index_path,
    index_project,
    load_reference_registry,
    reference_registry_path,
    register_reference,
    resolve_reference,
    write_project_index,
)
from .knowledge import KnowledgeBase
from .localization import scan_localization
from .models import Diagnostic, Entity, SearchResult
from .missions import analyze_mission_topology, select_connected_missions
from .script import parse_file


def _project_root(value: str | None) -> Path:
    return Path(value).resolve() if value else Path(__file__).resolve().parents[1]


def _json(value: object, *, compact: bool = False) -> str:
    return json.dumps(value, ensure_ascii=False, indent=None if compact else 2, sort_keys=True)


def _entity_context(entity: Entity, context: str) -> dict[str, object]:
    value = entity.to_dict()
    if context == "short":
        return {key: value[key] for key in ("id", "name", "kind", "description", "valid_scopes", "sources") if key in value}
    if context == "normal":
        value.pop("metadata", None)
    return value


def _print_entity(entity: Entity, *, context: str = "normal") -> None:
    print(f"{entity.kind}: {entity.name}")
    if entity.description:
        print(entity.description)
    if entity.valid_scopes:
        print(f"Valid scopes: {', '.join(entity.valid_scopes)}")
    if entity.parameters and context != "short":
        print(f"Parameters: {entity.parameters}")
    if entity.examples and context != "short":
        print("Examples:")
        for example in entity.examples[:5]:
            print(f"  {example}")
    if entity.introduced_version:
        print(f"Version added: {entity.introduced_version}")
    if entity.sources:
        print("Sources:")
        for source in entity.sources[:5]:
            location = f"{source.path}:{source.line}" if source.line else source.path
            heading = f" — {source.heading}" if source.heading else ""
            print(f"  {source.title}{heading} ({location})")


def _print_results(results: Iterable[SearchResult], context: str = "short") -> None:
    for result in results:
        print(f"{result.entity.kind:<10} {result.entity.name}  [{result.score:.2f}]")
        if context != "short" and result.entity.description:
            print(f"  {result.entity.description}")


def _report_markdown(report: DiagnosticReport) -> str:
    counts = report.counts
    lines = ["# EU4 mod diagnostic report", "", f"Root: `{report.root}`", "", "## Summary", "", f"- Files: {report.files}", f"- Symbols: {report.symbols}"]
    lines.extend(f"- {key}: {value}" for key, value in counts.items())
    lines.extend(["", "## Findings", ""])
    if not report.diagnostics:
        lines.append("No findings.")
    for item in report.diagnostics:
        location = f" `{item.file}:{item.line}`" if item.file and item.line else ""
        lines.append(f"- **{item.severity} {item.code}**{location}: {item.message}")
        if item.scope_path:
            lines.append(f"  - Scope path: `{' → '.join(item.scope_path)}`")
        if item.suggestion:
            lines.append(f"  - Suggested fix: {item.suggestion}")
    return "\n".join(lines) + "\n"


def _load_index(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _infer_project_root(path: Path) -> Path | None:
    """Infer the mod/game root from a standard EU4 content directory."""
    resolved = path.resolve()
    content_folders = {"common", "events", "missions", "decisions", "interface", "gfx", "localisation", "history", "map"}
    for parent in resolved.parents:
        try:
            first = resolved.relative_to(parent).parts[0].casefold()
        except (ValueError, IndexError):
            continue
        if first in content_folders:
            return parent
    return None


def _filter_severity(diagnostics: Iterable[Diagnostic], minimum: str | None) -> list[Diagnostic]:
    if not minimum:
        return list(diagnostics)
    rank = {"info": 0, "uncertain": 1, "warning": 2, "error": 3}
    threshold = rank[minimum.casefold()]
    return [item for item in diagnostics if rank[item.severity.casefold()] >= threshold]


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="eu4kb", description="Offline EU4 knowledge, indexing, and diagnostics")
    parser.add_argument("--root", help="EU4-KB project root (defaults to the installed checkout)")
    parser.add_argument("--eu4-version", help="Target version filter; unknown version facts remain visible")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="build deterministic structured catalogs and indexes from kb/")
    build.add_argument("--json", action="store_true")
    verify = sub.add_parser("verify", help="verify generated catalogs and indexes are current")
    verify.add_argument("--json", action="store_true")

    search = sub.add_parser("search", help="field-weighted offline search")
    search.add_argument("query")
    search.add_argument("--kind")
    search.add_argument("--max-results", type=int, default=10)
    search.add_argument("--max-chars", type=int, default=12000)
    search.add_argument("--context", choices=("short", "normal", "full"), default="short")
    search.add_argument("--json", action="store_true")

    get = sub.add_parser("get", help="retrieve an exact structured entity")
    get.add_argument("kind")
    get.add_argument("name", nargs="?", help="entity name; omit to resolve a unique name across kinds")
    get.add_argument("--context", choices=("short", "normal", "full"), default="normal")
    get.add_argument("--json", action="store_true")

    scope = sub.add_parser("scope", help="retrieve effect, trigger, or scope facts")
    scope.add_argument("name")
    scope.add_argument("--json", action="store_true")

    related = sub.add_parser("related", help="find related documented entities")
    related.add_argument("name")
    related.add_argument("--max-results", type=int, default=10)
    related.add_argument("--json", action="store_true")

    for name, kind in (("index-mod", "mod"), ("index-vanilla", "vanilla")):
        command = sub.add_parser(name, help=f"create a local {kind} symbol/example index")
        command.add_argument("path", type=Path)
        command.add_argument("--output", type=Path)
        command.add_argument("--no-occurrences", action="store_true")
        command.add_argument("--no-diagnostics", action="store_true", help="skip parser/reference diagnostics for reference-only indexes")
        command.add_argument("--json", action="store_true")
        command.add_argument("--register", help="register the completed index under this local reference name")
        command.add_argument("--description", default="")
        command.add_argument("--tag", action="append", default=[])

    find_symbol = sub.add_parser("find-symbol", help="find symbols in a saved mod/vanilla index")
    find_symbol.add_argument("query")
    find_group = find_symbol.add_mutually_exclusive_group(required=True)
    find_group.add_argument("--index", type=Path)
    find_group.add_argument("--reference")
    find_symbol.add_argument("--json", action="store_true")

    examples = sub.add_parser("examples", help="find local vanilla/mod usage snippets")
    examples.add_argument("query")
    example_group = examples.add_mutually_exclusive_group(required=True)
    example_group.add_argument("--index", type=Path)
    example_group.add_argument("--reference")
    examples.add_argument("--max-results", type=int, default=10)
    examples.add_argument("--json", action="store_true")

    validate = sub.add_parser("validate", help="validate one EU4 script file or a mod directory")
    validate.add_argument("path", type=Path)
    validate.add_argument("--json", action="store_true")
    validate.add_argument("--severity", choices=("info", "uncertain", "warning", "error"))

    diagnose = sub.add_parser("diagnose-mod", help="cross-file EU4 mod diagnostics")
    diagnose.add_argument("path", type=Path)
    diagnose.add_argument("--json", action="store_true")
    diagnose.add_argument("--markdown", action="store_true")
    diagnose.add_argument("--compact", action="store_true")
    diagnose.add_argument("--severity", choices=("info", "uncertain", "warning", "error"))

    mission_analysis = sub.add_parser("analyze-missions", help="build and evaluate mission-tree graph topology and visual layout")
    mission_analysis.add_argument("path", type=Path, help="EU4 mod directory or one missions/*.txt file")
    mission_analysis.add_argument("--mission", help="analyze the connected tree containing this mission")
    mission_analysis.add_argument("--series", help="analyze components connected to this mission series")
    mission_analysis.add_argument("--max-width", type=int, default=5)
    mission_analysis.add_argument("--max-height", type=int, default=25)
    mission_analysis.add_argument("--max-gap", type=int, default=4)
    mission_analysis.add_argument("--severity", choices=("info", "uncertain", "warning", "error"))
    mission_analysis.add_argument("--json", action="store_true")

    loc = sub.add_parser("localization-check", aliases=["localisation-check"], help="validate EU4 localisation files")
    loc.add_argument("path", type=Path)
    loc.add_argument("--json", action="store_true")

    explain = sub.add_parser("explain-scope", help="explain inferred scope at file:line")
    explain.add_argument("location")
    explain.add_argument("--json", action="store_true")

    stats = sub.add_parser("stats", help="show structured knowledge counts")
    stats.add_argument("--json", action="store_true")
    coverage = sub.add_parser("coverage", help="show evidence-based coverage metrics")
    coverage.add_argument("--json", action="store_true")
    references = sub.add_parser("references", help="list registered local vanilla/mod reference indexes")
    references.add_argument("--json", action="store_true")
    sources = sub.add_parser("sources", help="list pinned external evidence sources")
    sources.add_argument("--json", action="store_true")
    source_info = sub.add_parser("source-info", help="show provenance, revision, authority, and license for a source")
    source_info.add_argument("source_id")
    source_info.add_argument("--json", action="store_true")
    source_changes = sub.add_parser("source-diff", help="compare pinned source revisions with optional local research clones")
    source_changes.add_argument("--cache-root", type=Path)
    source_changes.add_argument("--json", action="store_true")
    wiki_changes = sub.add_parser("wiki-diff", help="compare the pinned current wiki inventory with the local article corpus")
    wiki_changes.add_argument("--json", action="store_true")
    ext_coverage = sub.add_parser("external-coverage", help="report normalized and missing external schema coverage")
    ext_coverage.add_argument("--json", action="store_true")
    update_external = sub.add_parser("update-external", help="normalize a reviewed local CWTools EU4 config checkout")
    update_external.add_argument("--cwtools-root", required=True, type=Path)
    update_external.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    # EU4 mods routinely contain non-CP1252 names/localisation. Windows
    # consoles may otherwise crash while emitting valid JSON or metadata.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")
    args = create_parser().parse_args(argv)
    root = _project_root(args.root)
    if args.command == "build":
        result = build_indexes(root)
        print(_json(result) if args.json else f"generated {result['generated']} files; changed {len(result['changed'])}; digest {result['digest']}")
        return 0
    if args.command == "verify":
        result = verify_indexes(root)
        print(_json(result) if args.json else (f"OK: {result['checked']} generated files are current" if result["ok"] else f"FAILED: missing={result['missing']} stale={result['stale']} extra={result['extra']}"))
        return 0 if result["ok"] else 1
    if args.command == "update-external":
        result = write_cwtools_snapshot(args.cwtools_root, root / "external" / "cwtools-eu4-config.json")
        summary = {key: len(result.get(key, [])) for key in ("files", "content_roots", "content_types", "scopes", "enums", "entity_schemas", "localisation_commands", "modifiers")} | {"revision": result["revision"], "output": (root / "external" / "cwtools-eu4-config.json").as_posix()}
        print(_json(summary) if args.json else f"normalized CWTools {summary['revision']}: {summary['entity_schemas']} schemas, {summary['enums']} enums")
        return 0
    if args.command == "sources":
        result = load_source_registry(root)
        print(_json(result) if args.json else "\n".join(f"{item['id']}: {item['source_class']} {item['revision']} ({item['license']})" for item in result))
        return 0
    if args.command == "source-info":
        result = source_by_id(root, args.source_id)
        if not result:
            print(f"unknown source: {args.source_id}", file=sys.stderr)
            return 1
        print(_json(result) if args.json else "\n".join(f"{key}: {value}" for key, value in result.items()))
        return 0
    if args.command == "source-diff":
        result = source_diff(root, args.cache_root.resolve() if args.cache_root else None)
        print(_json(result) if args.json else "\n".join(f"{item['id']}: {item['status']}" for item in result['sources']))
        return 0
    if args.command == "wiki-diff":
        result = wiki_delta(root)
        print(_json(result) if args.json else "\n".join(f"{key}: {len(value)}" for key, value in result.items() if isinstance(value, list)))
        return 0
    if args.command == "external-coverage":
        result = external_coverage(root)
        if args.json:
            print(_json(result))
        else:
            lines = [f"{key}: {value}" for key, value in result.items() if not isinstance(value, (list, dict))]
            lines.extend(f"{key}: {len(value) if isinstance(value, list) else value}" for key, value in result.get("knowledge_gaps", {}).items())
            print("\n".join(lines))
        return 0
    kb = KnowledgeBase.open(root)
    if args.eu4_version:
        try:
            kb = kb.for_version(args.eu4_version)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    if args.command == "search":
        results = kb.search(args.query, kind=args.kind, limit=args.max_results)
        if args.json:
            output = _json({"query": args.query, "answer_context": [_entity_context(item.entity, args.context) | {"score": round(item.score, 6)} for item in results], "citations": [source.to_dict() for item in results for source in item.entity.sources], "related": []})
            print(output[: args.max_chars])
        else:
            _print_results(results, args.context)
        return 0 if results else 1
    if args.command == "get":
        if args.name:
            entity = kb.get(args.kind, args.name)
            label = f"{args.kind} {args.name}"
        else:
            entity = kb.get_any(args.kind)
            label = args.kind
        if not entity:
            print(f"not found or ambiguous: {label}", file=sys.stderr)
            return 1
        print(_json(_entity_context(entity, args.context)) if args.json else "", end="" if args.json else "")
        if args.json:
            print()
        else:
            _print_entity(entity, context=args.context)
        return 0
    if args.command == "scope":
        entities = [kb.get(kind, args.name) for kind in ("scope", "effect", "trigger")]
        entities = [item for item in entities if item]
        if args.json:
            print(_json({"query": args.name, "entities": [item.to_dict() for item in entities]}))
        else:
            for index, entity in enumerate(entities):
                if index:
                    print()
                _print_entity(entity)
        return 0 if entities else 1
    if args.command == "related":
        results = kb.related(args.name, limit=args.max_results)
        print(_json([item.to_dict() for item in results]) if args.json else "", end="" if args.json else "")
        if args.json:
            print()
        else:
            _print_results(results)
        return 0 if results else 1
    if args.command in {"index-mod", "index-vanilla"}:
        kind = "mod" if args.command == "index-mod" else "vanilla"
        project_index = index_project(args.path, kind=kind, include_occurrences=not args.no_occurrences, diagnostics_enabled=False if args.no_diagnostics else None)
        output = args.output or default_index_path(args.path, kind)
        write_project_index(project_index, output)
        registry = None
        if args.register:
            registry = register_reference(args.register, output, description=args.description, tags=args.tag).as_posix()
        summary = {"index": output.resolve().as_posix(), "files": project_index.files, "symbols": len(project_index.symbols), "occurrences": len(project_index.occurrences), "diagnostics": len(project_index.diagnostics), "registered_as": args.register, "registry": registry}
        print(_json(summary) if args.json else f"indexed {summary['files']} files, {summary['symbols']} symbols -> {summary['index']}")
        return 0
    if args.command == "find-symbol":
        try:
            index_path = resolve_reference(args.reference) if args.reference else args.index
        except (KeyError, FileNotFoundError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        payload = _load_index(index_path)
        query = args.query.casefold()
        values = [item for item in payload.get("symbols", []) if query in item["name"].casefold()]
        print(_json(values) if args.json else "\n".join(f"{item['kind']} {item['name']} {item['file']}:{item['line']}" for item in values))
        return 0 if values else 1
    if args.command == "examples":
        try:
            index_path = resolve_reference(args.reference) if args.reference else args.index
        except (KeyError, FileNotFoundError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        payload = _load_index(index_path)
        terms = [term for term in re.split(r"[\s_-]+", args.query.casefold()) if term]
        ranked = []
        for item in payload.get("occurrences", []):
            term_text = item["term"].casefold().replace("_", " ")
            context_text = item.get("context", "").casefold().replace("_", " ")
            snippet_text = item.get("snippet", "").casefold().replace("_", " ")
            if not all(term in f"{term_text} {context_text} {snippet_text}" for term in terms):
                continue
            score = 100 if all(term in term_text for term in terms) else 20 if all(term in context_text for term in terms) else 1
            ranked.append((score, item))
        values = [item for _, item in sorted(ranked, key=lambda value: (-value[0], value[1]["file"], value[1]["line"]))[: args.max_results]]
        print(_json(values) if args.json else "\n\n".join(f"{item['file']}:{item['line']} ({item['context']})\n{item['snippet']}" for item in values))
        return 0 if values else 1
    if args.command == "validate":
        if args.path.is_dir():
            report = diagnose_mod(args.path, kb)
            diagnostics = _filter_severity(report.diagnostics, args.severity)
        else:
            result = parse_file(args.path)
            diagnostics = [Diagnostic("ERROR", "SYN001", item.message, args.path.as_posix(), item.line) for item in result.issues]
            project_root = _infer_project_root(args.path)
            if project_root:
                relative = args.path.resolve().relative_to(project_root).as_posix()
                report = diagnose_mod(project_root, kb)
                diagnostics.extend(item for item in report.diagnostics if item.file == relative and item.code != "SYN001")
            diagnostics = _filter_severity(diagnostics, args.severity)
        print(_json([item.to_dict() for item in diagnostics]) if args.json else "\n".join(f"{item.severity} {item.code} {item.file}:{item.line} {item.message}" for item in diagnostics))
        return 1 if any(item.severity == "ERROR" for item in diagnostics) else 0
    if args.command == "diagnose-mod":
        report = diagnose_mod(args.path, kb)
        diagnostics = tuple(_filter_severity(report.diagnostics, args.severity))
        report = DiagnosticReport(report.root, diagnostics, report.symbols, report.files)
        if args.json:
            print(_json(report.to_dict(), compact=args.compact))
        else:
            print(_report_markdown(report) if args.markdown else _report_markdown(report))
        return 1 if report.counts["ERROR"] else 0
    if args.command == "analyze-missions":
        target = args.path.resolve()
        if target.is_dir():
            project_root = target
            target_file = None
        elif target.is_file():
            project_root = _infer_project_root(target)
            if project_root is None:
                print("mission file must be under a standard EU4 missions/ directory", file=sys.stderr)
                return 2
            target_file = target.relative_to(project_root).as_posix()
        else:
            print(f"path does not exist: {target}", file=sys.stderr)
            return 2
        project_index = index_project(project_root, kind="mod", include_occurrences=False, diagnostics_enabled=False)
        mission_symbols = [item for item in project_index.symbols if item.kind == "mission"]
        seeds: set[str] = set()
        if target_file:
            seeds.update(item.name for item in mission_symbols if item.file == target_file)
        if args.mission:
            if args.mission not in {item.name for item in mission_symbols}:
                print(f"mission not found: {args.mission}", file=sys.stderr)
                return 2
            seeds.add(args.mission)
        if args.series:
            series_seeds = {item.name for item in mission_symbols if item.parent == args.series or item.metadata.get("series") == args.series}
            if not series_seeds:
                print(f"mission series not found: {args.series}", file=sys.stderr)
                return 2
            seeds.update(series_seeds)
        if seeds:
            mission_symbols = list(select_connected_missions(mission_symbols, seeds))
        topology = analyze_mission_topology(
            mission_symbols,
            source=target.as_posix(),
            max_width=args.max_width,
            max_height=args.max_height,
            max_gap=args.max_gap,
            review_disconnected=bool(target_file or args.mission or args.series),
        )
        diagnostics = tuple(_filter_severity(topology.diagnostics, args.severity))
        if diagnostics != topology.diagnostics:
            topology = type(topology)(topology.source, topology.missions, topology.edges, topology.components, topology.metrics, diagnostics)
        if args.json:
            print(_json(topology.to_dict()))
        else:
            print(f"Missions: {topology.metrics['mission_count']} | Edges: {topology.metrics['edge_count']} | Components: {topology.metrics['component_count']}")
            for item in topology.diagnostics:
                location = f" {item.file}:{item.line}" if item.file and item.line else ""
                print(f"{item.severity} {item.code}{location} {item.message}")
        return 1 if any(item.severity == "ERROR" for item in topology.diagnostics) else 0
    if args.command in {"localization-check", "localisation-check"}:
        result = scan_localization(args.path.resolve())
        payload = {"entries": len(result.entries), "diagnostics": [item.to_dict() for item in result.diagnostics]}
        print(_json(payload) if args.json else "\n".join(f"{item.severity} {item.code} {item.file}:{item.line} {item.message}" for item in result.diagnostics))
        return 1 if any(item.severity == "ERROR" for item in result.diagnostics) else 0
    if args.command == "explain-scope":
        match = re.fullmatch(r"(.+):(\d+)", args.location)
        if not match:
            print("location must be path:line", file=sys.stderr)
            return 2
        result = explain_scope(Path(match.group(1)).resolve(), int(match.group(2)), kb)
        print(_json(result) if args.json else f"Scope: {result['inferred_scope']}\nPath: {' → '.join(result['scope_path'])}")
        return 0
    if args.command == "stats":
        result = kb.stats()
        print(_json(result) if args.json else f"Entities: {result['entities']}\n" + "\n".join(f"{key}: {value}" for key, value in result["by_kind"].items()))
        return 0
    if args.command == "coverage":
        stats = kb.stats()
        required = ("effect", "trigger", "scope", "modifier", "article")
        metrics = {kind: {"structured_records": stats["by_kind"].get(kind, 0), "metric": "documented records extracted; not a completeness percentage"} for kind in required}
        result = {"coverage": metrics, "limitations": ["No percentage is claimed without an authoritative engine symbol inventory.", "Vanilla example coverage is local-install dependent."]}
        print(_json(result) if args.json else "\n".join(f"{kind}: {value['structured_records']} structured records" for kind, value in metrics.items()))
        return 0
    if args.command == "references":
        result = {"registry": reference_registry_path().as_posix(), "references": load_reference_registry()}
        print(_json(result) if args.json else "\n".join(f"{name}: {value['kind']} {value['index']}" for name, value in result["references"].items()))
        return 0
    return 2
