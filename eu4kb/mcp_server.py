"""Optional MCP v2 adapter; core behavior remains in the importable library."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .diagnostics import diagnose_mod, explain_scope as explain_scope_at
from .indexer import index_project
from .knowledge import KnowledgeBase
from .missions import analyze_mission_topology, select_connected_missions
from .script import parse_file


def create_server(root: str | Path | None = None) -> Any:
    try:
        from mcp.server import MCPServer
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("MCP support is optional; install with: pip install 'eu4-kb[mcp]'") from exc

    kb = KnowledgeBase.open(root)
    server = MCPServer(
        "eu4-kb",
        description="Offline, provenance-backed EU4 modding knowledge and diagnostics",
        instructions="Search or retrieve documented EU4 facts before generating script. Plan mission trees as narrative graphs before scripting and analyze their topology afterward. Treat UNCERTAIN findings as review prompts, not engine errors.",
    )

    @server.tool()
    def search_eu4_docs(query: str, kind: str | None = None, max_results: int = 8) -> dict[str, object]:
        """Search EU4 documentation and structured scripting entities."""
        results = kb.search(query, kind=kind, limit=max(1, min(max_results, 50)))
        return {"query": query, "results": [item.to_dict() for item in results]}

    @server.tool()
    def get_eu4_entity(kind: str, name: str) -> dict[str, object]:
        """Get an exact effect, trigger, scope, modifier, or article."""
        entity = kb.get(kind, name)
        return {"found": entity is not None, "entity": entity.to_dict() if entity else None}

    @server.tool()
    def get_related_mechanics(name: str, max_results: int = 8) -> dict[str, object]:
        """Find documented concepts related to an EU4 entity or mechanic."""
        return {"query": name, "results": [item.to_dict() for item in kb.related(name, limit=max_results)]}

    @server.tool()
    def validate_eu4_script(path: str) -> dict[str, object]:
        """Parse one local EU4 script file and return syntax findings."""
        result = parse_file(Path(path))
        return {"path": Path(path).resolve().as_posix(), "issues": [issue.__dict__ for issue in result.issues]}

    @server.tool()
    def diagnose_eu4_mod(path: str) -> dict[str, object]:
        """Index and diagnose a local EU4 mod across files."""
        return diagnose_mod(Path(path), kb).to_dict()

    @server.tool()
    def analyze_eu4_mission_tree(path: str, mission: str | None = None, series: str | None = None) -> dict[str, object]:
        """Return machine-readable mission topology and visual-design findings."""
        index = index_project(Path(path), kind="mod", include_occurrences=False, diagnostics_enabled=False)
        symbols = tuple(item for item in index.symbols if item.kind == "mission")
        seeds: set[str] = set()
        if mission:
            seeds.add(mission)
        if series:
            seeds.update(item.name for item in symbols if item.parent == series or item.metadata.get("series") == series)
        if seeds:
            symbols = select_connected_missions(symbols, seeds)
        return analyze_mission_topology(symbols, source=Path(path).resolve().as_posix(), review_disconnected=bool(seeds)).to_dict()

    @server.tool()
    def explain_scope(path: str, line: int) -> dict[str, object]:
        """Explain the inferred EU4 scope stack at a local file and line."""
        return explain_scope_at(Path(path), line, kb)

    @server.tool()
    def find_mod_symbol(path: str, query: str, max_results: int = 20) -> dict[str, object]:
        """Index a mod and locate definitions by name."""
        index = index_project(Path(path), kind="mod", include_occurrences=False)
        query_folded = query.casefold()
        values = [item.to_dict() for item in index.symbols if query_folded in item.name.casefold()][:max_results]
        return {"query": query, "symbols": values}

    @server.tool()
    def get_eu4_examples(index_path: str, query: str, max_results: int = 10) -> dict[str, object]:
        """Find snippets in a previously built local vanilla or mod index."""
        payload = json.loads(Path(index_path).read_text(encoding="utf-8"))
        terms = [term for term in query.casefold().replace("_", " ").split() if term]
        ranked = []
        for item in payload.get("occurrences", []):
            term = item.get("term", "").casefold().replace("_", " ")
            context = item.get("context", "").casefold().replace("_", " ")
            snippet = item.get("snippet", "").casefold().replace("_", " ")
            haystack = f"{term} {context} {snippet}"
            if all(term in haystack for term in terms):
                score = 100 if all(query_term in term for query_term in terms) else 20 if all(query_term in context for query_term in terms) else 1
                ranked.append((score, item))
        results = [item for _, item in sorted(ranked, key=lambda value: (-value[0], value[1]["file"], value[1]["line"]))[:max_results]]
        return {"query": query, "examples": results, "source_root": payload.get("source_root")}

    return server


def main() -> None:
    create_server().run("stdio")


if __name__ == "__main__":
    main()
