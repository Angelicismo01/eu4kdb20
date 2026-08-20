"""High-level knowledge-base API used by the CLI and optional integrations."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

from .catalog import build_catalog
from .models import Entity, SearchResult
from .search import SearchEngine


class KnowledgeBase:
    def __init__(self, root: Path, entities: Iterable[Entity], search_documents: dict[str, dict[str, str]] | None = None):
        self.root = root.resolve()
        self.entities = tuple(entities)
        self._by_id = {entity.entity_id.casefold(): entity for entity in self.entities}
        self._search_documents = search_documents
        self._search = SearchEngine(self.entities, search_documents)

    @classmethod
    def open(cls, root: str | Path | None = None) -> "KnowledgeBase":
        project = Path(root).resolve() if root else Path(__file__).resolve().parents[1]
        catalog = project / "index" / "entities.json"
        if catalog.exists():
            payload = json.loads(catalog.read_text(encoding="utf-8"))
            entities = [Entity.from_dict(value) for value in payload["entities"]]
        else:
            entities = build_catalog(project / "kb")
        search_documents = None
        search_index = project / "index" / "search_index.json"
        if search_index.exists():
            search_payload = json.loads(search_index.read_text(encoding="utf-8"))
            search_documents = {str(value["id"]): {str(key): str(field) for key, field in value.items() if key != "id"} for value in search_payload["documents"]}
        return cls(project, entities, search_documents)

    def search(self, query: str, *, kind: str | None = None, limit: int = 10) -> list[SearchResult]:
        return self._search.search(query, kind=kind, limit=limit)

    def get(self, kind: str, name: str) -> Entity | None:
        exact = self._by_id.get(f"{kind}:{name}".casefold())
        if exact:
            return exact
        results = self.search(name, kind=kind, limit=1)
        return results[0].entity if results and results[0].entity.name.casefold() == name.casefold() else None

    def get_any(self, name: str) -> Entity | None:
        """Resolve a name across kinds using an evidence-oriented priority."""
        matches = [item for item in self.entities if item.name.casefold() == name.casefold()]
        if not matches:
            return None
        priority = {"entity_schema": 0, "effect_schema": 1, "trigger_schema": 2, "content_type": 3, "effect": 4, "trigger": 5, "scope": 6, "modifier": 7, "article": 8}
        return min(matches, key=lambda item: (priority.get(item.kind, 99), item.entity_id))

    def related(self, name: str, *, limit: int = 10) -> list[SearchResult]:
        matches = self.search(name, limit=1)
        if not matches:
            return []
        entity = matches[0].entity
        query = " ".join((entity.name, entity.category, *entity.related[:8]))
        return [result for result in self.search(query, limit=limit + 1) if result.entity.entity_id != entity.entity_id][:limit]

    def stats(self) -> dict[str, object]:
        kinds: dict[str, int] = {}
        for entity in self.entities:
            kinds[entity.kind] = kinds.get(entity.kind, 0) + 1
        return {"entities": len(self.entities), "by_kind": dict(sorted(kinds.items()))}

    def for_version(self, version: str) -> "KnowledgeBase":
        """Filter only facts with explicit incompatible version metadata.

        Unknown, ambiguous, and non-numeric version fields remain visible; the
        KB never manufactures version history.
        """
        def parsed(value: str | None) -> tuple[int, ...] | None:
            if not value:
                return None
            match = re.search(r"\d+(?:\.\d+)+", value)
            return tuple(int(part) for part in match.group(0).split(".")) if match else None

        target = parsed(version)
        if target is None:
            raise ValueError(f"invalid EU4 version: {version!r}")
        kept = []
        for entity in self.entities:
            introduced = parsed(entity.introduced_version)
            removed = parsed(entity.deprecated_version)
            if introduced and introduced > target:
                continue
            if removed and removed <= target:
                continue
            kept.append(entity)
        documents = None
        if self._search_documents is not None:
            documents = {entity.entity_id: self._search_documents[entity.entity_id] for entity in kept}
        return KnowledgeBase(self.root, kept, documents)
