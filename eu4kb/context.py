"""Compact, provenance-preserving payloads for agents and MCP clients."""

from __future__ import annotations

import json
from typing import Iterable, Literal

from .models import Entity, SearchResult, SourceRef

CONTEXT_LEVELS = ("short", "normal", "full")
ContextLevel = Literal["short", "normal", "full"]


def _json_size(value: object) -> int:
    return len(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))


def _shorten(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 1)].rstrip() + "…"


def compact_source(source: SourceRef) -> dict[str, object]:
    """Keep citation/navigation data while omitting hashes and audit-only fields."""
    value = source.to_dict()
    useful = (
        "source_id", "source_class", "title", "path", "heading", "line",
        "url", "eu4_version", "revision", "evidence_kind", "authority",
    )
    return {key: value[key] for key in useful if key in value}


def _metadata_summary(metadata: dict[str, object]) -> dict[str, object]:
    if _json_size(metadata) <= 2_000:
        return metadata

    fields = metadata.get("fields")
    field_names: list[str] = []
    field_count = 0

    def visit(value: object) -> None:
        nonlocal field_count
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            if "name" in value:
                field_count += 1
                name = str(value["name"])
                if name not in field_names and len(field_names) < 40:
                    field_names.append(name)
            visit(value.get("fields"))

    visit(fields)
    result = {key: value for key, value in metadata.items() if key != "fields"}
    result.update({
        "field_count": field_count,
        "field_names": field_names,
        "fields_truncated": True,
        "hint": "Request full context only when the complete nested schema is required.",
    })
    return result


def entity_context(entity: Entity, context: ContextLevel = "normal", *, include_sources: bool = True) -> dict[str, object]:
    """Project an entity at a documented context level.

    ``short`` is retrieval/ranking context, ``normal`` is sufficient for most
    implementation work, and ``full`` is the lossless catalog record.
    """
    if context not in CONTEXT_LEVELS:
        raise ValueError(f"invalid context: {context!r}")
    if context == "full":
        value = entity.to_dict()
        if not include_sources:
            value.pop("sources", None)
        return value

    if context == "short":
        value: dict[str, object] = {
            "id": entity.entity_id,
            "name": entity.name,
            "kind": entity.kind,
            "description": _shorten(entity.description, 600),
            "valid_scopes": list(entity.valid_scopes),
            "confidence": entity.confidence,
        }
    else:
        value = entity.to_dict()
        value["description"] = _shorten(entity.description, 2_000)
        value["examples"] = list(entity.examples[:5])
        if entity.metadata:
            value["metadata"] = _metadata_summary(entity.metadata)
        else:
            value.pop("metadata", None)

    if include_sources:
        value["sources"] = [compact_source(source) for source in entity.sources]
    else:
        value.pop("sources", None)
    return value


def search_payload(
    query: str,
    results: Iterable[SearchResult],
    *,
    context: ContextLevel = "short",
    max_chars: int = 8_000,
) -> dict[str, object]:
    """Build valid, deduplicated JSON that stays within an agent context budget."""
    ranked = list(results)
    max_chars = max(512, max_chars)
    answer_context: list[dict[str, object]] = []
    citations: list[dict[str, object]] = []
    citation_ids: dict[tuple[object, ...], str] = {}
    downgraded = False

    def projected(result: SearchResult, level: str) -> tuple[dict[str, object], list[dict[str, object]], dict[tuple[object, ...], str]]:
        next_citations = list(citations)
        next_ids = dict(citation_ids)
        ids: list[str] = []
        for source in result.entity.sources:
            compact = compact_source(source)
            key = tuple(compact.get(name) for name in ("source_id", "path", "heading", "line", "url"))
            citation_id = next_ids.get(key)
            if citation_id is None:
                citation_id = f"c{len(next_citations) + 1}"
                next_ids[key] = citation_id
                next_citations.append({"id": citation_id, **compact})
            ids.append(citation_id)
        item = entity_context(result.entity, level, include_sources=False)
        item.update({
            "score": round(result.score, 6),
            "matched_fields": list(result.matched_fields),
            "citations": ids,
        })
        return item, next_citations, next_ids

    def payload(items: list[dict[str, object]], source_values: list[dict[str, object]]) -> dict[str, object]:
        return {
            "query": query,
            "context": context,
            "effective_context": "short" if downgraded else context,
            "answer_context": items,
            "citations": source_values,
            "returned_results": len(items),
            "total_results": len(ranked),
            "truncated": len(items) < len(ranked) or downgraded,
        }

    for result in ranked:
        item, next_citations, next_ids = projected(result, context)
        candidate = payload([*answer_context, item], next_citations)
        if _json_size(candidate) > max_chars:
            break
        answer_context.append(item)
        citations = next_citations
        citation_ids = next_ids

    # A huge full/normal record should still return the best match rather than
    # an empty result or invalid, byte-sliced JSON.
    if not answer_context and ranked:
        item, next_citations, next_ids = projected(ranked[0], "short")
        downgraded = context != "short"
        for description_limit in (600, 300, 120, 0):
            item["description"] = _shorten(str(item.get("description", "")), description_limit) if description_limit else ""
            candidate = payload([item], next_citations)
            if _json_size(candidate) <= max_chars:
                answer_context = [item]
                citations = next_citations
                citation_ids = next_ids
                break
        if not answer_context:
            # Extremely small budgets retain the best identity/score even when
            # there is no room for prose or provenance. The truncation flag is
            # explicit so callers can request a larger follow-up payload.
            minimal = {
                key: item[key]
                for key in ("id", "name", "kind", "score")
                if key in item
            }
            minimal["citations"] = []
            candidate = payload([minimal], [])
            if _json_size(candidate) <= max_chars:
                answer_context = [minimal]

    return payload(answer_context, citations)


def exact_payload(entity: Entity | None, *, context: ContextLevel = "normal", max_chars: int = 12_000) -> dict[str, object]:
    """Bound one MCP exact-result payload, explicitly reporting any downgrade."""
    if entity is None:
        return {"found": False, "entity": None, "context": context, "truncated": False}
    levels = CONTEXT_LEVELS[: CONTEXT_LEVELS.index(context) + 1]
    for level in reversed(levels):
        value = {"found": True, "entity": entity_context(entity, level), "context": level, "truncated": level != context}
        if _json_size(value) <= max(512, max_chars):
            return value
    return {"found": True, "entity": entity_context(entity, "short"), "context": "short", "truncated": context != "short"}
